"""Orders, through the service: several seats at once, all or none, and one payment.

After every test the checking script is green.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from time import sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import app.orders
from app import booking, db
from app.check import count_cases, one_moment
from app.db import engine
from app.main import app as service
from app.seed import seed_rush
from app.tables import RUSH, bookings, holds, idempotency_keys, orders, seats, shows
from tests import test_booking as one_seat
from tests.database import add_booking, add_buyer, add_hold, add_order, add_show, wait_for_a_lock
from tests.errors import assert_error, without_number
from tests.test_booking import Payment, as_buyer, codes, now, rows, seat_row, together


@pytest.fixture(autouse=True)
def nothing_is_broken():
    yield
    with one_moment(engine) as connection:
        assert not any(count_cases(connection).values())


@pytest.fixture
def client():
    with TestClient(service) as client:  # with "with", many threads can share it
        yield client


@pytest.fixture
def payment(monkeypatch):
    payment = Payment()
    for part in (booking, app.orders):
        monkeypatch.setattr(part, "take_payment", payment)
    return payment


class World:
    """One evening with eight seats, a later evening with one, and two buyers."""

    def __init__(self, starts="1 day"):
        with engine.begin() as connection:
            _, [self.later_seat] = add_show(connection, starts="2 days")
            self.show, self.seats = add_show(connection, starts=starts, seat_count=8)
            self.asha, self.ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")

    def ordered(self, seat_ids=None, starts="0 minutes", ends="2 minutes"):
        """An order of Asha that is there already. Usually it has the first three seats."""
        with engine.begin() as connection:
            return add_order(connection, seat_ids or self.seats[:3], self.asha, starts, ends)

    def held(self, seat, buyer, booked=False, starts="0 minutes", ends="2 minutes"):
        """A hold of one seat, and maybe its booking."""
        with engine.begin() as connection:
            hold_id = add_hold(connection, seat, buyer, starts, ends)
            if booked:
                add_booking(connection, seat, hold_id, buyer)
            return hold_id


@pytest.fixture
def world():
    return World()


def put(client, seat_ids, buyer, number=None):
    path = f"/orders/{number or uuid4()}"
    return client.put(path, json={"seat_ids": seat_ids}, headers=as_buyer(buyer))


def confirm(client, number, buyer, key="key-1"):
    headers = as_buyer(buyer, **{"Idempotency-Key": key})
    return client.post(f"/orders/{number}/confirm", headers=headers)


def let_go(client, number, buyer):
    return client.delete(f"/orders/{number}", headers=as_buyer(buyer))


def everything():
    """All rows that an order can change, to compare them before and after."""
    tables = (orders, holds, seats, bookings, idempotency_keys)
    return [sorted(rows(table), key=str) for table in tables]


def states(client, world):
    return [seat["state"] for seat in client.get(f"/shows/{world.show}/seats").json()]


# --- Holding --------------------------------------------------------------------------------------


def test_an_order_holds_all_its_seats(client, world):
    a, b, c, *_ = world.seats
    number = uuid4()

    answer = put(client, [c, a, b], world.asha, number)

    assert answer.status_code == 201
    assert answer.json() == {
        "order_id": str(number),
        "seat_ids": [a, b, c],
        "ends_at": answer.json()["ends_at"],
        "seconds_left": 120,
    }
    [order] = rows(orders)
    assert (order.id, order.buyer_id) == (number, world.asha)
    stored = rows(holds)
    assert sorted(one.seat_id for one in stored) == [a, b, c]
    assert len({one.id for one in stored}) == 3  # every seat has a hold of its own
    for one in stored:
        assert (one.order_id, one.buyer_id) == (number, world.asha)
        assert one.ends_at == datetime.fromisoformat(answer.json()["ends_at"])
        assert (seat_row(one.seat_id).hold_id, seat_row(one.seat_id).held_until) == (
            one.id,
            one.ends_at,
        )
    assert states(client, world) == ["held"] * 3 + ["free"] * 5


def test_if_some_seats_are_taken_none_is_held(client, world):
    free, held, booked, ended, own, in_an_order, *_ = world.seats
    world.held(held, world.ravi)
    world.held(booked, world.ravi, booked=True, starts="-5 minutes", ends="-3 minutes")
    world.held(own, world.asha)
    world.ordered([in_an_order])
    world.ordered([ended], "-5 minutes", "-3 minutes")
    before = everything()
    number = uuid4()

    answer = put(client, [ended, own, booked, free, held, in_an_order], world.asha, number)

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Some of these seats are taken, so none is held.",
        "code": "seats_taken",
        "request": answer.headers["X-Request-ID"],
        "seat_ids": [held, booked, own, in_an_order],
    }
    assert everything() == before
    # The number is not used up. Without the taken seats it becomes an order.
    assert put(client, [free, ended], world.asha, number).status_code == 201


def test_the_same_request_twice_is_one_order(client, world):
    number, three = uuid4(), world.seats[:3]
    first = put(client, three, world.asha, number)
    before = everything()
    sleep(0.1)
    again = [put(client, seat_ids, world.asha, number) for seat_ids in (three, three[::-1])]

    assert first.status_code == 201
    assert codes(again) == [200, 200]
    for answer in again:
        assert answer.json()["seconds_left"] < 119.95
        assert answer.json() | {"seconds_left": 120} == first.json()
    assert everything() == before


def test_the_same_request_eight_times_at_the_same_moment(client, world):
    number, two = uuid4(), world.seats[:2]  # 16 seats, because a buyer may hold 20 in a minute

    answers = together(*[lambda: put(client, two, world.asha, number)] * 8)

    assert codes(answers) == [200] * 7 + [201]
    assert len({answer.json()["ends_at"] for answer in answers}) == 1
    assert (len(rows(orders)), len(rows(holds))) == (1, 2)


@pytest.mark.parametrize("who", ["somebody else", "fewer seats", "more seats", "another seat"])
def test_a_number_belongs_to_one_order(client, world, who):
    a, b, c, d, *_ = world.seats
    number = world.ordered([a, b, c])
    before = everything()
    buyer = world.ravi if who == "somebody else" else world.asha
    wanted = {"fewer seats": [a, b], "more seats": [a, b, c, d], "another seat": [a, b, d]}

    answer = put(client, wanted.get(who, [a, b, c]), buyer, number)

    assert_error(answer, "order_used")
    assert everything() == before


def test_seats_of_two_evenings(client, world):
    assert_error(put(client, [world.seats[0], world.later_seat], world.asha), "different_evenings")
    assert rows(orders) == rows(holds) == []


def test_an_evening_that_has_begun(client):
    world = World(starts="-1 second")

    assert_error(put(client, world.seats[:2], world.asha), "show_has_begun")
    assert rows(orders) == rows(holds) == []


@pytest.mark.parametrize("which", ["not there", "of the rush"])
def test_a_seat_that_nobody_can_order(client, world, which):
    seat = 999
    if which == "of the rush":
        seed_rush(engine)
        with engine.connect() as connection:
            seat = connection.scalar(select(seats.c.id).join(shows).where(shows.c.hall == RUSH))

    for seat_ids in ([seat], [world.seats[0], seat]):
        assert_error(put(client, seat_ids, world.asha), "no_such_seat")
    assert rows(orders) == rows(holds) == []


@pytest.mark.parametrize(
    ("seat_ids", "problem"),
    [
        ([], "too_short"),
        ([1, 2, 3, 4, 5, 6, 7], "too_long"),
        ([1, 2, 1], "seat_twice"),
        ([1, 0], "greater_than_equal"),
        ([2**63], "less_than"),
        (["a"], "int_parsing"),
        (None, "list_type"),
    ],
)
def test_a_wrong_list_of_seats(client, world, seat_ids, problem):
    """The answer names the mistake once, although the limit reads the body too."""
    answer = put(client, seat_ids, world.asha)

    assert answer.status_code == 422
    assert answer.json()["fields"] == [{"in": "body", "field": "seat_ids", "problem": problem}]
    assert rows(orders) == []


def test_a_number_that_is_no_uuid(client, world):
    answer = put(client, world.seats[:2], world.asha, "one")

    assert answer.json()["fields"] == [
        {"in": "path", "field": "order_id", "problem": "uuid_parsing"}
    ]


def test_six_seats_are_the_most(client, world):
    assert put(client, world.seats[:7], world.asha).status_code == 422
    assert put(client, world.seats[:6], world.asha).status_code == 201


def test_all_three_addresses_need_a_token(client, world):
    path = f"/orders/{world.ordered()}"
    before = everything()

    assert client.put(path, json={"seat_ids": world.seats[:3]}).status_code == 401
    assert client.post(f"{path}/confirm", headers={"Idempotency-Key": "k"}).status_code == 401
    assert client.delete(path).status_code == 401
    assert everything() == before


def test_good_token_of_a_buyer_who_is_not_there(client, world):
    assert_error(put(client, world.seats[:2], 999), "not_logged_in")
    assert put(client, world.seats[:2], world.asha).status_code == 201  # the seats stayed free


def test_the_description_names_both_good_answers(client):
    described = client.get("/openapi.json").json()["paths"]["/orders/{order_id}"]["put"]
    assert {"200", "201"} <= set(described["responses"])


# --- The order of the locks -----------------------------------------------------------------------


@pytest.mark.parametrize("what", ["hold", "confirm", "let go"])
def test_the_smallest_number_is_locked_first(client, world, what):
    """Somebody keeps the lock of the smallest seat, and an order waits for it. Then its other seats
    are still free of locks. No luck is needed.

    The rows are written with the smallest seat at the end. In a small table Postgres reads them as
    they lie on the disk. So without ORDER BY it would lock the smallest one last.
    """
    first, *others = world.seats[:4]
    backwards = [*others[::-1], first]
    number = world.ordered(backwards, *(["-5 minutes", "-3 minutes"] if what == "hold" else []))
    ask = {
        "hold": lambda: put(client, backwards, world.asha),
        "confirm": lambda: confirm(client, number, world.asha),
        "let go": lambda: let_go(client, number, world.asha),
    }[what]

    with ThreadPoolExecutor(1) as thread:
        with engine.begin() as somebody:
            somebody.execute(select(seats).where(seats.c.id == first).with_for_update())
            asked = thread.submit(ask)
            wait_for_a_lock()
            with engine.begin() as another:  # NOWAIT: an error, if one of them is locked
                rest = select(seats.c.id).where(seats.c.id.in_(others))
                assert len(another.execute(rest.with_for_update(nowait=True)).all()) == 3
        assert asked.result().status_code == (204 if what == "let go" else 201)


def test_two_orders_in_opposite_directions(client, world):
    """Somebody keeps the lock of the seat in the middle until both orders wait. If each of them
    locked its seats in the order of its request, both would have one seat and wait for the other's.
    """
    a, b, c, *_ = world.seats
    with ThreadPoolExecutor(2) as threads:
        with engine.begin() as somebody:
            somebody.execute(select(seats).where(seats.c.id == b).with_for_update())
            asked = [
                threads.submit(put, client, [a, b, c], world.asha),
                threads.submit(put, client, [c, b, a], world.ravi),
            ]
            wait_for_a_lock(count=2)
        answers = [one.result() for one in asked]

    assert codes(answers) == [201, 409]
    assert len(rows(holds)) == 3
    assert len({one.buyer_id for one in rows(holds)}) == 1


def test_the_evening_begins_while_an_order_waits_for_a_lock(client):
    """The clock is read after the waiting. A time from before would be too old."""
    world = World(starts="0.5 seconds")
    with ThreadPoolExecutor(1) as thread:
        with engine.begin() as somebody:
            somebody.execute(select(seats).where(seats.c.id == world.seats[1]).with_for_update())
            asked = thread.submit(put, client, world.seats[:3], world.asha)
            wait_for_a_lock()
            begins = somebody.scalar(select(shows.c.starts_at).where(shows.c.id == world.show))
            assert now() < begins  # it began to wait in time
            sleep(0.6)
        assert_error(asked.result(), "show_has_begun")


def test_an_order_that_waits_too_long_leaves_nothing_behind(client, world, monkeypatch):
    monkeypatch.setattr(db, "STATEMENT_SECONDS", 0.3)
    number, three = uuid4(), world.seats[:3]
    with ThreadPoolExecutor(1) as thread, engine.begin() as somebody:
        somebody.execute(select(seats).where(seats.c.id == three[1]).with_for_update())
        answer = thread.submit(put, client, three, world.asha, number).result(timeout=3)

    assert_error(answer, "database_down")
    assert rows(orders) == rows(holds) == []
    assert put(client, three, world.asha, number).status_code == 201


# --- Confirming -----------------------------------------------------------------------------------


def test_one_payment_books_all_seats(client, world, payment):
    number = world.ordered()

    answer = confirm(client, number, world.asha)

    stored = rows(bookings)
    assert answer.status_code == 201
    assert answer.json() == {
        "order_id": str(number),
        "bookings": [{"booking_id": one.id, "seat_id": one.seat_id} for one in stored],
    }
    assert [one.seat_id for one in stored] == world.seats[:3]
    assert {(one.seat_id, one.hold_id, one.buyer_id) for one in stored} == {
        (one.seat_id, one.id, world.asha) for one in rows(holds)
    }
    assert payment.count == 1
    assert states(client, world) == ["booked"] * 3 + ["free"] * 5


def test_the_same_confirm_eight_times_at_the_same_moment(client, world, payment):
    number = world.ordered()
    payment.seconds = 0.2

    answers = together(*[lambda: confirm(client, number, world.asha)] * 8)

    assert codes(answers) == [201] * 8
    assert len({answer.text for answer in answers}) == 1
    assert (payment.count, len(rows(bookings))) == (1, 3)


def test_the_same_confirm_again_after_the_end(client, world, payment):
    number = world.ordered(ends="0.5 seconds")
    first = confirm(client, number, world.asha)
    sleep(0.6)
    second = confirm(client, number, world.asha)

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert (payment.count, len(rows(bookings))) == (1, 3)


def test_two_keys_at_the_same_moment(client, world, payment):
    number = world.ordered()
    payment.seconds = 0.2

    answers = together(
        lambda: confirm(client, number, world.asha, "key-1"),
        lambda: confirm(client, number, world.asha, "key-2"),
    )

    assert codes(answers) == [201, 409]
    assert (payment.count, len(rows(bookings))) == (1, 3)


def test_an_order_that_is_booked(client, world, payment):
    """Also after the end: "ended" would sound like "not booked"."""
    number = world.ordered(ends="0.4 seconds")
    confirm(client, number, world.asha)
    for pause in (0, 0.5):
        sleep(pause)
        assert_error(confirm(client, number, world.asha, "key-2"), "already_paid")
        assert_error(put(client, world.seats[:3], world.asha, number), "already_paid")
    assert payment.count == 1


def test_refused_payment(client, world, payment):
    number = world.ordered()
    before = everything()
    payment.works = False

    first, again = confirm(client, number, world.asha), confirm(client, number, world.asha)

    assert_error(first, "payment_refused")
    assert without_number(first) == without_number(again)
    assert payment.count == 1
    assert everything()[:-1] == before[:-1]  # only the key is new

    payment.works = True
    assert confirm(client, number, world.asha, "key-2").status_code == 201
    assert confirm(client, number, world.asha).status_code == 402  # key-1 keeps its answer
    assert (payment.count, len(rows(bookings))) == (2, 3)


def test_payment_that_breaks_leaves_nothing_behind(world, payment):
    number = world.ordered()
    before = everything()
    payment.breaks = True
    with TestClient(service, raise_server_exceptions=False) as client:
        assert confirm(client, number, world.asha).status_code == 500
        assert everything() == before

        payment.breaks = False
        assert confirm(client, number, world.asha).status_code == 201


def to_pay(client, world, what, seat):
    """A hold of this seat, or an order of it and the next one. Gives back how it is confirmed."""
    if what == "a hold":
        hold_id = world.held(seat, world.asha)
        return lambda: one_seat.confirm(client, hold_id, world.asha)
    number = world.ordered([seat, seat + 1])
    return lambda: confirm(client, number, world.asha)


@pytest.mark.parametrize(
    ("first", "second"), [("an order", "an order"), ("an order", "a hold"), ("a hold", "an order")]
)
@pytest.mark.parametrize("when", ["later", "at the same moment"])
def test_one_key_pays_for_one_thing(client, world, payment, first, second, when):
    one = to_pay(client, world, first, world.seats[0])
    other = to_pay(client, world, second, world.seats[2])

    if when == "later":
        assert one().status_code == 201
        assert_error(other(), "key_used")
        assert one().status_code == 201  # the first one keeps its answer
    else:
        payment.seconds = 0.3
        assert codes(together(one, other)) == [201, 422]
    assert payment.count == 1


@pytest.mark.parametrize("key", [None, "   ", "k" * 101])
def test_bad_key(client, world, payment, key):
    headers = as_buyer(world.asha) | ({} if key is None else {"Idempotency-Key": key})

    answer = client.post(f"/orders/{world.ordered()}/confirm", headers=headers)

    assert_error(answer, "wrong_key")
    assert payment.count == 0


def test_the_order_of_somebody_else_looks_like_no_order(client, world, payment):
    number = world.ordered()
    before = everything()

    for ask in (confirm, let_go):
        other, nothing = ask(client, number, world.ravi), ask(client, uuid4(), world.ravi)
        assert_error(other, "no_such_order")
        assert without_number(other) == without_number(nothing)
    assert everything() == before
    assert payment.count == 0


@pytest.mark.parametrize("by_now", ["free", "one held", "all held", "one booked", "all booked"])
def test_an_order_whose_two_minutes_are_over(client, world, payment, by_now):
    """Also if somebody else has one or all of its seats by now. Those are not touched."""
    number = world.ordered(starts="-3 minutes", ends="-1 minute")
    theirs = {"free": 0, "one": 1, "all": 3}[by_now.split()[0]]
    for seat in world.seats[:theirs]:
        world.held(seat, world.ravi, booked="booked" in by_now)
    before = everything()

    assert_error(confirm(client, number, world.asha), "order_ended")
    assert_error(put(client, world.seats[:3], world.asha, number), "order_ended")
    assert let_go(client, number, world.asha).status_code == 204
    assert everything() == before
    assert payment.count == 0


def test_an_order_ends_while_confirm_waits_for_a_lock(client, world, payment):
    number = world.ordered(ends="0.5 seconds")

    with ThreadPoolExecutor(1) as thread:
        with engine.begin() as somebody:
            somebody.execute(select(seats).where(seats.c.id == world.seats[2]).with_for_update())
            asked = thread.submit(confirm, client, number, world.asha)
            wait_for_a_lock()
            assert seat_row(world.seats[0]).held_until > now()  # it began to wait in time
            sleep(0.6)
        assert_error(asked.result(), "order_ended")

    assert payment.count == 0


@pytest.mark.parametrize("works", [True, False])
@pytest.mark.parametrize("next_one", ["one seat", "an order"])
def test_an_order_ends_while_its_payment_runs(client, world, payment, works, next_one):
    """Another buyer asks for one of its seats meanwhile, and has to wait for the payment."""
    number = world.ordered(ends="0.3 seconds")
    payment.seconds, payment.works = 1.2, works
    seat = world.seats[1]
    ask = {
        "one seat": lambda: one_seat.hold(client, seat, world.ravi),
        "an order": lambda: put(client, [seat, world.seats[5]], world.ravi),
    }[next_one]

    with ThreadPoolExecutor(2) as threads:
        first = threads.submit(confirm, client, number, world.asha)
        assert payment.started.wait(5)
        sleep(0.4)  # now the order has ended, and its payment still runs
        second = threads.submit(ask)
        wait_for_a_lock()

    assert first.result().status_code == (201 if works else 402)
    assert second.result().status_code == (409 if works else 201)
    if not works:
        # The two minutes begin after the waiting, not before it.
        ends_at = datetime.fromisoformat(second.result().json()["ends_at"])
        assert (ends_at - now()).total_seconds() > 119.5


def test_the_evening_begins_after_the_order(client):
    world = World(starts="0.4 seconds")
    number = uuid4()
    first = put(client, world.seats[:3], world.asha, number)
    sleep(0.5)

    assert first.status_code == 201
    assert put(client, world.seats[:3], world.asha, number).status_code == 200
    assert_error(put(client, world.seats[3:5], world.ravi), "show_has_begun")
    assert confirm(client, number, world.asha).status_code == 201


# --- Letting go -----------------------------------------------------------------------------------


def test_letting_go_makes_all_seats_free(client, world):
    number, three = uuid4(), world.seats[:3]
    put(client, three, world.asha, number)

    answer = let_go(client, number, world.asha)

    assert (answer.status_code, answer.content) == (204, b"")
    [end] = {one.ends_at for one in rows(holds)}
    assert end < now()
    assert {seat_row(seat).held_until for seat in three} == {end}
    assert_error(confirm(client, number, world.asha), "order_ended")
    assert_error(put(client, three, world.asha, number), "order_ended")
    assert put(client, three, world.ravi).status_code == 201


def test_letting_go_twice(client, world):
    number = world.ordered()
    let_go(client, number, world.asha)
    before = everything()

    assert let_go(client, number, world.asha).status_code == 204
    put(client, world.seats[1:2], world.ravi)  # the next buyer has one of the seats
    after = everything()
    assert let_go(client, number, world.asha).status_code == 204
    assert everything() == after != before


def test_a_booked_order_is_final(client, world):
    number = world.ordered()
    confirm(client, number, world.asha)
    before = everything()

    assert_error(let_go(client, number, world.asha), "booking_is_final")
    assert everything() == before


@pytest.mark.parametrize(("works", "expected"), [(True, 409), (False, 204)])
def test_let_go_while_the_payment_runs(client, world, payment, works, expected):
    """It waits for the locks. If the payment works, it wins. If not, the seats are free then."""
    payment.seconds, payment.works = 0.5, works
    number = world.ordered()
    with ThreadPoolExecutor(1) as thread:
        confirming = thread.submit(confirm, client, number, world.asha)
        assert payment.started.wait(5)
        assert let_go(client, number, world.asha).status_code == expected
        assert confirming.result().status_code == (201 if works else 402)

    assert [seat_row(seat).booked for seat in world.seats[:3]] == [works] * 3


def test_let_go_and_confirm_at_the_same_moment(client):
    """Many times: exactly one of the two works, and always for all seats."""
    won = set()
    for n in range(20):
        with engine.begin() as connection:
            _, three = add_show(connection, starts=f"{n + 3} days", seat_count=3)
            buyer = add_buyer(connection, f"buyer-{n}")
            number = add_order(connection, three, buyer)
        calls = [lambda ask=ask, n=number, b=buyer: ask(client, n, b) for ask in (let_go, confirm)]
        answers = tuple(answer.status_code for answer in together(*calls))
        assert answers in [(204, 410), (409, 201)]
        assert [seat_row(seat).booked for seat in three] == [answers == (409, 201)] * 3
        won.add(answers)
    assert len(won) == 2  # both came first at some time, so the test has tried both


# --- One seat of an order -------------------------------------------------------------------------


def test_the_addresses_for_one_seat_do_not_see_an_order(client, world, payment):
    """Otherwise a buyer could confirm one seat alone, and the order would be booked in part."""
    seat = world.seats[0]
    number = world.ordered()
    hold_id = seat_row(seat).hold_id
    before = everything()

    assert_error(one_seat.hold(client, seat, world.asha), "seat_taken")
    assert_error(one_seat.confirm(client, hold_id, world.asha), "no_such_hold")
    assert_error(one_seat.let_go(client, hold_id, world.asha), "no_such_hold")

    assert everything() == before
    assert payment.count == 0
    assert confirm(client, number, world.asha).status_code == 201
