"""Holding and confirming, through the service. After every test the checking script is green."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from time import monotonic, sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import booking
from app.accounts import make_token
from app.check import count_cases, one_moment
from app.db import engine
from app.main import app
from app.tables import bookings, holds, idempotency_keys, seats
from tests.database import add_booking, add_buyer, add_hold, add_show, wait_for_a_lock
from tests.errors import assert_error, without_number


@pytest.fixture(autouse=True)
def nothing_is_broken():
    yield
    with one_moment(engine) as connection:
        assert not any(count_cases(connection).values())


@pytest.fixture
def client():
    with TestClient(app) as client:  # with "with", many threads can share it
        yield client


class Payment:
    """Stands for the pretend payment. It counts, and it can be refused, slow or broken."""

    def __init__(self):
        self.count, self.works, self.seconds, self.breaks = 0, True, 0, False
        self.started = threading.Event()

    def __call__(self):
        self.count += 1
        self.started.set()
        sleep(self.seconds)
        if self.breaks:
            raise RuntimeError("the payment broke")
        return self.works


@pytest.fixture
def payment(monkeypatch):
    payment = Payment()
    monkeypatch.setattr(booking, "take_payment", payment)
    return payment


class World:
    """One evening with three seats, a later evening, and two buyers."""

    def __init__(self, starts="1 day"):
        with engine.begin() as connection:
            add_show(connection, starts="2 days")  # never the one that a test asks for
            self.show, [self.seat, self.other_seat, _] = add_show(
                connection, starts=starts, seat_count=3
            )
            self.asha, self.ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")

    def held(self, ends="2 minutes", seat=None, buyer=None, starts="0 minutes"):
        with engine.begin() as connection:
            return add_hold(connection, seat or self.seat, buyer or self.asha, starts, ends)


@pytest.fixture
def world():
    return World()


def as_buyer(buyer, **headers):
    return {"Authorization": f"Bearer {make_token(buyer)}"} | headers


def hold(client, seat, buyer):
    return client.post(f"/seats/{seat}/hold", headers=as_buyer(buyer))


def confirm(client, hold_id, buyer, key="key-1"):
    headers = as_buyer(buyer, **{"Idempotency-Key": key})
    return client.post(f"/holds/{hold_id}/confirm", headers=headers)


def rows(table):
    with engine.connect() as connection:
        return connection.execute(select(table)).all()


def seat_row(seat):
    with engine.connect() as connection:
        return connection.execute(select(seats).where(seats.c.id == seat)).one()


def now():
    with engine.connect() as connection:
        return connection.scalar(select(func.clock_timestamp()))


def codes(answers):
    return sorted(answer.status_code for answer in answers)


def together(*calls):
    """All calls at the same moment, each in a thread of its own."""
    gate = threading.Barrier(len(calls))

    def one(call):
        gate.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as threads:
        return list(threads.map(one, calls))


# --- Holding --------------------------------------------------------------------------------------


def the_hold(answer):
    """The id and the end. Only the seconds that are left differ from answer to answer."""
    return answer.json()["hold_id"], answer.json()["ends_at"]


def test_hold_a_free_seat(client, world):
    answer = hold(client, world.seat, world.asha)

    [stored] = rows(holds)
    assert answer.status_code == 201
    assert answer.json() == {
        "hold_id": str(stored.id),
        "seat_id": world.seat,
        "ends_at": answer.json()["ends_at"],
        "seconds_left": 120,
    }
    ends_at = datetime.fromisoformat(answer.json()["ends_at"])
    assert ends_at == stored.ends_at == seat_row(world.seat).held_until
    assert ends_at.utcoffset() == timedelta(hours=5, minutes=30)  # the time in India
    assert (stored.seat_id, stored.buyer_id) == (world.seat, world.asha)
    states = {s["id"]: s["state"] for s in client.get(f"/shows/{world.show}/seats").json()}
    assert (states[world.seat], states[world.other_seat]) == ("held", "free")


def test_both_addresses_need_a_token(client, world):
    hold_id = world.held()

    assert client.post(f"/seats/{world.other_seat}/hold").status_code == 401
    without_token = client.post(f"/holds/{hold_id}/confirm", headers={"Idempotency-Key": "k"})
    assert without_token.status_code == 401
    assert len(rows(holds)) == 1
    assert rows(bookings) == []


def test_held_seat_is_taken_for_another_buyer(client, world):
    world.held()

    answer = hold(client, world.seat, world.ravi)

    assert_error(answer, "seat_taken")
    assert len(rows(holds)) == 1


def test_same_buyer_gets_the_same_hold_back(client, world):
    first = hold(client, world.seat, world.asha)
    before = seat_row(world.seat)
    sleep(0.1)
    again = [hold(client, world.seat, world.asha) for _ in range(3)]

    assert first.status_code == 201
    assert codes(again) == [200] * 3
    assert {the_hold(answer) for answer in again} == {the_hold(first)}
    assert seat_row(world.seat) == before
    assert len(rows(holds)) == 1
    assert hold(client, world.seat, world.ravi).status_code == 409


def test_same_buyer_asks_twenty_times_at_the_same_moment(client, world):
    answers = together(*[lambda: hold(client, world.seat, world.asha)] * 20)

    assert codes(answers) == [200] * 19 + [201]
    assert len({the_hold(answer) for answer in answers}) == 1
    assert len(rows(holds)) == 1


def test_own_hold_says_how_many_seconds_are_left(client, world):
    world.held(starts="-80 seconds", ends="40 seconds")

    left = [hold(client, world.seat, world.asha).json()["seconds_left"] for _ in range(2)]

    assert 35 < left[1] < left[0] < 40


def test_same_buyer_gets_a_new_hold_after_the_end(client, world):
    old = world.held(ends="0.2 seconds")
    assert hold(client, world.seat, world.asha).json()["hold_id"] == str(old)
    sleep(0.3)

    answer = hold(client, world.seat, world.asha)

    assert answer.status_code == 201
    assert answer.json()["hold_id"] != str(old)
    assert len(rows(holds)) == 2


def test_own_hold_comes_back_after_the_evening_has_begun(client):
    world = World(starts="0.3 seconds")
    first = hold(client, world.seat, world.asha)
    sleep(0.4)

    again = hold(client, world.seat, world.asha)

    assert (again.status_code, the_hold(again)) == (200, the_hold(first))
    assert hold(client, world.seat, world.ravi).status_code == 410
    assert confirm(client, first.json()["hold_id"], world.asha).status_code == 201


def test_ended_own_hold_does_not_come_back_after_the_evening_has_begun(client):
    world = World(starts="-1 second")
    world.held(starts="-3 minutes", ends="-1 minute")

    assert hold(client, world.seat, world.asha).status_code == 410


def test_seat_that_the_buyer_has_booked_is_taken_for_them_too(client, world):
    hold_id = hold(client, world.seat, world.asha).json()["hold_id"]
    confirm(client, hold_id, world.asha)

    assert hold(client, world.seat, world.asha).status_code == 409  # the time still runs


def test_booked_seat_is_taken_also_after_its_hold(client, world):
    hold_id = world.held(starts="-5 minutes", ends="-3 minutes")
    with engine.begin() as connection:
        add_booking(connection, world.seat, hold_id, world.asha)

    assert hold(client, world.seat, world.ravi).status_code == 409


def test_seat_is_free_again_when_the_hold_has_ended(client, world):
    world.held(ends="0.2 seconds")
    assert hold(client, world.seat, world.ravi).status_code == 409
    sleep(0.3)

    assert hold(client, world.seat, world.ravi).status_code == 201


def test_seat_of_an_evening_that_has_begun(client):
    world = World(starts="-1 second")

    answer = hold(client, world.seat, world.asha)

    assert answer.status_code == 410
    assert answer.json()["detail"].startswith("This evening has begun.")
    assert rows(holds) == []


@pytest.mark.parametrize("seat", [0, -1, 999, 2**63 - 1, 2**63, -(2**63) - 1])
def test_seat_that_does_not_exist(client, world, seat):
    answer = hold(client, seat, world.asha)

    assert_error(answer, "no_such_seat")


def test_good_token_of_a_buyer_who_is_not_there(client, world):
    assert hold(client, world.seat, 999).status_code == 401
    assert hold(client, world.seat, world.asha).status_code == 201  # the seat stayed free


def test_many_buyers_at_the_same_moment(client, world):
    with engine.begin() as connection:
        buyers = [add_buyer(connection, f"buyer-{n}") for n in range(40)]

    answers = together(*(lambda b=b: hold(client, world.seat, b) for b in buyers))

    assert codes(answers) == [201] + [409] * 39
    assert len(rows(holds)) == 1


# --- Confirming -----------------------------------------------------------------------------------


def test_confirm_books_the_seat(client, world, payment):
    hold_id = hold(client, world.seat, world.asha).json()["hold_id"]

    answer = confirm(client, hold_id, world.asha)

    [stored] = rows(bookings)
    assert answer.status_code == 201
    assert answer.json() == {"booking_id": stored.id, "hold_id": hold_id, "seat_id": world.seat}
    assert (stored.seat_id, str(stored.hold_id), stored.buyer_id) == (
        world.seat,
        hold_id,
        world.asha,
    )
    assert payment.count == 1
    states = {s["id"]: s["state"] for s in client.get(f"/shows/{world.show}/seats").json()}
    assert states[world.seat] == "booked"
    assert hold(client, world.seat, world.ravi).status_code == 409


def test_same_key_twice_books_and_pays_once(client, world, payment):
    hold_id = world.held(ends="0.5 seconds")
    first = confirm(client, hold_id, world.asha)
    sleep(0.6)  # the repeated request gets its answer also when the time of the hold is over
    second = confirm(client, hold_id, world.asha)

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert payment.count == len(rows(bookings)) == 1


def test_same_key_at_the_same_moment(client, world, payment):
    hold_id = world.held()
    payment.seconds = 0.2

    answers = together(*[lambda: confirm(client, hold_id, world.asha)] * 5)

    assert codes(answers) == [201] * 5
    assert len({answer.text for answer in answers}) == 1
    assert payment.count == len(rows(bookings)) == 1


def test_two_keys_at_the_same_moment(client, world, payment):
    hold_id = world.held()
    payment.seconds = 0.2

    answers = together(
        lambda: confirm(client, hold_id, world.asha, "key-1"),
        lambda: confirm(client, hold_id, world.asha, "key-2"),
    )

    assert codes(answers) == [201, 409]
    assert payment.count == len(rows(bookings)) == 1


@pytest.mark.parametrize("ends", ["2 minutes", "0.3 seconds"])
def test_new_key_for_a_hold_that_is_booked(client, world, payment, ends):
    hold_id = world.held(ends=ends)
    confirm(client, hold_id, world.asha, "key-1")
    sleep(0 if ends == "2 minutes" else 0.4)

    answer = confirm(client, hold_id, world.asha, "key-2")

    assert answer.status_code == 409  # also after the end: "ended" would sound like "not booked"
    assert "already booked" in answer.json()["detail"]
    assert payment.count == 1


def test_same_key_for_another_hold(client, world, payment):
    first, second = world.held(), world.held(seat=world.other_seat)
    booked = confirm(client, first, world.asha)

    answer = confirm(client, second, world.asha)

    assert answer.status_code == 422
    assert "another hold" in answer.json()["detail"]
    assert payment.count == len(rows(bookings)) == 1
    assert confirm(client, second, world.asha, "key-2").status_code == 201
    assert confirm(client, first, world.asha).json() == booked.json()  # key-1 keeps its answer


def test_same_key_for_two_holds_at_the_same_moment(client, world, payment):
    """They lock two different seats. So the key itself has to stop the second payment."""
    first, second = world.held(), world.held(seat=world.other_seat)
    payment.seconds = 0.3

    answers = together(
        lambda: confirm(client, first, world.asha), lambda: confirm(client, second, world.asha)
    )

    assert codes(answers) == [201, 422]
    assert payment.count == len(rows(bookings)) == 1


def test_two_buyers_may_use_the_same_key(client, world, payment):
    first, second = world.held(), world.held(seat=world.other_seat, buyer=world.ravi)

    assert confirm(client, first, world.asha).status_code == 201
    assert confirm(client, second, world.ravi).status_code == 201


@pytest.mark.parametrize("key", [None, "", "   ", "k" * 101])
def test_bad_key(client, world, payment, key):
    headers = as_buyer(world.asha) | ({} if key is None else {"Idempotency-Key": key})

    answer = client.post(f"/holds/{world.held()}/confirm", headers=headers)

    assert answer.status_code == 400
    assert "1 to 100 characters" in answer.json()["detail"]
    assert payment.count == 0


def test_longest_key(client, world):
    assert confirm(client, world.held(), world.asha, "k" * 100).status_code == 201


def test_hold_of_another_buyer_looks_like_no_hold(client, world, payment):
    hold_id = world.held()
    confirm(client, world.held(seat=world.other_seat), world.asha, "used")

    for key in ("key-1", "used"):
        other, nothing = (
            confirm(client, hold_id, world.ravi, key),
            confirm(client, uuid4(), world.ravi, key),
        )
        assert other.status_code == nothing.status_code == 404
        assert without_number(other) == without_number(nothing)
    assert payment.count == 1
    assert confirm(client, hold_id, world.asha).status_code == 201  # it stayed as it was


def test_ended_hold(client, world, payment):
    hold_id = world.held(starts="-2 minutes", ends="-1 second")

    answer = confirm(client, hold_id, world.asha)

    assert_error(answer, "hold_ended")
    assert payment.count == 0
    assert rows(bookings) == rows(idempotency_keys) == []


@pytest.mark.parametrize("next_buyer", ["holds", "has booked"])
def test_ended_hold_when_somebody_else_has_the_seat(client, world, payment, next_buyer):
    old = world.held(starts="-2 minutes", ends="-1 second")
    new = hold(client, world.seat, world.ravi).json()["hold_id"]
    if next_buyer == "has booked":
        confirm(client, new, world.ravi)

    assert confirm(client, old, world.asha).status_code == 410
    assert str(seat_row(world.seat).hold_id) == new


def test_refused_payment(client, world, payment):
    hold_id = world.held()
    before = seat_row(world.seat)
    payment.works = False

    first, again = confirm(client, hold_id, world.asha), confirm(client, hold_id, world.asha)

    assert first.status_code == again.status_code == 402
    assert without_number(first) == without_number(again)
    assert payment.count == 1
    assert rows(bookings) == []
    assert seat_row(world.seat) == before

    payment.works = True
    assert confirm(client, hold_id, world.asha, "key-2").status_code == 201
    assert confirm(client, hold_id, world.asha).status_code == 402  # key-1 keeps its answer
    other_hold = world.held(seat=world.other_seat)
    assert confirm(client, other_hold, world.asha).status_code == 422  # and it stays used
    assert payment.count == 2


def test_payment_that_breaks_leaves_nothing_behind(world, payment):
    hold_id = world.held()
    payment.breaks = True
    with TestClient(app, raise_server_exceptions=False) as client:
        assert confirm(client, hold_id, world.asha).status_code == 500
        assert rows(bookings) == rows(idempotency_keys) == []

        payment.breaks = False
        assert confirm(client, hold_id, world.asha).status_code == 201


def test_nothing_in_a_request_reaches_the_payment(client, world):
    headers = as_buyer(world.asha, **{"Idempotency-Key": "k", "X-Payment": "fail"})
    wish = {"works": False, "seconds": 5, "fail": True}

    answer = client.post(f"/holds/{world.held()}/confirm", headers=headers, json=wish, params=wish)

    assert answer.status_code == 201
    assert answer.elapsed.total_seconds() < 2


def test_confirm_after_the_evening_has_begun(client):
    world = World(starts="0.3 seconds")
    hold_id = hold(client, world.seat, world.asha).json()["hold_id"]
    sleep(0.4)

    assert hold(client, world.other_seat, world.ravi).status_code == 410
    assert confirm(client, hold_id, world.asha).status_code == 201


@pytest.mark.parametrize("works", [True, False])
def test_hold_ends_while_its_payment_runs_and_another_buyer_asks(client, world, payment, works):
    hold_id = world.held(ends="0.4 seconds")
    payment.seconds, payment.works = 1.5, works

    with ThreadPoolExecutor(2) as threads:
        first = threads.submit(confirm, client, hold_id, world.asha)
        assert payment.started.wait(5)
        sleep(0.5)  # now the hold has ended, and the payment still runs
        second = threads.submit(hold, client, world.seat, world.ravi)
        wait_for_a_lock()  # the other buyer has to wait for the end of the payment

    assert first.result().status_code == (201 if works else 402)
    assert second.result().status_code == (409 if works else 201)
    if not works:
        # The two minutes begin after the waiting, not before it.
        ends_at = datetime.fromisoformat(second.result().json()["ends_at"])
        assert (ends_at - now()).total_seconds() > 119.5


def test_evening_begins_while_the_next_buyer_waits_for_a_refused_payment(client, payment):
    world = World(starts="1 second")
    hold_id = world.held(ends="0.3 seconds")
    payment.seconds, payment.works = 1.5, False

    with ThreadPoolExecutor(2) as threads:
        first = threads.submit(confirm, client, hold_id, world.asha)
        assert payment.started.wait(5)
        sleep(0.4)
        second = threads.submit(hold, client, world.seat, world.ravi)
        wait_for_a_lock()

    assert first.result().status_code == 402
    assert second.result().status_code == 410


def test_hold_ends_while_confirm_waits_for_the_lock(client, world, payment):
    hold_id = world.held(ends="0.5 seconds")

    with ThreadPoolExecutor(1) as thread:
        with engine.begin() as connection:
            connection.execute(select(seats).where(seats.c.id == world.seat).with_for_update())
            answer = thread.submit(confirm, client, hold_id, world.asha)
            wait_for_a_lock()
            assert seat_row(world.seat).held_until > now()  # it began to wait in time
            sleep(0.6)

    assert answer.result().status_code == 410
    assert payment.count == 0


def test_hold_ends_while_confirm_waits_for_its_key(world, payment):
    """The same key runs for another hold. That payment breaks, and then the key is free again."""
    first, second = world.held(), world.held(ends="0.5 seconds", seat=world.other_seat)
    payment.seconds, payment.breaks = 1, True

    with TestClient(app, raise_server_exceptions=False) as client, ThreadPoolExecutor(2) as threads:
        breaks = threads.submit(confirm, client, first, world.asha)
        assert payment.started.wait(5)
        late = threads.submit(confirm, client, second, world.asha)
        wait_for_a_lock()
        assert seat_row(world.other_seat).held_until > now()  # it began to wait in time

    assert breaks.result().status_code == 500
    assert late.result().status_code == 410
    assert payment.count == 1


def test_seat_map_answers_while_a_payment_runs(client, world, payment):
    hold_id = world.held()
    payment.seconds = 0.5

    with ThreadPoolExecutor(1) as thread:
        slow = thread.submit(confirm, client, hold_id, world.asha)
        assert payment.started.wait(5)
        begin = monotonic()
        assert client.get(f"/shows/{world.show}/seats").status_code == 200
        assert monotonic() - begin < 0.3
        assert slow.result().status_code == 201


# --- Letting go -----------------------------------------------------------------------------------


def let_go(client, hold_id, buyer):
    return client.delete(f"/holds/{hold_id}", headers=as_buyer(buyer))


def test_let_go_makes_the_seat_free(client, world):
    before = now()
    hold_id = hold(client, world.seat, world.asha).json()["hold_id"]

    answer = let_go(client, hold_id, world.asha)

    assert (answer.status_code, answer.content) == (204, b"")
    [stored] = rows(holds)
    assert before < stored.started_at < stored.ends_at < now()
    assert seat_row(world.seat).held_until == stored.ends_at
    assert hold(client, world.seat, world.ravi).status_code == 201


def test_the_same_buyer_can_hold_again_after_letting_go(client, world):
    first = hold(client, world.seat, world.asha).json()["hold_id"]
    let_go(client, first, world.asha)

    again = hold(client, world.seat, world.asha)
    assert again.status_code == 201
    assert again.json()["hold_id"] != first
    assert confirm(client, first, world.asha).status_code == 410


def test_only_the_buyer_who_has_the_hold_can_let_it_go(client, world):
    hold_id = world.held()
    before = rows(holds), seat_row(world.seat)

    assert client.delete(f"/holds/{hold_id}").status_code == 401
    other, nothing = let_go(client, hold_id, world.ravi), let_go(client, uuid4(), world.ravi)
    assert (other.status_code, nothing.status_code) == (404, 404)
    assert without_number(other) == without_number(nothing)
    assert (rows(holds), seat_row(world.seat)) == before


def test_let_go_twice(client, world):
    hold_id = world.held()
    let_go(client, hold_id, world.asha)
    before = rows(holds), seat_row(world.seat)

    assert let_go(client, hold_id, world.asha).status_code == 204
    assert (rows(holds), seat_row(world.seat)) == before


def test_let_go_a_hold_that_has_ended_by_itself(client, world):
    hold_id = world.held(starts="-3 minutes", ends="-1 minute")
    before = rows(holds), seat_row(world.seat)

    assert let_go(client, hold_id, world.asha).status_code == 204
    assert (rows(holds), seat_row(world.seat)) == before


@pytest.mark.parametrize("then", ["held", "booked"])
def test_an_old_request_does_not_touch_the_next_buyer(client, world, then):
    old = world.held()
    let_go(client, old, world.asha)
    new = hold(client, world.seat, world.ravi).json()["hold_id"]
    if then == "booked":
        assert confirm(client, new, world.ravi).status_code == 201
    before = sorted(rows(holds)), seat_row(world.seat)

    assert let_go(client, old, world.asha).status_code == 204
    assert (sorted(rows(holds)), seat_row(world.seat)) == before


def test_a_booking_is_final(client, world):
    hold_id = world.held()
    confirm(client, hold_id, world.asha)
    before = rows(holds), seat_row(world.seat)

    answer = let_go(client, hold_id, world.asha)
    assert answer.status_code == 409
    assert "final" in answer.json()["detail"]
    assert (rows(holds), seat_row(world.seat)) == before


@pytest.mark.parametrize(("works", "expected"), [(True, 409), (False, 204)])
def test_let_go_while_the_payment_runs(client, world, payment, works, expected):
    """It waits for the lock. If the payment works, it wins. If not, the seat is free then."""
    payment.seconds, payment.works = 0.5, works
    hold_id = world.held()
    with ThreadPoolExecutor(1) as threads:
        confirming = threads.submit(confirm, client, hold_id, world.asha)
        payment.started.wait(5)
        assert let_go(client, hold_id, world.asha).status_code == expected
        assert confirming.result().status_code == (201 if works else 402)

    assert seat_row(world.seat).booked is works
    assert hold(client, world.seat, world.ravi).status_code == (409 if works else 201)


def test_hold_ends_while_letting_go_waits_for_the_lock(client, world):
    """The clock is read after the waiting. Otherwise the hold would get an end in the past."""
    hold_id = world.held(starts="-119 seconds", ends="1 second")
    with ThreadPoolExecutor(1) as threads:
        with engine.begin() as other:
            other.execute(select(seats).where(seats.c.id == world.seat).with_for_update())
            before = rows(holds)
            asked = threads.submit(let_go, client, hold_id, world.asha)
            wait_for_a_lock()
            assert now() < before[0].ends_at  # it began to wait in time
            sleep(1.1)
        assert asked.result().status_code == 204
    assert rows(holds) == before


def test_let_go_and_confirm_at_the_same_moment(client, world, payment):
    """Many times: exactly one of the two works."""
    won = []
    for n in range(40):
        with engine.begin() as connection:
            _, [seat] = add_show(connection, starts=f"{n + 3} days")
            buyer = add_buyer(connection, f"buyer-{n}")
            hold_id = add_hold(connection, seat, buyer)
        calls = [
            lambda b=buyer, h=hold_id: let_go(client, h, b).status_code,
            lambda b=buyer, h=hold_id: confirm(client, h, b).status_code,
        ]
        answers = tuple(together(*calls))
        assert answers in [(204, 410), (409, 201)]
        assert seat_row(seat).booked == (answers == (409, 201))
        won.append(answers[0])
    assert payment.count == won.count(409)
    assert len(set(won)) == 2  # both came first at some time, so the test has tried both
