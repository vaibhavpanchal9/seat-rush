"""The checking script: every rule finds its own case, and only that one."""

from time import monotonic
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, text, update
from sqlalchemy.exc import DBAPIError

from app import check
from app.check import RULES, count_cases, one_moment
from app.db import engine
from app.orders import MOST_SEATS
from app.seed import SMALL_HALL
from app.tables import bookings, holds, idempotency_keys, seats
from tests.database import add_booking, add_buyer, add_hold, add_order, add_show, from_now


@pytest.fixture
def connection():
    """Everything in one transaction that is rolled back, also a rule that was taken away."""
    with engine.connect() as connection:
        yield connection
        connection.rollback()


def take_away(connection, table, *rules):
    """Without these rules of the database, rows can be stored that it would refuse."""
    for rule in rules:
        connection.execute(text(f"ALTER TABLE {table} DROP CONSTRAINT {rule}"))


def broken(connection):
    """The rules that found something, with their number of cases."""
    return {rule: count for rule, count in count_cases(connection).items() if count}


def change(connection, seat, **values):
    connection.execute(update(seats).where(seats.c.id == seat).values(**values))


def test_good_tables_are_green(connection):
    _, [free, held, ended, booked, _] = add_show(connection, seat_count=5)
    asha, ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")
    add_hold(connection, held, asha)
    add_hold(connection, ended, asha, "-5 minutes", "-3 minutes")
    add_hold(connection, booked, asha, "-5 minutes", "-3 minutes")
    # The next hold may begin at the very moment when the last one ends.
    hold = add_hold(connection, booked, ravi, "-3 minutes", "-1 minute")
    add_booking(connection, booked, hold, ravi)

    assert broken(connection) == {}


def test_seat_sold_twice(connection):
    take_away(connection, "bookings", "bookings_seat_id_key", "bookings_hold_id_key")
    _, [seat, _] = add_show(connection, seat_count=2)
    buyer = add_buyer(connection, "asha")
    hold = add_hold(connection, seat, buyer)
    add_booking(connection, seat, hold, buyer)
    add_booking(connection, seat, hold, buyer)

    assert broken(connection) == {"a seat sold twice": 1}


def test_booking_without_a_hold(connection):
    take_away(connection, "bookings", "bookings_hold_id_fkey")
    _, [seat] = add_show(connection)
    nothing = uuid4()
    add_booking(connection, seat, nothing, add_buyer(connection, "asha"))
    change(connection, seat, hold_id=nothing, held_until=from_now("1 minute"))

    assert broken(connection) == {"a booking without a hold": 1}


def test_more_seats_sold_than_exist(connection):
    take_away(connection, "bookings", "bookings_seat_id_fkey")
    take_away(connection, "holds", "holds_seat_id_fkey")
    buyer = add_buyer(connection, "asha")
    not_there = 999
    add_booking(connection, not_there, add_hold(connection, not_there, buyer), buyer)

    assert broken(connection) == {"an evening with more seats sold than exist": 1}


def test_more_seats_sold_than_exist_in_one_evening(connection):
    take_away(connection, "bookings", "bookings_seat_id_key", "bookings_hold_id_key")
    _, [seat] = add_show(connection)
    add_show(connection, starts="2 days", seat_count=5)  # its free seats must not hide the case
    buyer = add_buyer(connection, "asha")
    hold = add_hold(connection, seat, buyer)
    add_booking(connection, seat, hold, buyer)
    add_booking(connection, seat, hold, buyer)

    # With real seats, more sold than exist always means that one is sold twice.
    assert broken(connection) == {
        "a seat sold twice": 1,
        "an evening with more seats sold than exist": 1,
    }


def test_two_holds_at_the_same_moment(connection):
    _, [seat] = add_show(connection)
    buyer = add_buyer(connection, "asha")
    add_hold(connection, seat, buyer, "-5 minutes", "-3 minutes")
    add_hold(connection, seat, buyer, "-4 minutes", "-2 minutes")

    assert broken(connection) == {"two holds of one seat at the same moment": 1}


def test_a_long_hold_with_others_inside(connection):
    _, [seat] = add_show(connection)
    buyer = add_buyer(connection, "asha")
    add_hold(connection, seat, buyer, "-9 minutes", "-7 minutes")
    add_hold(connection, seat, buyer, "-8 minutes", "-7.9 minutes")
    add_hold(connection, seat, buyer, "-7.5 minutes", "-6 minutes")  # only the first one is alive

    assert broken(connection) == {"two holds of one seat at the same moment": 1}


def many_old_holds(connection, seat, buyer, count):
    """Holds of one second, one after the other, as the rush leaves them."""
    connection.execute(
        text("""
            INSERT INTO holds (id, seat_id, buyer_id, started_at, ends_at)
            SELECT gen_random_uuid(), :seat, :buyer, begin, begin + interval '1 second'
            FROM generate_series(1, :count) AS n,
                 LATERAL (SELECT now() - n * interval '20 seconds' AS begin) AS times
        """),
        {"seat": seat, "buyer": buyer, "count": count},
    )
    connection.execute(
        text("""
            UPDATE seats SET hold_id = last.id, held_until = last.ends_at
            FROM (SELECT * FROM holds WHERE seat_id = :seat ORDER BY ends_at DESC LIMIT 1) AS last
            WHERE seats.id = :seat
        """),
        {"seat": seat},
    )


def test_twenty_thousand_old_holds_of_one_seat(connection):
    """The rule for the time is in entry 60 of the log. Before, two of the rules took a minute."""
    connection.execute(SMALL_HALL)
    _, [seat, other_seat] = add_show(connection, seat_count=2)
    buyer = add_buyer(connection, "asha")
    many_old_holds(connection, seat, buyer, 20_000)

    begin = monotonic()
    assert broken(connection) == {}
    assert monotonic() - begin < 5

    # And in this crowd it still finds one case of each of the two rules that were made faster.
    add_hold(connection, other_seat, buyer)
    change(connection, other_seat, hold_id=None, held_until=None)
    middle = text("""
        INSERT INTO holds SELECT gen_random_uuid(), seat_id, buyer_id,
            started_at + interval '0.5 seconds', ends_at + interval '2 seconds'
        FROM holds WHERE seat_id = :seat ORDER BY started_at OFFSET 10000 LIMIT 1
    """)
    connection.execute(middle, {"seat": seat})
    begin = monotonic()
    assert broken(connection) == {
        "two holds of one seat at the same moment": 1,
        "a seat whose row does not agree with holds and bookings": 1,
    }
    assert monotonic() - begin < 5


def test_hold_that_began_after_the_booked_one(connection):
    _, [seat] = add_show(connection)
    buyer = add_buyer(connection, "asha")
    add_hold(connection, seat, buyer, "-2 minutes", "-1 minute")
    first = add_hold(connection, seat, buyer, "-5 minutes", "-3 minutes")
    add_booking(connection, seat, first, buyer)

    assert broken(connection) == {"a hold that began after the hold that was booked": 1}


@pytest.mark.parametrize("wrong", ["seat", "buyer"])
def test_booking_that_does_not_fit_its_hold(connection, wrong):
    _, [seat, other_seat] = add_show(connection, seat_count=2)
    asha, ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")
    hold = add_hold(connection, seat, asha)
    if wrong == "buyer":
        add_booking(connection, seat, hold, ravi)
    else:
        add_booking(connection, other_seat, hold, asha)
        change(connection, other_seat, hold_id=hold, held_until=from_now("2 minutes"))

    assert broken(connection) == {"a booking whose seat or buyer is not the one of its hold": 1}


ROWS_THAT_DO_NOT_AGREE = {
    "booked, but there is no booking": {"booked": True},
    "another end": {"held_until": from_now("9 minutes")},
    "a hold that is not there": {"hold_id": uuid4()},
    "no hold, but one is alive": {"hold_id": None, "held_until": None},
    "an end without a hold": {"hold_id": None},
    "a hold without an end": {"held_until": None},
}


@pytest.mark.parametrize("why", ROWS_THAT_DO_NOT_AGREE)
def test_row_that_does_not_agree(connection, why):
    _, [seat] = add_show(connection)
    add_hold(connection, seat, add_buyer(connection, "asha"))
    change(connection, seat, **ROWS_THAT_DO_NOT_AGREE[why])

    assert broken(connection) == {"a seat whose row does not agree with holds and bookings": 1}


@pytest.mark.parametrize("why", ["free, but there is a booking", "not the hold of the booking"])
def test_row_that_does_not_agree_with_its_booking(connection, why):
    _, [seat] = add_show(connection)
    buyer = add_buyer(connection, "asha")
    first = add_hold(connection, seat, buyer, "-5 minutes", "-3 minutes")
    second = add_hold(connection, seat, buyer, "-3 minutes", "-1 minute")
    add_booking(connection, seat, second, buyer)
    if why == "free, but there is a booking":
        change(connection, seat, booked=False)
    else:
        change(connection, seat, hold_id=first, held_until=from_now("-3 minutes"))

    assert broken(connection) == {"a seat whose row does not agree with holds and bookings": 1}


def test_row_that_names_the_hold_of_another_seat(connection):
    _, [seat, other_seat] = add_show(connection, seat_count=2)
    hold = add_hold(connection, seat, add_buyer(connection, "asha"))
    change(connection, other_seat, hold_id=hold, held_until=from_now("2 minutes"))

    assert broken(connection) == {"a seat whose row does not agree with holds and bookings": 1}


def test_row_that_names_an_older_hold(connection):
    _, [seat] = add_show(connection)
    buyer = add_buyer(connection, "asha")
    old = add_hold(connection, seat, buyer, "-5 minutes", "-3 minutes")
    add_hold(connection, seat, buyer, "-1 minute", "1 minute")
    change(connection, seat, hold_id=old, held_until=from_now("-3 minutes"))

    assert broken(connection) == {"a seat whose row does not agree with holds and bookings": 1}


@pytest.mark.parametrize("at", ["-6 minutes", "-3 minutes", "0 minutes"])
def test_booking_outside_the_time_of_its_hold(connection, at):
    _, [seat] = add_show(connection)
    buyer = add_buyer(connection, "asha")
    hold = add_hold(connection, seat, buyer, "-5 minutes", "-3 minutes")
    add_booking(connection, seat, hold, buyer, at=at)

    assert broken(connection) == {"a booking made before or after the time of its hold": 1}


@pytest.mark.parametrize(
    ("starts", "ends", "cases"),
    [
        ("0 minutes", "2 minutes", 0),
        ("0 minutes", "121 seconds", 1),
        ("-3 minutes", "-59 seconds", 1),  # it has ended, and was let go by mistake
        ("-1 minute", "-61 seconds", 1),  # it ends before it begins
    ],
)
def test_hold_with_a_wrong_length(connection, starts, ends, cases):
    _, [seat] = add_show(connection)
    add_hold(connection, seat, add_buyer(connection, "asha"), starts, ends)

    rule = "a hold that is longer than two minutes, or ends before it begins"
    assert broken(connection).get(rule, 0) == cases


def test_hold_that_began_after_its_evening(connection):
    _, [seat] = add_show(connection, starts="-1 minute")
    add_hold(connection, seat, add_buyer(connection, "asha"))

    assert broken(connection) == {"a hold that began after its evening had begun": 1}


@pytest.mark.parametrize("why", ["booked without a booking", "refused with a booking", "another"])
def test_stored_answer_that_does_not_fit(connection, why):
    _, [seat, other_seat] = add_show(connection, seat_count=2)
    buyer = add_buyer(connection, "asha")
    hold, other_hold = add_hold(connection, seat, buyer), add_hold(connection, other_seat, buyer)
    add_booking(connection, seat, hold, buyer)
    booking = connection.scalar(select(bookings.c.id))
    row = {"buyer_id": buyer, "hold_id": hold, "booking_id": booking, "status": 201}
    connection.execute(insert(idempotency_keys).values(row | {"key": "good"}))
    connection.execute(
        insert(idempotency_keys).values(
            row | {"key": "good too", "status": 402, "booking_id": None}
        )
    )
    assert broken(connection) == {}

    wrong = {
        "booked without a booking": {"booking_id": None},
        "refused with a booking": {"status": 402},
        "another": {"hold_id": other_hold},
    }[why]
    connection.execute(insert(idempotency_keys).values(row | {"key": "bad"} | wrong))

    assert broken(connection) == {"a stored answer that does not fit its booking": 1}


# --- Orders ---------------------------------------------------------------------------------------


def book(connection, order_id, most=MOST_SEATS):
    """Book the seats of an order, or only so many of them."""
    its_holds = connection.execute(select(holds).where(holds.c.order_id == order_id)).all()
    for hold in its_holds[:most]:
        add_booking(connection, hold.seat_id, hold.id, hold.buyer_id)


def add_key(connection, order_id, buyer_id, status=201, booking_id=None):
    row = {"buyer_id": buyer_id, "key": str(uuid4()), "status": status, "booking_id": booking_id}
    connection.execute(insert(idempotency_keys).values(order_id=order_id, **row))


def test_good_orders_are_green(connection):
    buyer = add_buyer(connection, "asha")
    held, ended, booked = (
        add_order(connection, add_show(connection, f"{day} days", seat_count=seats)[1], buyer, *at)
        for day, seats, at in [
            (1, MOST_SEATS, []),
            (2, 1, ["-9 minutes", "-7 minutes"]),
            (3, 2, ["-9 minutes", "-7 minutes"]),
        ]
    )
    add_key(connection, held, buyer, status=402)
    add_key(connection, booked, buyer, status=402)
    add_key(connection, booked, buyer)
    book(connection, booked)

    assert broken(connection) == {}


def test_order_that_is_booked_only_in_part(connection):
    _, seat_ids = add_show(connection, seat_count=3)
    buyer = add_buyer(connection, "asha")
    order = add_order(connection, seat_ids, buyer)
    add_key(connection, order, buyer)
    book(connection, order, most=2)

    assert broken(connection) == {"an order that is booked only in part": 1}


@pytest.mark.parametrize(
    "why", ["no seat", "too many seats", "two evenings", "two times", "two buyers"]
)
def test_order_whose_holds_do_not_belong_together(connection, why):
    _, seat_ids = add_show(connection, seat_count=MOST_SEATS + 1)
    _, [later_seat] = add_show(connection, starts="2 days")
    asha, ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")
    first, second, *_ = seat_ids
    wanted = {"no seat": [], "too many seats": seat_ids, "two evenings": [first, later_seat]}
    order = add_order(connection, wanted.get(why, [first]), asha)
    if why == "two times":
        add_hold(connection, second, asha, ends="1 minute", order_id=order)
    if why == "two buyers":
        add_hold(connection, second, ravi, order_id=order)

    assert broken(connection) == {"an order whose holds do not belong together": 1}


@pytest.mark.parametrize("why", ["paid, but not booked", "of another buyer", "with one booking"])
def test_stored_answer_that_does_not_fit_its_order(connection, why):
    _, seat_ids = add_show(connection, seat_count=2)
    asha, ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")
    order = add_order(connection, seat_ids, asha)
    add_key(connection, order, asha)
    if why != "paid, but not booked":
        book(connection, order)
        assert broken(connection) == {}
    if why == "of another buyer":
        add_key(connection, order, ravi, status=402)
    if why == "with one booking":
        booking = connection.scalar(select(bookings.c.id))
        add_key(connection, order, asha, status=402, booking_id=booking)

    assert broken(connection) == {"a stored answer that does not fit its order": 1}


@pytest.mark.parametrize("times", [0, 2])
def test_booked_order_that_was_not_paid_exactly_once(connection, times):
    _, seat_ids = add_show(connection, seat_count=2)
    buyer = add_buyer(connection, "asha")
    order = add_order(connection, seat_ids, buyer)
    book(connection, order)
    add_key(connection, order, buyer, status=402)
    for _ in range(times):
        add_key(connection, order, buyer)

    assert broken(connection) == {"a booked order that was not paid exactly once": 1}


# --- The script itself ----------------------------------------------------------------------------


def test_script_cannot_write():
    with one_moment(engine) as connection, pytest.raises(DBAPIError, match="read-only"):
        connection.execute(insert(holds).values(id=uuid4()))


def test_script_sees_one_moment():
    with one_moment(engine) as reader:
        before = count_cases(reader)
        with engine.begin() as writer:
            _, [seat] = add_show(writer)
            change(writer, seat, booked=True)

        assert count_cases(reader) == before  # the new row is stored, but not seen here
    with one_moment(engine) as reader:
        assert broken(reader) == {"a seat whose row does not agree with holds and bookings": 1}


def test_script_names_every_rule_and_ends_with_0_or_1(capsys):
    with pytest.raises(SystemExit) as green:
        check.main()
    printed = capsys.readouterr().out
    assert green.value.code == 0
    assert [line.strip() for line in printed.splitlines()[:-1]] == [f"0  {rule}" for rule in RULES]

    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        change(connection, seat, booked=True)
    with pytest.raises(SystemExit) as red:
        check.main()
    assert red.value.code == 1
    assert "1  a seat whose row does not agree" in capsys.readouterr().out
