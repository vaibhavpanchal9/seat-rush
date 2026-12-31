"""POST /rush: many pretend buyers want the same seat at the same moment, and one gets it.

The function that decides is hold_seat, the same one as for a real hold. Every pretend buyer has a
thread and a transaction of its own, and gets its connection from the same pool as all requests. At
the end the winner lets the seat go, with the same code as "Let go". Entries 60, 61 and 65 of the
log.

Nothing here may wait forever. If a buyer has no answer in time, the answer says so.
"""

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from threading import Barrier, BrokenBarrierError, Lock
from time import monotonic, perf_counter
from typing import Literal, NamedTuple

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as NoFreeConnection

from app.booking import hold_seat, let_go
from app.db import engine, for_request
from app.errors import Problem
from app.limits import by_address, limits
from app.seed import RUSH_BUYERS
from app.tables import RUSH, buyers, seats, shows

log = logging.getLogger(__name__)
router = APIRouter()

PAUSE = 10  # seconds between two rushes
ALL_READY = 5  # seconds until all threads must stand at the start
LONGEST = 8  # seconds from the common start. Who has no answer then, has none in time
LONGEST_STEP = 12  # seconds for looking at the seat before, and for letting it go at the end


class OneBuyer(BaseModel):
    buyer: int
    result: Literal["won", "lost", "no answer"]
    ms: float | None  # from the common start to the answer


class Rush(BaseModel):
    buyers: list[OneBuyer]
    seat_is_free: bool  # false: the winner could not let it go, and the hold ends by itself


class Ready(NamedTuple):
    seat_id: int
    buyer_ids: list[int]


# --- One at a time --------------------------------------------------------------------------------


class Turn:
    """One rush at a time, and then a pause. Only the event loop changes it, so it needs no lock.

    The service is one process. If a second one runs for a moment, during a deploy, two rushes could
    meet at the seat. Then Postgres still lets only one buyer win.
    """

    def __init__(self):
        self.running = False
        self.free_at = 0.0

    def refuse_if_early(self) -> None:
        seconds = ceil(self.free_at - monotonic())
        if self.running:
            seconds = max(1, seconds)
            raise Problem("rush_is_running", {"Retry-After": str(seconds)}, seconds=seconds)
        if seconds > 0:
            raise Problem("rush_needs_a_pause", {"Retry-After": str(seconds)}, seconds=seconds)

    def begin(self) -> None:
        self.refuse_if_early()
        self.running = True
        self.free_at = monotonic() + LONGEST + PAUSE  # what we tell the others, at the latest

    def end(self) -> None:
        self.running = False
        self.free_at = monotonic() + PAUSE


turn = Turn()


# --- The seat and the buyers ----------------------------------------------------------------------


def look_at_the_seat() -> Ready:
    """The seat and the pretend buyers. If the seat is still held, there is no rush."""
    left = func.extract("epoch", seats.c.held_until - func.clock_timestamp())
    seat = select(seats.c.id, seats.c.booked, left.label("left")).join(shows)
    names = select(buyers.c.id).where(buyers.c.name.in_(RUSH_BUYERS)).order_by(buyers.c.name)
    with for_request(engine) as connection:
        found = connection.execute(seat.where(shows.c.hall == RUSH)).first()
        ids = list(connection.scalars(names))
    if found is None or found.booked or len(ids) != len(RUSH_BUYERS):
        raise Problem("no_rush")
    if found.left is not None and found.left > 0:
        # The service stopped in the middle of the last rush, or the winner could not let go.
        seconds = ceil(found.left)
        raise Problem("rush_seat_is_held", {"Retry-After": str(seconds)}, seconds=seconds)
    return Ready(found.id, ids)


class Run:
    """One rush. The threads write into it until it is closed."""

    def __init__(self, ready: Ready):
        self.ready = ready
        self.begin = 0.0
        self.start = Barrier(len(ready.buyer_ids), action=self.take_the_time)
        self.lock = Lock()
        self.closed = False
        self.answers: dict[int, OneBuyer] = {}
        self.won: tuple | None = None  # the hold and its buyer

    def take_the_time(self) -> None:
        self.begin = perf_counter()

    def one_buyer(self, number: int, buyer_id: int) -> None:
        self.start.wait(ALL_READY)
        try:
            with for_request(engine) as connection:
                hold = hold_seat(connection, self.ready.seat_id, buyer_id, hall=RUSH)
        except (OperationalError, NoFreeConnection):
            return  # Postgres did not answer this buyer in time
        ms = round((perf_counter() - self.begin) * 1000, 1)
        with self.lock:
            in_time = not self.closed
            if in_time:
                result = "won" if hold else "lost"
                self.answers[number] = OneBuyer(buyer=number, result=result, ms=ms)
                if hold:
                    self.won = (hold.id, buyer_id)
        if hold and not in_time:
            let_go(hold.id, buyer_id)  # too late, nobody else will do it

    def close(self) -> list[OneBuyer]:
        """From now on nobody writes. All buyers, also those without an answer."""
        with self.lock:
            self.closed = True
        numbers = range(1, len(self.ready.buyer_ids) + 1)
        nothing = [OneBuyer(buyer=n, result="no answer", ms=None) for n in numbers]
        return [self.answers.get(one.buyer, one) for one in nothing]


async def in_time(threads: ThreadPoolExecutor, work, *values):
    future = asyncio.get_running_loop().run_in_executor(threads, work, *values)
    return await asyncio.wait_for(future, LONGEST_STEP)


async def run_it(threads: ThreadPoolExecutor) -> Rush:
    ready = await in_time(threads, look_at_the_seat)
    run = Run(ready)
    try:
        futures = [
            asyncio.wrap_future(threads.submit(run.one_buyer, number, buyer_id))
            for number, buyer_id in enumerate(ready.buyer_ids, 1)
        ]
    except RuntimeError:  # the computer gives no more threads
        run.start.abort()  # those who wait at the start go home
        raise Problem("no_rush") from None
    await asyncio.wait(futures, timeout=ALL_READY + LONGEST)
    answers = run.close()
    errors = [future.exception() for future in futures if future.done()]
    if any(isinstance(error, BrokenBarrierError) for error in errors):
        raise Problem("no_rush")  # not all of them came to the start
    for error in filter(None, errors):
        log.error("A buyer of the rush ended with %s", type(error).__name__)
    seat_is_free = True
    if run.won:
        try:
            await in_time(threads, let_go, *run.won)
        except (Problem, OperationalError, NoFreeConnection, TimeoutError):
            log.warning(
                "The winner of the rush could not let the seat go. The hold ends by itself."
            )
            seat_is_free = False
    return Rush(buyers=answers, seat_is_free=seat_is_free)


@router.post("/rush")
async def rush(request: Request) -> Rush:
    """Start a rush, and answer when it is over. Nobody has to log in for it."""
    turn.refuse_if_early()  # before the counting, so a click that is too early costs nothing
    await limits.check(by_address("rush address", request))
    turn.begin()
    # Threads of their own, only for this rush. The 40 for visitors stay free, and afterwards no
    # memory is kept. One more than buyers: for the end, if a buyer still hangs.
    threads = ThreadPoolExecutor(len(RUSH_BUYERS) + 1, thread_name_prefix="rush")
    try:
        return await run_it(threads)
    except TimeoutError:
        raise Problem("database_down", {"Retry-After": str(PAUSE)}) from None
    finally:
        threads.shutdown(wait=False, cancel_futures=True)
        turn.end()
