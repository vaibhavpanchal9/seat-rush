"""Buyers who want several seats at the same moment, written to results/race_orders.txt.

Start it with ./race/run.sh orders. The rules for the result are in entry 82 of the log.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from random import Random
from statistics import median
from threading import Event, Semaphore
from time import monotonic

from sqlalchemy import Connection, Engine, create_engine, func, select, text

from app.check import count_cases, one_moment
from app.db import engine
from app.log import kind_of
from app.tables import holds, seats
from race.buyers import LONGEST_WAIT, NAME, wait_until_all_are_inside
from race.order_ways import WAYS, smallest_first
from race.report import count_errors, prepare, run_check, settings, write
from tests.database import add_buyer, add_show, empty_tables

ROUNDS = 100
WANTED = 3  # seats that every buyer wants
CROWD = 50  # buyers
SEATS_FOR_THE_CROWD = 10
START_NUMBER = 82  # of the chance: the number of the entry with the rules

Way = Callable[[Connection, list[int], int], list[int]]
Wishes = list[list[int]]  # for each buyer the numbers of the seats, in the order of the request


@dataclass
class OrderRace:
    wishes: Wishes
    inside: int  # buyers with an open transaction right before the start signal
    told: list[list[int]]  # for each buyer: the seats that they hold, as they were told
    errors: list[str]
    tables_agree: bool
    seconds: float  # from the start signal until the slowest answer

    def buyers_with(self, count: int) -> int:
        return sum(len(seats) == count for seats in self.told)

    @property
    def with_a_part(self) -> int:
        return sum(0 < len(seats) < WANTED for seats in self.told)

    @property
    def right(self) -> bool:
        """The rules of entry 82. They are the same for the crowd and for two buyers: if two want
        the same three seats, "somebody has three" and "no seat twice" leave none for the other."""
        held = [seat for seats in self.told for seat in seats]
        return (
            self.inside == len(self.wishes)
            and not self.errors
            and not self.with_a_part
            and self.buyers_with(WANTED) >= 1
            and len(set(held)) == len(held)
            and self.tables_agree
        )


# --- One race -------------------------------------------------------------------------------------


def tables_agree(engine: Engine, told: list[tuple[int, int]]) -> bool:
    """Do the living holds name exactly the seats and buyers that were told so? And the rows of the
    seats too? And does the checking script find nothing?"""
    clock = func.clock_timestamp()
    in_holds = select(holds.c.seat_id, holds.c.buyer_id).where(holds.c.ends_at > clock)
    in_seats = (
        select(seats.c.id, holds.c.buyer_id)
        .join(holds, holds.c.id == seats.c.hold_id)
        .where(seats.c.held_until > clock)
    )
    with one_moment(engine) as connection:
        found = [sorted(map(tuple, connection.execute(query))) for query in (in_holds, in_seats)]
        cases = count_cases(connection)
    return found == [sorted(told)] * 2 and not any(cases.values())


def one_race(
    engine: Engine, crowd: Engine, threads, way: Way, wishes: Wishes, seat_count: int
) -> OrderRace:
    """Empty tables, new free seats, and every buyer in a thread with a connection of their own."""
    empty_tables(engine)  # refuses every database whose name does not end with _test
    with engine.begin() as connection:
        buyers = [add_buyer(connection, f"buyer-{n + 1}") for n in range(len(wishes))]
        _, seat_ids = add_show(connection, seat_count=seat_count)
    assert seat_ids == list(range(1, seat_count + 1))  # so a number in a wish is the id of a seat

    ready, start, ends = Semaphore(0), Event(), []

    def buyer(buyer_id: int, wish: list[int]) -> list[int] | str:
        """The seats of this buyer, or the kind of the error."""
        try:
            with crowd.connect() as connection:
                connection.execute(text("SELECT 1"))  # this opens the transaction
                ready.release()
                start.wait()
                try:
                    return way(connection, wish, buyer_id)
                finally:
                    ends.append(monotonic())
        except Exception as error:  # an error is a result too, and it is written down
            ready.release()
            return kind_of(error)

    asked = [threads.submit(buyer, *one) for one in zip(buyers, wishes, strict=True)]
    try:
        for _ in asked:
            ready.acquire(timeout=LONGEST_WAIT)
        inside = wait_until_all_are_inside(engine, len(asked))
    finally:
        begin = monotonic()
        start.set()
    answers = [one.result() for one in asked]

    told = [answer if isinstance(answer, list) else [] for answer in answers]
    return OrderRace(
        wishes,
        inside,
        told,
        errors=[answer for answer in answers if isinstance(answer, str)],
        tables_agree=tables_agree(
            engine,
            [(seat, id) for id, seats in zip(buyers, told, strict=True) for seat in seats],
        ),
        seconds=max(ends, default=begin) - begin,
    )


def run_races(
    engine: Engine, races: list[tuple[Way, Wishes]], seat_count: int = WANTED
) -> list[OrderRace]:
    crowd = create_engine(
        engine.url,
        pool_size=CROWD,
        max_overflow=0,
        connect_args={"application_name": NAME, "connect_timeout": 10},
    )
    try:
        with ThreadPoolExecutor(CROWD) as threads:
            return [one_race(engine, crowd, threads, *race, seat_count) for race in races]
    finally:
        crowd.dispose()


def two_buyers(rounds: int) -> list[tuple[Way, Wishes]]:
    """Two buyers want the same three seats, from two sides. The three ways take turns."""
    return [(way, [[1, 2, 3], [3, 2, 1]]) for _ in range(rounds) for way in WAYS.values()]


def the_crowd(rounds: int, start_number: int) -> list[tuple[Way, Wishes]]:
    """Every buyer wants 3 of the 10 seats, by chance and in any order. The same start number gives
    the same wishes."""
    chance, numbers = Random(start_number), range(1, SEATS_FOR_THE_CROWD + 1)
    return [
        (smallest_first, [chance.sample(numbers, WANTED) for _ in range(CROWD)])
        for _ in range(rounds)
    ]


# --- The file -------------------------------------------------------------------------------------


def block(name: str, races: list[OrderRace]) -> list[str]:
    """All races of one way in a few lines."""
    buyers = len(races[0].wishes)
    with_all = [race.buyers_with(WANTED) for race in races]
    slowest = [race.seconds * 1000 for race in races]
    lines = {
        "Right races": f"{sum(race.right for race in races)} of {len(races)}",
        "Races in which a buyer had only a part": sum(race.with_a_part > 0 for race in races),
        "Races with an error": sum(bool(race.errors) for race in races),
        "Races in which the tables say something else": sum(not r.tables_agree for r in races),
        "Buyers with three seats in one race": f"fewest {min(with_all)}, most {max(with_all)}",
        "Fewest buyers inside together": f"{min(r.inside for r in races)} of {buyers}",
        "The slowest answer of a race": f"middle {median(slowest):.1f} ms, "
        f"longest {max(slowest):.1f} ms",
        "Right in every race (entry 82)": "yes" if all(race.right for race in races) else "NO",
    }
    errors = count_errors([error for race in races for error in race.errors])
    return [name, *(f"  {what + ':':<46}{text}" for what, text in lines.items()), *errors, ""]


HEAD = "race  inside  all three  a part  none  errors  tables agree  right  milliseconds"


def table(name: str, races: list[OrderRace]) -> list[str]:
    """Every race as one line: how many buyers had what."""
    lines = ["", f"{name}. How many buyers had what:", HEAD]
    for number, race in enumerate(races, start=1):
        none = race.buyers_with(0) - len(race.errors)
        agree, right = ("yes" if good else "no" for good in (race.tables_agree, race.right))
        lines.append(
            f"{number:>4}  {race.inside:>6}  {race.buyers_with(WANTED):>9}  {race.with_a_part:>6}"
            f"  {none:>4}  {len(race.errors):>6}  {agree:>12}  {right:>5}"
            f"  {race.seconds * 1000:>12.1f}"
        )
    return lines


def main() -> None:
    prepare()
    head = settings()
    pairs = run_races(engine, two_buyers(ROUNDS))
    of_way = {name: pairs[number :: len(WAYS)] for number, name in enumerate(WAYS)}
    crowd = run_races(engine, the_crowd(ROUNDS, START_NUMBER), SEATS_FOR_THE_CROWD)
    _, check = run_check()

    lines = [
        "Several seats at the same moment: three ways for two buyers, and then a crowd.",
        "Written by race/orders.py. Do not change it by hand.",
        "",
        *head,
        "Buyers:    each has a thread and a database connection of its own",
        "Races:     each begins with empty tables and new free seats",
        "Right:     all buyers were inside before the signal, no error, everybody has three",
        "           seats or none, somebody has three, no seat is held twice, and the tables",
        "           say the same (entry 82)",
        "Time:      from the start signal until the slowest answer. It decides nothing.",
        "Not shown: that way 3 needs its ORDER BY. New rows lie on the disk in the order of their",
        "           numbers, so here Postgres would lock them in this order by itself. The test",
        "           test_the_smallest_number_is_locked_first shows it.",
        "",
        "TWO BUYERS want the same three free seats, one as 1, 2, 3 and the other as 3, 2, 1.",
        f"The three ways take turns, {ROUNDS} races each.",
        "",
    ]
    for name, races in of_way.items():
        lines += block(name, races)
    lines += [
        f"THE CROWD: {CROWD} buyers and {SEATS_FOR_THE_CROWD} free seats, {ROUNDS} races. Each "
        f"buyer wants {WANTED} seats,",
        f"by chance and in any order. The start number of the chance is {START_NUMBER}.",
        "",
        *block("Way 3 with the crowd", crowd),
        "The rules of the checking script were asked after every race. This is the script itself",
        "after the last one.",
        "",
        *check,
    ]
    for name, races in (*of_way.items(), ("Way 3 with the crowd", crowd)):
        lines += table(name, races)
    write("race_orders.txt", lines)


if __name__ == "__main__":
    main()
