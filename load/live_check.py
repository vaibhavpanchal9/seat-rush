"""Ten buyers for a minute on the live service (4.10). A small check, and no load test.

    COMMIT=... docker compose run --rm --no-deps -T race python -m load.live_check live \\
        > results/live_check.txt

It is the only script here that sends work to the live service, and it does so only with the word
"live". Without it, it asks the service in Docker, to try the script out. It runs only once on the
same tables, because it makes ten accounts.

Right is: every account is made, every buyer gets in, all 80 seats are held and booked, and the map
shows them as booked afterwards. A login may get 503 and tries again. Anything else is an error.
Then everybody stops after their step, the file says so, and the script ends with 1.
"""

import http.client
import json
import os
import secrets
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from statistics import median
from threading import Barrier, Event
from time import monotonic, sleep
from uuid import uuid4

BUYERS, SEATS_EACH = 10, 8
THINK, AGAIN = 1, 7  # seconds
LONGEST_REQUEST = 30  # seconds


class Wrong(Exception):
    """An answer that is not right."""


class Client:
    """One connection. It keeps the seconds of every request."""

    def __init__(self, live: bool):
        kind = http.client.HTTPSConnection if live else http.client.HTTPConnection
        host = "seat-rush.onrender.com" if live else "service:8000"
        self.connection = kind(host, timeout=LONGEST_REQUEST)
        self.connection.connect()  # so that no measured time has the connecting in it
        self.headers: dict[str, str] = {}

    def connect_again(self) -> None:
        self.connection.close()
        self.connection.connect()

    def ask(self, method: str, path: str, right: tuple[int, ...], body=None, **headers):
        """The status, the answer, its headers, and the seconds."""
        all_headers = self.headers | headers | {"Content-Type": "application/json"}
        begin = monotonic()
        try:
            self.connection.request(method, path, json.dumps(body) if body else None, all_headers)
            answer = self.connection.getresponse()
            content = answer.read()
        except (OSError, http.client.HTTPException) as error:
            raise Wrong(f"{method} {path.split('/')[1]}: {type(error).__name__}") from None
        seconds = monotonic() - begin
        if answer.status not in right:
            raise Wrong(f"{method} {path.split('/')[1]}: answer {answer.status}")
        return answer.status, json.loads(content), answer.headers, seconds


@dataclass
class Numbers:
    first_logins: list[tuple[int, float]] = field(default_factory=list)  # the status, the seconds
    login_tries: list[int] = field(default_factory=list)  # of each buyer who got in
    seconds: dict[str, list[float]] = field(
        default_factory=lambda: {"map": [], "hold": [], "confirm": []}
    )
    copies: int = 0
    bookings: list[tuple[int, int]] = field(default_factory=list)  # booking, seat
    errors: list[str] = field(default_factory=list)


def health(client: Client) -> list[float]:
    return [client.ask("GET", "/health", (200,))[3] for _ in range(10)]


def last_evening(client: Client) -> dict:
    """The last evening on sale, about six months from now. The list shows only the next 14. The
    evenings are made in the order of their dates, so it is the last id."""
    first = client.ask("GET", "/shows", (200,))[1][0]["id"]
    found, number, missing = None, first + 170, 0
    while missing < 3:
        status, show, _, _ = client.ask("GET", f"/shows/{number}", (200, 404))
        found, missing = (show, 0) if status == 200 else (found, missing + 1)
        number += 1
    if found is None or found["title"] != "The Evening Show" or found["free_seats"] != 200:
        raise Wrong("there is no last evening with 200 free seats")
    return found


def log_in(client: Client, account: dict, together: Barrier, numbers: Numbers) -> None:
    together.wait()
    for number in range(1, 11):
        status, answer, headers, seconds = client.ask("POST", "/auth/login", (200, 503), account)
        if number == 1:
            numbers.first_logins.append((status, seconds))
        if status == 200:
            client.headers["Authorization"] = f"Bearer {answer['access_token']}"
            numbers.login_tries.append(number)
            return
        sleep(int(headers["Retry-After"]))
    raise Wrong("a buyer did not get in after 10 tries")


def buy(client: Client, show: int, seats: list[int], numbers: Numbers, stop: Event) -> None:
    for n, seat in enumerate(seats):
        if n > 0:
            sleep(AGAIN)
        if stop.is_set():
            return
        client.connect_again()  # the service closes a connection after 5 quiet seconds
        _, _, headers, seconds = client.ask("GET", f"/shows/{show}/seats", (200,))
        numbers.seconds["map"].append(seconds)
        numbers.copies += headers["X-Seat-Map"] == "copy"
        sleep(THINK)
        _, held, _, seconds = client.ask("POST", f"/seats/{seat}/hold", (201,))
        numbers.seconds["hold"].append(seconds)
        sleep(THINK)
        path = f"/holds/{held['hold_id']}/confirm"
        _, booked, _, seconds = client.ask(
            "POST", path, (201,), **{"Idempotency-Key": str(uuid4())}
        )
        numbers.seconds["confirm"].append(seconds)
        numbers.bookings.append((booked["booking_id"], booked["seat_id"]))


def times(name: str, seconds: list[float]) -> str:
    if not seconds:
        return f"  {name:<20} no answer"
    return (
        f"  {name:<20} {len(seconds):>3} requests   middle {median(seconds) * 1000:>7.1f} ms   "
        f"slowest {max(seconds) * 1000:>7.1f} ms"
    )


def run(live: bool) -> tuple[list[str], bool]:
    numbers, stop, together = Numbers(), Event(), Barrier(BUYERS)
    begin = datetime.now(UTC)
    before, after, evening = [], [], None

    def careful(work, *values) -> None:
        try:
            work(*values)
        except Exception as error:  # an error is a result too
            numbers.errors.append(str(error) if isinstance(error, Wrong) else type(error).__name__)
            stop.set()

    def check() -> None:
        nonlocal before, after, evening
        first = Client(live)
        before = health(first)
        evening = last_evening(first)
        seat_ids = [seat["id"] for seat in seats_of(first)]
        accounts = [
            {"name": f"live-check-{n:02}", "password": secrets.token_urlsafe(24)}
            for n in range(1, BUYERS + 1)
        ]
        for account in accounts:
            first.ask("POST", "/auth/signup", (201,), account)
        clients = [Client(live) for _ in accounts]
        with ThreadPoolExecutor(BUYERS) as threads:
            for client, account in zip(clients, accounts, strict=True):
                threads.submit(careful, log_in, client, account, together, numbers)
        if stop.is_set():
            return
        with ThreadPoolExecutor(BUYERS) as threads:
            for n, client in enumerate(clients):
                own = seat_ids[n * SEATS_EACH : (n + 1) * SEATS_EACH]
                threads.submit(careful, buy, client, evening["id"], own, numbers, stop)
        sleep(1.5)  # the map may be a second old
        last = Client(live)
        booked = {seat["id"] for seat in seats_of(last) if seat["state"] == "booked"}
        if not stop.is_set() and booked != set(seat_ids[: BUYERS * SEATS_EACH]):
            raise Wrong("the map does not show exactly the booked seats")
        after = health(last)

    def seats_of(client: Client) -> list[dict]:
        return client.ask("GET", f"/shows/{evening['id']}/seats", (200,))[1]

    careful(check)
    got_in = [seconds for status, seconds in numbers.first_logins if status == 200]
    refused = [seconds for status, seconds in numbers.first_logins if status == 503]
    ids, seats = ({row[n] for row in numbers.bookings} for n in (0, 1))
    planned = BUYERS * SEATS_EACH
    if not numbers.errors and not len(numbers.bookings) == len(ids) == len(seats) == planned:
        numbers.errors.append("not every seat was booked exactly once")
    where = "the live service at Render, on the free server" if live else "Docker, only to try"
    lines = [
        "Ten buyers for a minute on the live service. A small check, and no load test.",
        "Written by load/live_check.py. Do not change it by hand.",
        "",
        f"Date:      {begin:%Y-%m-%d %H:%M} UTC",
        f"Commit:    {os.environ['COMMIT']}, the one that was live",
        f"Service:   {where}",
        "Buyers:    one laptop in India, all behind one internet address. So these times hold",
        "           the way to the server and back.",
        f"Evening:   {evening['starts_at'][:10] if evening else 'none'}, the last one on sale. "
        "It has 200 seats.",
        f"Work:      each of the {BUYERS} buyers buys {SEATS_EACH} seats: map, wait {THINK} s, "
        f"hold, wait {THINK} s, confirm, wait {AGAIN} s.",
        "",
        "All ten log in at the same moment",
        f"  Got in at the first try:   {len(got_in)}",
        f"  Were told to try again:    {len(refused)} (503)",
        *([f"  Slowest first answer:      {max(got_in + refused):.2f} s"] if got_in else []),
        f"  Got in at the end:         {len(numbers.login_tries)}, most tries of one buyer: "
        f"{max(numbers.login_tries, default=0)}",
        "",
        "The time until the answer",
        *(times(name, seconds) for name, seconds in numbers.seconds.items()),
        f"  Of the maps, {numbers.copies} were a copy.",
        "",
        "The way to the server and back: /health, one after the other",
        times("before", before),
        times("after", after),
        "",
        f"Bookings:  {len(ids)} of {planned}, of {len(seats)} different seats",
        f"Errors:    {len(numbers.errors)}",
        *(f"  {count} times {error}" for error, count in Counter(numbers.errors).items()),
    ]
    return lines, not numbers.errors


if __name__ == "__main__":
    report, good = run(live=sys.argv[1:] == ["live"])
    print("\n".join(report))
    sys.exit(0 if good else 1)
