"""The simple hold and its mistake, and a small race. The full one is ./race/run.sh simple."""

import threading
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest
from sqlalchemy import create_engine, func, select, text

from app.check import count_cases, one_moment
from app.db import engine
from app.tables import holds, seats
from race.buyers import BUYERS, Race, run_races
from race.simple_hold import simple_hold
from tests.database import add_booking, add_buyer, add_hold, add_show

TWO_HOLDS = "two holds of one seat at the same moment"


def test_simple_hold_takes_a_free_seat():
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        hold = simple_hold(connection, seat, add_buyer(connection, "asha"))

    with engine.connect() as connection:
        row = connection.execute(select(seats)).one()
        stored = connection.execute(select(holds)).one()
        age = connection.scalar(select(func.clock_timestamp() - holds.c.started_at))
        assert not any(count_cases(connection).values())
    assert row.hold_id == stored.id == hold
    assert (stored.ends_at - stored.started_at).total_seconds() == 120
    assert 0 <= age.total_seconds() < 5


def test_ended_hold_counts_as_free():
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        add_hold(connection, seat, add_buyer(connection, "asha"), "-3 minutes", "-1 second")

        assert simple_hold(connection, seat, add_buyer(connection, "ravi")) is not None


def test_simple_hold_uses_the_real_time():
    """now() stands still in a transaction. A hold that ends meanwhile would count as alive."""
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        asha = add_buyer(connection, "asha")
        add_hold(connection, seat, asha, "-1 minute", "0.2 seconds")
        sleep(0.3)

        assert simple_hold(connection, seat, asha) is not None


@pytest.mark.parametrize("state", ["held", "booked"])
def test_held_or_booked_seat_is_taken(state):
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        asha = add_buyer(connection, "asha")
        if state == "held":
            add_hold(connection, seat, asha)
        else:
            hold = add_hold(connection, seat, asha, "-3 minutes", "-1 minute")
            add_booking(connection, seat, hold, asha)

        assert simple_hold(connection, seat, add_buyer(connection, "ravi")) is None


def test_the_mistake_without_any_luck():
    """Ravi reads the seat before Asha's transaction ends. Both are told that they have it."""
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        asha, ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")

    def ravi_tries():
        with engine.begin() as connection:
            return simple_hold(connection, seat, ravi)

    waiting = text("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'")
    with ThreadPoolExecutor(1) as thread:
        with engine.begin() as connection:
            first = simple_hold(connection, seat, asha)
            second = thread.submit(ravi_tries)
            end = monotonic() + 5
            with engine.connect() as watcher:
                while not watcher.scalar(waiting) and monotonic() < end:
                    watcher.rollback()  # the next question shall see new numbers
                    sleep(0.01)
        assert first is not None
        assert second.result() is not None

    with one_moment(engine) as connection:
        assert count_cases(connection)[TWO_HOLDS] == 1


def test_small_race():
    races = run_races(engine, [simple_hold], rounds=3)

    for race in races:
        assert race.errors == []
        assert race.inside == BUYERS
        assert race.held + race.taken == BUYERS
        assert race.held == race.holds_in_table >= 1
    # The script is red exactly if a seat had more than one winner.
    with one_moment(engine) as connection:
        cases = count_cases(connection)
    assert (cases[TWO_HOLDS] > 0) == any(race.held > 1 for race in races)
    assert sum(cases.values()) == cases[TWO_HOLDS]


def test_race_counts_errors_and_a_queue_is_correct():
    """With a lock around everything, one wins. A buyer with an error makes the race not correct."""
    one_at_a_time, calls = threading.Lock(), []

    def in_a_queue(connection, seat_id, buyer_id):
        with one_at_a_time:
            hold = simple_hold(connection, seat_id, buyer_id)
            connection.commit()
            calls.append(buyer_id)
            if len(calls) == 2 * BUYERS:
                raise RuntimeError("the last one of the second race")
            return hold

    good, bad = run_races(engine, [in_a_queue], rounds=2)

    assert good == Race(inside=200, held=1, taken=199, errors=[], holds_in_table=1)
    assert good.correct
    assert bad.errors == ["RuntimeError: the last one of the second race"]
    assert not bad.correct


def test_race_refuses_every_other_database():
    other = create_engine(engine.url.set(database="postgres"))

    with pytest.raises(RuntimeError, match="does not end with _test"):
        run_races(other, [simple_hold], rounds=1)
