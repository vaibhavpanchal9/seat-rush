"""The two fixes: whatever happens, one seat has one winner."""

from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest
from sqlalchemy import func, select

from app.booking import hold_seat
from app.check import count_cases, one_moment
from app.db import engine
from app.tables import holds, seats
from race.buyers import BUYERS, Race, run_races
from race.compare import winner
from race.fixes import hold_with_lock
from tests.database import add_booking, add_buyer, add_hold, add_show, wait_for_a_lock

FIXES = [hold_with_lock, hold_seat]


@pytest.fixture(autouse=True)
def nothing_is_broken():
    """After every test here the checking script has to be green."""
    yield
    with one_moment(engine) as connection:
        assert not any(count_cases(connection).values())


def seat_and_buyers(starts="1 day"):
    with engine.begin() as connection:
        _, [seat] = add_show(connection, starts=starts)
        add_show(connection, starts="2 days")  # a later evening must not make this one free
        return seat, add_buyer(connection, "asha"), add_buyer(connection, "ravi")


@pytest.mark.parametrize("fix", FIXES)
def test_free_seat_is_held_for_two_minutes(fix):
    seat, asha, _ = seat_and_buyers()
    with engine.begin() as connection:
        hold = fix(connection, seat, asha)

    with engine.connect() as connection:
        row = connection.execute(select(seats).where(seats.c.id == seat)).one()
        stored = connection.execute(select(holds)).one()
        left = hold.ends_at - connection.scalar(select(func.clock_timestamp()))
    assert (row.hold_id, row.held_until) == (stored.id, stored.ends_at) == hold
    assert (stored.seat_id, stored.buyer_id) == (seat, asha)
    assert (stored.ends_at - stored.started_at).total_seconds() == 120
    assert 115 < left.total_seconds() <= 120


@pytest.mark.parametrize("fix", FIXES)
@pytest.mark.parametrize(
    ("before", "free"),
    [("held", False), ("ended", True), ("booked", False), ("begun", False), ("no seat", False)],
)
def test_only_a_free_seat_of_a_coming_evening_can_be_held(fix, before, free):
    seat, asha, ravi = seat_and_buyers(starts="-1 second" if before == "begun" else "1 day")
    with engine.begin() as connection:
        if before == "held":
            add_hold(connection, seat, asha)
        elif before == "ended":
            add_hold(connection, seat, asha, "-3 minutes", "-1 second")
        elif before == "booked":
            hold = add_hold(connection, seat, asha, "-3 minutes", "-1 minute")
            add_booking(connection, seat, hold, asha)

    with engine.begin() as connection:
        hold = fix(connection, 999 if before == "no seat" else seat, ravi)

    assert (hold is not None) == free


@pytest.mark.parametrize("fix", FIXES)
def test_second_buyer_waits_and_then_finds_the_seat_held(fix):
    """The same order as in the test that shows the mistake of the simple hold."""
    seat, asha, ravi = seat_and_buyers()

    def ravi_tries():
        with engine.begin() as connection:
            return fix(connection, seat, ravi)

    with ThreadPoolExecutor(1) as thread:
        with engine.begin() as connection:
            assert fix(connection, seat, asha) is not None
            second = thread.submit(ravi_tries)
            wait_for_a_lock()
        assert second.result() is None


@pytest.mark.parametrize("fix", FIXES)
def test_fix_uses_the_real_time(fix):
    """now() stands still in a transaction. The evening that has begun meanwhile would be open."""
    seat, asha, _ = seat_and_buyers(starts="0.2 seconds")
    with engine.begin() as connection:
        connection.execute(select(seats))  # the transaction begins before the evening
        sleep(0.3)
        assert fix(connection, seat, asha) is None


def test_lock_reads_the_clock_after_waiting():
    """The evening begins while fix A waits for the lock. A time from before would be too old."""
    seat, asha, _ = seat_and_buyers(starts="0.5 seconds")

    def asha_tries():
        with engine.begin() as connection:
            return hold_with_lock(connection, seat, asha)

    with ThreadPoolExecutor(1) as thread:
        with engine.begin() as connection:
            connection.execute(select(seats).with_for_update())
            answer = thread.submit(asha_tries)
            wait_for_a_lock()
            sleep(0.6)
        assert answer.result() is None


@pytest.mark.parametrize("fix", FIXES)
def test_small_race_for_a_free_seat(fix):
    for race in run_races(engine, [fix], rounds=3):
        assert race == Race(inside=BUYERS, held=1, taken=BUYERS - 1, errors=[], holds_in_table=1)


@pytest.mark.parametrize("fix", FIXES)
def test_race_for_a_seat_whose_hold_has_just_ended(fix):
    seat, asha, _ = seat_and_buyers()
    with engine.begin() as connection:
        buyers = [add_buyer(connection, f"buyer-{n}") for n in range(12)]
        add_hold(connection, seat, asha, "-1 minute", "0.3 seconds")

    def tries_until_the_end(buyer_id):
        end = monotonic() + 0.8
        while monotonic() < end:
            with engine.begin() as connection:
                if fix(connection, seat, buyer_id):
                    return 1
        return 0

    with ThreadPoolExecutor(12) as threads:
        assert sum(threads.map(tries_until_the_end, buyers)) == 1


def races(milliseconds, held=1):
    return [Race(BUYERS, held, BUYERS - held, [], held, milliseconds / 1000)] * 3


@pytest.mark.parametrize(
    ("a", "b", "green", "wins"),
    [
        (races(100), races(80), True, "B, the faster one"),
        (races(80), races(100), True, "A, the faster one"),
        (races(100), races(109), True, "B, because they are less than 10 percent apart"),
        (races(100), races(111), True, "A, the faster one"),
        (races(100), races(50, held=2), True, "A, the only correct one"),
        (races(50, held=2), races(100), True, "B, the only correct one"),
        (races(100), races(80), False, "none"),
    ],
)
def test_winner_follows_the_rule(a, b, green, wins):
    assert winner(a, b, green).startswith(wins)
