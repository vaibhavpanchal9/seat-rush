"""Accounts: sign up, log in, and "who am I". The reasons are in entry 11 of the log."""

import asyncio
import os
import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, BaseModel, Field, SecretStr, StringConstraints
from pydantic_core import PydanticCustomError
from sqlalchemy import Row, select
from sqlalchemy.dialects.postgresql import insert

from app.db import engine, for_request
from app.errors import Problem
from app.limits import Who, by_address, limits, reading, signing_up
from app.tables import buyers

router = APIRouter()


def only_whole_characters(password: SecretStr) -> SecretStr:
    """JSON can send half of a character pair. It has no bytes, so nobody can make a hash of it."""
    try:
        password.get_secret_value().encode()
    except UnicodeEncodeError:
        text = "The password has a character that is not complete."
        raise PydanticCustomError("incomplete_character", text) from None
    return password


class Credentials(BaseModel):
    """What a buyer sends. The name comes out in small letters, so "Asha" and "asha" are one."""

    name: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{3,20}$", to_lower=True)]
    password: Annotated[
        SecretStr, Field(min_length=8, max_length=128), AfterValidator(only_whole_characters)
    ]


class Buyer(BaseModel):
    name: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# --- The hash of a password -----------------------------------------------------------------------

# Argon2id. One hash needs 19 MiB of memory, given here in KiB.
hasher = PasswordHasher(memory_cost=19 * 1024, time_cost=2, parallelism=1)
# For a name that does not exist, the password is compared with this hash. Nobody knows the password
# behind it.
HASH_OF_NOBODY = hasher.hash(secrets.token_hex())

# Four turns, and four threads that do nothing else. A thread keeps the memory of its last hash. If
# all 40 threads of FastAPI took turns, they would keep 40 times 19 MiB (tried, entry 13).
hash_turns = asyncio.Semaphore(4)
hash_threads = ThreadPoolExecutor(4, thread_name_prefix="hash")
LONGEST_WAIT = 2  # seconds


async def in_turn(work: Callable, *values: str):
    """Do the work of one hash, but never more than four at the same time.

    Who waits for a turn waits here and takes no thread. So the seat map always finds a free one.
    """
    try:
        async with asyncio.timeout(LONGEST_WAIT):
            await hash_turns.acquire()
    except TimeoutError:
        raise Problem("too_many_logins", {"Retry-After": "2"}) from None
    try:
        return await asyncio.get_running_loop().run_in_executor(hash_threads, work, *values)
    finally:
        hash_turns.release()


def password_fits(stored_hash: str, password: str) -> bool:
    try:
        return hasher.verify(stored_hash, password)
    except VerifyMismatchError:
        return False


# --- The token ------------------------------------------------------------------------------------

ONE_HOUR = timedelta(hours=1)


def not_logged_in() -> Problem:
    """A new one each time. Python hangs the places of every raise onto the object. Starlette takes
    them off again after each answer, but we do not want to depend on that (entry 43 of the log)."""
    return Problem("not_logged_in", {"WWW-Authenticate": "Bearer"})


def token_key_is_good() -> bool:
    return len(os.environ.get("TOKEN_KEY", "")) >= 32


def make_token(buyer_id: int, lasts: timedelta = ONE_HOUR) -> str:
    """A signed note: this buyer, until then. Anybody can read it, but only we can sign it."""
    content = {"sub": str(buyer_id), "exp": datetime.now(UTC) + lasts}
    return jwt.encode(content, os.environ["TOKEN_KEY"], algorithm="HS256")


Sent = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def logged_in_buyer(sent: Sent) -> int:
    """The id of the buyer whose token came with the request. Without a good token: 401."""
    if sent is None:
        raise not_logged_in()
    try:
        content = jwt.decode(
            sent.credentials,
            os.environ["TOKEN_KEY"],
            algorithms=["HS256"],  # the token itself may not choose how it is checked
            options={"require": ["sub", "exp"]},
        )
    except jwt.InvalidTokenError:
        raise not_logged_in() from None
    return int(content["sub"])


def buyer_within_limits(action: str) -> Callable:
    """Like logged_in_buyer, but it also counts: this action for this buyer and for the address."""

    async def buyer(request: Request, sent: Sent) -> int:
        return await counted_buyer(action, request, sent)

    return buyer


async def counted_buyer(action: str, request: Request, sent: Sent, many: int = 1) -> int:
    """many: for how many this request counts. An order of three seats counts three."""
    token = sent.credentials if sent else ""
    if limits.times:
        await limits.refuse_the_remembered([(f"{action} buyer", token)])
    buyer_id = logged_in_buyer(sent)
    everybody = [
        Who(f"{action} buyer", str(buyer_id), sent=token),
        *by_address(f"{action} address", request),
    ]
    await limits.check([who._replace(many=many) for who in everybody])
    return buyer_id


# --- The three addresses --------------------------------------------------------------------------


def store_buyer(name: str, password_hash: str) -> bool:
    """False if the name is taken. The UNIQUE rule decides, also for two at the same moment."""
    new = insert(buyers).values(name=name, password_hash=password_hash)
    with for_request(engine) as connection:
        stored = connection.scalar(new.on_conflict_do_nothing().returning(buyers.c.id))
    return stored is not None


def find_buyer(condition) -> Row | None:
    with for_request(engine) as connection:
        return connection.execute(select(buyers).where(condition)).first()


async def logging_in(request: Request, sent: Credentials) -> None:
    this_name = Who("login name", sent.name, sent=sent.name)
    await limits.check([this_name, *by_address("login address", request)])


@router.post("/auth/signup", status_code=201, dependencies=[Depends(signing_up)])
async def sign_up(sent: Credentials) -> Buyer:
    password_hash = await in_turn(hasher.hash, sent.password.get_secret_value())
    if not await run_in_threadpool(store_buyer, sent.name, password_hash):
        raise Problem("name_taken")
    return Buyer(name=sent.name)


@router.post("/auth/login", dependencies=[Depends(logging_in)])
async def log_in(sent: Credentials) -> Token:
    """An unknown name and a wrong password get the same answer, after the same work."""
    buyer = await run_in_threadpool(find_buyer, buyers.c.name == sent.name)
    stored_hash = buyer.password_hash if buyer else HASH_OF_NOBODY
    fits = await in_turn(password_fits, stored_hash, sent.password.get_secret_value())
    if buyer is None or not fits:
        raise Problem("wrong_login")
    return Token(access_token=make_token(buyer.id))


@router.get("/me", dependencies=[Depends(reading)])
def me(buyer_id: Annotated[int, Depends(logged_in_buyer)]) -> Buyer:
    buyer = find_buyer(buyers.c.id == buyer_id)
    if buyer is None:
        raise not_logged_in()
    return Buyer(name=buyer.name)
