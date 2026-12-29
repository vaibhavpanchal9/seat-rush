"""The big runs through the real service over HTTP, written to results/big_runs.txt.

Start it with ./race/run.sh big. The rule is entry 18 of the log. The service runs in a container of
its own, from the live image. Here are only the buyers.
"""

import http.client
import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import count
from statistics import median
from threading import Event, Semaphore
from time import monotonic
from uuid import uuid4

from sqlalchemy import select

from app.accounts import make_token
from app.check import count_cases, one_moment
from app.db import engine
from app.tables import bookings, holds, seats
from race.report import count_errors, prepare, run_check, settings, write
from tests.database import add_buyer, add_show, empty_tables

SERVICE = os.environ.get("SERVICE", "service")
LONGEST_REQUEST = 30  # seconds
DAYS = count(1)  # every run gets an evening of its own


@dataclass
class Run:
    buyers: int
    seats: int
    requests: int  # every request that was sent, also those that failed
    held: int
    taken: int
    booked: int
    errors: list[str]
    slowest: float  # seconds, the slowest request
    seconds: float  # from the start signal until the last buyer is done
    holds_in_table: int
    bookings_in_table: int
    seats_booked: int  # different seats among these bookings
    answers_fit: bool  # every single answer has its row in the tables, and every row its answer
    check_is_green: bool

    @property
    def correct(self) -> bool:
        """Entry 18 of the log says what this means."""
        return (
            not self.errors
            and self.held == self.booked == self.seats
            and self.taken == self.buyers - self.seats
            and self.holds_in_table == self.bookings_in_table == self.seats_booked == self.seats
            and self.slowest <= LONGEST_REQUEST
            and self.answers_fit
            and self.check_is_green
        )


class Buyer:
    """One buyer with one connection. Holds a seat, and confirms the hold if there is one."""

    def __init__(self, buyer_id: int, seat_id: int):
        self.id = buyer_id
        self.headers = {
            "Authorization": f"Bearer {make_token(buyer_id)}",
            "CF-Connecting-IP": f"10.0.{buyer_id // 250}.{buyer_id % 250 + 1}",  # of their own
        }
        self.told_held = self.told_booked = None  # the answers, as rows to compare with the tables
        self.seat_id = seat_id
        self.connection = http.client.HTTPConnection(SERVICE, 8000, timeout=LONGEST_REQUEST)
        self.requests, self.slowest = 0, 0.0
        self.held = self.taken = self.booked = False
        self.error: str | None = None

    def post(self, path: str, **headers: str) -> tuple[int, dict]:
        begin = monotonic()
        self.requests += 1
        try:
            self.connection.request("POST", path, headers=self.headers | headers)
            answer = self.connection.getresponse()
            return answer.status, json.loads(answer.read())
        finally:
            self.slowest = max(self.slowest, monotonic() - begin)

    def buy(self) -> None:
        status, answer = self.post(f"/seats/{self.seat_id}/hold")
        self.held, self.taken = status == 201, status == 409
        if self.held:
            self.told_held = (answer["hold_id"], self.id, answer["seat_id"])
            path = f"/holds/{answer['hold_id']}/confirm"
            status, answer = self.post(path, **{"Idempotency-Key": str(uuid4())})
            self.booked = status == 201
            if self.booked:
                told = (answer["hold_id"], self.id, answer["seat_id"])
                self.told_booked = (answer["booking_id"], *told)
        if not (self.booked or self.taken):
            self.error = f"answer {status}: {answer}"

    def run(self, ready: Semaphore, start: Event) -> float:
        """Connect, wait for the signal, buy. An error is a result too, and it is written down."""
        try:
            self.connection.connect()
        except OSError as error:
            self.error = f"no connection: {type(error).__name__}"
        ready.release()
        start.wait()
        try:
            if self.error is None:
                self.buy()
        except Exception as error:
            self.error = f"{type(error).__name__}: {error}"
        finally:
            self.connection.close()
        return monotonic()


def one_run(threads, buyer_ids: list[int], seat_count: int) -> Run:
    """A new evening, and all buyers at the same moment. Buyer n wants seat n modulo seat_count."""
    with engine.begin() as connection:
        show_id, seat_ids = add_show(connection, starts=f"{next(DAYS)} days", seat_count=seat_count)
    buyers = [Buyer(id, seat_ids[n % seat_count]) for n, id in enumerate(buyer_ids)]

    ready, start = Semaphore(0), Event()
    ends = [threads.submit(buyer.run, ready, start) for buyer in buyers]
    for _ in buyers:
        ready.acquire()
    begin = monotonic()
    start.set()
    seconds = max(end.result() for end in ends) - begin

    of_show = seats.c.show_id == show_id
    with one_moment(engine) as connection:
        green = not any(count_cases(connection).values())
        held = connection.execute(
            select(holds.c.id, holds.c.buyer_id, holds.c.seat_id).join(seats).where(of_show)
        ).all()
        booked = connection.execute(
            select(bookings.c.id, bookings.c.hold_id, bookings.c.buyer_id, bookings.c.seat_id)
            .join(seats)
            .where(of_show)
        ).all()
    told_held = {buyer.told_held for buyer in buyers if buyer.told_held}
    told_booked = {buyer.told_booked for buyer in buyers if buyer.told_booked}
    answers_fit = told_held == {(str(hold), *rest) for hold, *rest in held} and told_booked == {
        (booking, str(hold), *rest) for booking, hold, *rest in booked
    }
    return Run(
        buyers=len(buyers),
        seats=seat_count,
        requests=sum(buyer.requests for buyer in buyers),
        held=sum(buyer.held for buyer in buyers),
        taken=sum(buyer.taken for buyer in buyers),
        booked=sum(buyer.booked for buyer in buyers),
        errors=[buyer.error for buyer in buyers if buyer.error],
        slowest=max(buyer.slowest for buyer in buyers),
        seconds=seconds,
        holds_in_table=len(held),
        bookings_in_table=len(booked),
        seats_booked=len({row.seat_id for row in booked}),
        answers_fit=answers_fit,
        check_is_green=green,
    )


def summary(name: str, runs: list[Run]) -> list[str]:
    errors = [error for run in runs for error in run.errors]
    return [
        f"{name}: {runs[0].buyers} buyers, {runs[0].seats} seat(s), {len(runs)} runs",
        f"  Correct runs:       {sum(run.correct for run in runs)} of {len(runs)}",
        f"  Requests:           {sum(run.requests for run in runs)}",
        f"  Told held:          {sum(run.held for run in runs)}",
        f"  Told taken:         {sum(run.taken for run in runs)}",
        f"  Told booked:        {sum(run.booked for run in runs)}",
        f"  Bookings in table:  {sum(run.bookings_in_table for run in runs)}, "
        f"of {sum(run.seats_booked for run in runs)} different seats",
        f"  Errors:             {len(errors)}",
        *count_errors(errors),
        f"  Answers fit rows:   {sum(run.answers_fit for run in runs)} of {len(runs)} runs",
        f"  Check green after:  {sum(run.check_is_green for run in runs)} of {len(runs)} runs",
        f"  Time of a run:      middle {median(run.seconds for run in runs):.2f} s, "
        f"slowest {max(run.seconds for run in runs):.2f} s",
        f"  Slowest request:    {max(run.slowest for run in runs):.2f} s",
    ]


HEAD = (
    "run  requests  held  taken  booked  errors  bookings  seats  answers  check  correct  seconds"
)


def table(runs: list[Run]) -> list[str]:
    return [
        f"{number:>3}  {run.requests:>8}  {run.held:>4}  {run.taken:>5}  {run.booked:>6}  "
        f"{len(run.errors):>6}  {run.bookings_in_table:>8}  {run.seats_booked:>5}  "
        f"{'fit' if run.answers_fit else 'DO NOT':>7}  "
        f"{'green' if run.check_is_green else 'RED':>5}  {'yes' if run.correct else 'no':>7}  "
        f"{run.seconds:>7.2f}"
        for number, run in enumerate(runs, start=1)
    ]


def main() -> None:
    prepare()
    head = settings()
    empty_tables(engine)
    with engine.begin() as connection:
        buyer_ids = [add_buyer(connection, f"buyer-{n}") for n in range(1000)]
    with ThreadPoolExecutor(1000) as threads:
        one_seat = [one_run(threads, buyer_ids[:200], 1) for _ in range(50)]
        full_hall = [one_run(threads, buyer_ids, 200) for _ in range(10)]
    _, check = run_check()
    write(
        "big_runs.txt",
        [
            "The big runs through the real service, over HTTP. Who gets a seat confirms it.",
            "Written by race/big.py. Do not change it by hand.",
            "",
            *head,
            "Service:   the live image, one process, in a container of its own",
            "Buyers:    each has a thread and an open connection to the service before the signal",
            "",
            *summary("One seat", one_seat),
            *summary("Full hall", full_hall),
            "",
            *check,
            "",
            f"One seat\n{HEAD}",
            *table(one_seat),
            "",
            f"Full hall\n{HEAD}",
            *table(full_hall),
        ],
    )


if __name__ == "__main__":
    main()
