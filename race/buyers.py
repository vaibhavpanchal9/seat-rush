"""A race: many buyers want one free seat at the same moment.

Every buyer is a thread with a database connection of its own. First all of them open a transaction.
Then Postgres is asked how many are inside. Only then comes the start signal.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import cycle
from threading import Event, Semaphore
from time import monotonic, sleep

from sqlalchemy import Connection, Engine, create_engine, func, select, text

from app.tables import holds
from tests.database import add_buyer, add_show, empty_tables

BUYERS = 200
LONGEST_WAIT = 30  # seconds. After that a race goes on, and its numbers show what was missing.
NAME = "seat-rush race"  # by this name Postgres knows the connections of the buyers

Hold = Callable[[Connection, int, int], object | None]


@dataclass
class Race:
    inside: int  # buyers with an open transaction right before the start signal
    held: int  # buyers who were told "held"
    taken: int
    errors: list[str]
    holds_in_table: int
    seconds: float = field(default=0, compare=False)  # from the signal until the last answer

    @property
    def correct(self) -> bool:
        """Entry 12 of the log says what this means."""
        all_there = self.inside == BUYERS and self.held + self.taken == BUYERS
        return all_there and self.held == 1 and self.holds_in_table == 1


def buyers_inside(engine: Engine) -> int:
    """How many buyers have an open transaction and wait. Postgres itself counts."""
    question = text("""
        SELECT count(*) FROM pg_stat_activity
        WHERE application_name = :name AND state = 'idle in transaction'
    """)
    with engine.connect() as connection:
        return connection.scalar(question, {"name": NAME})


def wait_until_all_are_inside(engine: Engine, all_of_them: int = BUYERS) -> int:
    end = monotonic() + LONGEST_WAIT
    while (inside := buyers_inside(engine)) < all_of_them and monotonic() < end:
        sleep(0.01)
    return inside


def one_race(engine: Engine, crowd: Engine, threads, hold: Hold, seat_id: int, buyers) -> Race:
    ready, start = Semaphore(0), Event()
    ends = []

    def buyer(buyer_id: int) -> str:
        try:
            with crowd.connect() as connection:
                connection.execute(text("SELECT 1"))  # this opens the transaction
                ready.release()
                start.wait()
                won = hold(connection, seat_id, buyer_id) is not None
                connection.commit()
            return "held" if won else "taken"
        except Exception as error:  # an error is a result too, and it is written down
            ready.release()
            return f"{type(error).__name__}: {' '.join(str(error).split())[:200]}"
        finally:
            ends.append(monotonic())

    answers = [threads.submit(buyer, buyer_id) for buyer_id in buyers]
    try:
        for _ in buyers:
            ready.acquire(timeout=LONGEST_WAIT)
        inside = wait_until_all_are_inside(engine)
    finally:
        begin = monotonic()
        start.set()
    answers = [answer.result() for answer in answers]

    with engine.connect() as connection:
        count = select(func.count()).select_from(holds).where(holds.c.seat_id == seat_id)
        holds_in_table = connection.scalar(count)
    held, taken = answers.count("held"), answers.count("taken")
    errors = [answer for answer in answers if answer not in ("held", "taken")]
    return Race(inside, held, taken, errors, holds_in_table, seconds=max(ends) - begin)


def run_races(engine: Engine, ways: list[Hold], rounds: int) -> list[Race]:
    """Empty the tables, then let 200 buyers race for one new seat in each round.

    With several ways of holding, they take turns, and each one gets this number of rounds.
    """
    empty_tables(engine)  # refuses every database whose name does not end with _test
    with engine.begin() as connection:
        buyers = [add_buyer(connection, f"buyer-{number + 1}") for number in range(BUYERS)]
        _, seat_ids = add_show(connection, seat_count=rounds * len(ways))

    crowd = create_engine(
        engine.url,
        pool_size=BUYERS,
        max_overflow=0,
        connect_args={"application_name": NAME, "connect_timeout": 10},
    )
    try:
        with ThreadPoolExecutor(BUYERS) as threads:
            return [
                one_race(engine, crowd, threads, hold, seat_id, buyers)
                for hold, seat_id in zip(cycle(ways), seat_ids, strict=False)
            ]
    finally:
        crowd.dispose()
