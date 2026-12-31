"""Limits: how often one buyer, one name or one internet address may ask. Entry 30 of the log.

Every limit counts in fixed windows. An order counts as often as it has seats. Otherwise one buyer
could hold a whole evening (entry 82). The counters lie in Redis. If Redis does not answer, the
service counts in its own memory. Reading is always counted there.

A client that is over a limit waits one second for its 429, and this wait takes no thread. Who is
over a limit is remembered until the window ends, and Redis is not asked again.

Everything that changes the memory runs in the event loop, one after the other. So it needs no lock.
"""

import asyncio
import ipaddress
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from typing import NamedTuple

import redis
from fastapi import Request

from app.errors import Problem
from app.redis_client import CarefulRedis

log = logging.getLogger(__name__)


class Limit(NamedTuple):
    most: int
    seconds: int


# The numbers for an address are higher: a whole hostel can be behind one address.
LIMITS = {
    "signup address": Limit(20, 600),
    "login name": Limit(10, 60),
    "login address": Limit(30, 60),
    "hold buyer": Limit(20, 60),
    "hold address": Limit(120, 60),
    "confirm buyer": Limit(20, 60),
    "confirm address": Limit(120, 60),
    "let go buyer": Limit(20, 60),
    "let go address": Limit(120, 60),
    "read address": Limit(120, 60),
    "rush address": Limit(3, 60),
}
WAIT = 1.0  # seconds that a refused client waits
MOST_WAITING = 200  # the others are refused at once


class Who(NamedTuple):
    """One counter of a request."""

    limit: str  # a name in LIMITS
    name: str  # who is counted: the number of a buyer, a name or an address
    sent: str  # how a request is recognized before any work: for a buyer the token as it was sent
    many: int = 1  # an order of three seats counts three


class Limits:
    def __init__(self, careful: CarefulRedis | None, times: int = 1):
        """times: every limit is that many times higher. 0: there are no limits."""
        self.redis = careful
        self.times = times
        self.now = time.time
        # Redis has threads of its own. If it hangs, the threads for the seat map stay free.
        self.threads = ThreadPoolExecutor(8, thread_name_prefix="redis")
        self.forget_everything()

    def forget_everything(self) -> None:
        self.counted: dict[str, tuple[int, float]] = {}  # counter: how many, and its end
        self.over: dict[tuple[str, str], float] = {}  # limit and what was sent: the end
        self.waiting = 0

    def keep(self, memory: dict, key, value, end: float) -> None:
        """Something new gets a timer. At the end of its window it is gone, also if nobody asks."""
        if key not in memory:
            seconds = max(0, end - self.now())
            asyncio.get_running_loop().call_later(seconds, memory.pop, key, None)
        memory[key] = value

    # --- Counting ---------------------------------------------------------------------------------

    def window(self, who: Who) -> tuple[str, float]:
        """The name of the counter, with the number of the window in it, and the window's end."""
        seconds = LIMITS[who.limit].seconds
        number = int(self.now() // seconds)
        return f"limit:{who.limit}:{who.name}:{number}", (number + 1) * seconds

    def count_here(self, counter: str, end: float, many: int = 1) -> int:
        count = self.counted.get(counter, (0, end))[0] + many
        self.keep(self.counted, counter, (count, end), end)
        return count

    async def count_in_redis(self, windows: list[tuple[str, float, int]]) -> list[int] | None:
        """All counters of one request together. None: Redis does not answer."""
        if self.redis is None:
            return None
        lasts = [max(1, ceil(end - self.now())) for _, end, _ in windows]

        def question(client: redis.Redis) -> list[int]:
            # In one transaction, so no counter can ever be without an end.
            with client.pipeline(transaction=True) as together:
                for (counter, _, many), seconds in zip(windows, lasts, strict=True):
                    together.incrby(counter, many)
                    together.expire(counter, seconds)
                return together.execute()[::2]

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self.threads, self.redis.ask, question)

    # --- Refusing ---------------------------------------------------------------------------------

    async def refuse(self, end: float) -> None:
        if self.waiting < MOST_WAITING:
            self.waiting += 1
            try:
                await asyncio.sleep(WAIT)
            finally:
                self.waiting -= 1
        seconds = max(1, ceil(end - self.now()))
        raise Problem("too_many_requests", {"Retry-After": str(seconds)}, seconds=seconds)

    async def refuse_the_remembered(self, sent: list[tuple[str, str]]) -> None:
        """Before any work, and without Redis."""
        ends = [self.over[key] for key in sent if self.over.get(key, 0) > self.now()]
        if ends:
            await self.refuse(max(ends))

    async def check(self, everybody: list[Who], only_here: bool = False) -> None:
        """Count this request, and refuse it if one of its counters is over the limit."""
        if self.times == 0 or not everybody:
            return
        await self.refuse_the_remembered([(who.limit, who.sent) for who in everybody])
        windows = [(*self.window(who), who.many) for who in everybody]
        counts = None if only_here else await self.count_in_redis(windows)
        if counts is None:
            counts = [self.count_here(*window) for window in windows]

        ends = []
        for who, (_, end, _), count in zip(everybody, windows, counts, strict=True):
            if count > LIMITS[who.limit].most * self.times:
                # Exactly who was over the limit. If it was the buyer, then not the address: other
                # buyers may be behind it.
                self.keep(self.over, (who.limit, who.sent), end, end)
                ends.append(end)
        if ends:
            await self.refuse(max(ends))


# --- The address of a visitor ---------------------------------------------------------------------

# The header in which the host writes the address. Without this setting it is the address of the
# connection. X-Forwarded-For is never read by itself, because anybody can write into it.
HEADER = os.environ.get("CLIENT_ADDRESS_HEADER", "")
told = False  # whether the log already says that the header is missing


def address_of(request: Request) -> str | None:
    """The address to count. With IPv6 one visitor has very many, so the first 64 bits are one."""
    global told
    text = request.headers.get(HEADER) if HEADER else request.client and request.client.host
    try:
        address = ipaddress.ip_address(text or "")
    except ValueError:
        # Not counted. Otherwise all visitors without an address would share one counter.
        if HEADER and not told:
            told = True
            log.warning("No good address in the header %s. It is not counted.", HEADER)
        return None
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((int(address), 64), strict=False))
    return str(address)


def by_address(limit: str, request: Request) -> list[Who]:
    address = address_of(request)
    return [Who(limit, address, address)] if address else []


# --- The limits of this service -------------------------------------------------------------------


def choose_limits(setting: str, redis_address: str | None) -> Limits:
    """The setting LIMITS. "off" and "high" are only for the load runs."""
    times = {"": 1, "high": 1_000_000, "off": 0}
    if setting not in times:
        raise ValueError(f"LIMITS must be empty, high or off, and not {setting!r}")
    return Limits(CarefulRedis(redis_address) if redis_address else None, times[setting])


limits = choose_limits(os.environ.get("LIMITS", ""), os.environ.get("REDIS_URL"))


async def reading(request: Request) -> None:
    await limits.check(by_address("read address", request), only_here=True)


async def signing_up(request: Request) -> None:
    await limits.check(by_address("signup address", request))
