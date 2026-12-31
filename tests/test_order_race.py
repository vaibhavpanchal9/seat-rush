"""The race for several seats: what each way does without any luck, the rules, and small races."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, select, update

from app.db import engine
from app.log import kind_of
from app.tables import holds, seats
from race.order_ways import as_asked_for, one_by_one, smallest_first
from race.orders import OrderRace, run_races, tables_agree, the_crowd, two_buyers
from tests.database import add_buyer, add_hold, add_order, add_show, from_now, wait_for_a_lock

DEADLOCK = "OperationalError (DeadlockDetected)"


@pytest.mark.parametrize(
    ("way", "expected"),
    [
        (one_by_one, [1, 2]),  # both have a part, and nobody has all three
        (as_asked_for, [3, DEADLOCK]),  # both waited for each other, and Postgres ended one
        (smallest_first, [0, 3]),
    ],
)
def test_what_each_way_does_without_any_luck(way, expected):
    """Somebody keeps the lock of the seat in the middle until both buyers wait."""
    with engine.begin() as connection:
        _, [a, b, c] = add_show(connection, seat_count=3)
        asha, ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")

    def seats_or_error(wish, buyer):
        try:
            with engine.connect() as connection:
                return len(way(connection, wish, buyer))
        except Exception as error:
            return kind_of(error)

    with ThreadPoolExecutor(2) as threads:
        with engine.begin() as somebody:
            somebody.execute(select(seats).where(seats.c.id == b).with_for_update())
            asked = [
                threads.submit(seats_or_error, [a, b, c], asha),
                threads.submit(seats_or_error, [c, b, a], ravi),
            ]
            wait_for_a_lock(count=2)
        answers = [one.result() for one in asked]

    assert sorted(answers, key=str) == expected


@pytest.mark.parametrize("way", [as_asked_for, smallest_first])
def test_a_taken_seat_is_an_answer_and_no_error(way):
    with engine.begin() as connection:
        _, seat_ids = add_show(connection, seat_count=3)
        asha, ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")
        add_hold(connection, seat_ids[1], ravi)

    with engine.connect() as connection:
        assert way(connection, seat_ids, asha) == []
    with engine.connect() as connection:
        assert len(connection.execute(select(holds)).all()) == 1  # only the one of Ravi


# --- The rules ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("other", "right"),
    [
        ({}, True),
        ({"told": [[], [3, 2, 1]]}, True),
        ({"inside": 1}, False),
        ({"told": [[], []]}, False),
        ({"told": [[1, 2], [3]]}, False),
        ({"told": [[1, 2, 3], [3]]}, False),
        ({"told": [[1, 2, 3], [3, 2, 1]]}, False),
        ({"errors": [DEADLOCK]}, False),
        ({"tables_agree": False}, False),
    ],
)
def test_when_a_race_is_right(other, right):
    race = {
        "wishes": [[1, 2, 3], [3, 2, 1]],
        "inside": 2,
        "told": [[1, 2, 3], []],
        "errors": [],
        "tables_agree": True,
        "seconds": 0.01,
    }
    assert OrderRace(**race | other).right is right


def test_the_tables_are_compared_with_what_the_buyers_were_told():
    with engine.begin() as connection:
        _, [a, b, c, ended] = add_show(connection, seat_count=4)
        asha, ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")
        add_order(connection, [a, b, c], asha)
        add_hold(connection, ended, ravi, "-5 minutes", "-3 minutes")
    told = [(c, asha), (b, asha), (a, asha)]

    assert tables_agree(engine, told)
    assert not tables_agree(engine, told[1:])  # a hold that nobody was told of
    assert not tables_agree(engine, [*told, (ended, ravi)])  # one that is not there any more
    assert not tables_agree(engine, [(c, ravi), (b, asha), (a, asha)])

    with engine.begin() as connection:  # only the row of a seat is wrong
        wrong = {"held_until": from_now("-1 minute")}
        connection.execute(update(seats).where(seats.c.id == a).values(wrong))
    assert not tables_agree(engine, told)


def test_the_start_number_gives_the_same_wishes_again():
    first, again, other = the_crowd(2, 1), the_crowd(2, 1), the_crowd(2, 2)

    assert first == again != other
    wishes = [wish for _, crowd in first for wish in crowd]
    assert len(wishes) == 2 * 50
    assert all(len(set(wish)) == 3 and set(wish) <= set(range(1, 11)) for wish in wishes)
    assert any(wish != sorted(wish) for wish in wishes)


# --- Small races. The full ones are ./race/run.sh orders ------------------------------------------


def test_small_races_for_two_buyers():
    races = run_races(engine, two_buyers(rounds=3))

    assert len(races) == 9
    assert {race.inside for race in races} == {2}
    assert all(race.right for race in races[2::3])  # way 3
    for race in races[1::3]:  # way 2: right, or the error, and never only a part
        assert race.right or race.errors == [DEADLOCK]
    assert all(race.tables_agree and not race.errors for race in races[0::3])  # way 1


def test_a_small_crowd():
    for race in run_races(engine, the_crowd(rounds=3, start_number=1), seat_count=10):
        assert race.right
        assert race.inside == 50
        assert 1 <= race.buyers_with(3) <= 3


def test_the_races_refuse_every_other_database():
    other = create_engine(engine.url.set(database="postgres"))

    with pytest.raises(RuntimeError, match="does not end with _test"):
        run_races(other, two_buyers(rounds=1))
