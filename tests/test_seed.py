"""The seed: the right evenings with the right seats, and nothing twice."""

from concurrent.futures import ThreadPoolExecutor
from datetime import time, timedelta
from time import sleep
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, delete, func, select, text, update

from app.db import engine
from app.seed import SMALL_HALL, seed_big_hall, seed_small_hall
from app.tables import seats, shows

INDIA = ZoneInfo("Asia/Kolkata")
SEATS_OF_AN_EVENING = [(row, number) for row in "ABCDEFGHIJ" for number in range(1, 21)]


def everything(connection):
    """All rows of both tables, to compare them before and after."""
    return [connection.execute(select(t).order_by(t.c.id)).all() for t in (shows, seats)]


def test_every_evening_begins_at_1930_in_india_and_has_200_seats():
    # In one transaction, so that now() is the same moment for the seed and for the test.
    with engine.begin() as connection:
        connection.execute(SMALL_HALL)
        evenings, all_seats = everything(connection)
        now = connection.scalar(select(func.now()))
        last_day = connection.scalar(
            text("SELECT (now() AT TIME ZONE 'Asia/Kolkata' + interval '6 months')::date")
        )
    starts = [evening.starts_at.astimezone(INDIA) for evening in evenings]
    days = [start.date() for start in starts]
    seats_of = {evening.id: [] for evening in evenings}
    for seat in all_seats:
        seats_of[seat.show_id].append((seat.row_name, seat.number))

    assert {start.time() for start in starts} == {time(19, 30)}
    assert now < starts[0] <= now + timedelta(days=1)  # the first one is the next one to begin
    assert days == [days[0] + timedelta(days=n) for n in range(len(days))]  # no day is missing
    assert days[-1] == last_day
    assert all(names == SEATS_OF_AN_EVENING for names in seats_of.values())
    assert {evening.title for evening in evenings} == {"The Evening Show"}


def test_second_time_nothing_changes():
    seed_small_hall(engine)
    with engine.connect() as connection:
        before = everything(connection)

    assert seed_small_hall(engine) == 0

    with engine.connect() as connection:
        assert everything(connection) == before


def test_only_the_missing_evening_is_added():
    seed_small_hall(engine)
    with engine.begin() as connection:
        missing = connection.execute(select(shows).where(shows.c.id == 3)).one()
        connection.execute(delete(seats).where(seats.c.show_id == missing.id))
        connection.execute(delete(shows).where(shows.c.id == missing.id))
        connection.execute(update(seats).where(seats.c.id == 1).values(booked=True))
        shows_before, seats_before = everything(connection)

    assert seed_small_hall(engine) == 200

    with engine.connect() as connection:
        shows_after, seats_after = everything(connection)
    assert shows_after[:-1] == shows_before
    assert shows_after[-1].starts_at == missing.starts_at
    assert shows_after[-1].id == shows_before[-1].id + 1  # the others used up no ids
    assert seats_after[:-200] == seats_before  # also the booked one


def test_two_services_that_start_at_the_same_moment():
    with ThreadPoolExecutor() as threads, engine.connect() as first:
        new_seats = first.execute(SMALL_HALL).rowcount
        second = threads.submit(seed_small_hall, engine)
        sleep(0.5)  # the second one is now waiting for the first one
        first.commit()

        assert second.result() == 0

    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(seats)) == new_seats


def test_big_hall_has_50_rows_with_100_seats():
    assert seed_big_hall(engine) == 5000
    assert seed_big_hall(engine) == 0  # started again, it adds nothing

    with engine.connect() as connection:
        rows = connection.execute(
            select(seats.c.row_name, func.count()).group_by(seats.c.row_name).order_by("row_name")
        ).all()
        assert connection.scalar(select(func.count()).select_from(shows)) == 1
    assert rows == [(f"R{n:02}", 100) for n in range(1, 51)]


@pytest.mark.parametrize(
    "address",
    [
        "postgresql://owner:secret@cloud.invalid/neondb?sslmode=require",
        "postgresql://seatrush@cloud.invalid:5432/seatrush",
        "postgresql://seatrush@postgres:5432/seatrush?host=cloud.invalid",  # this host would win
        "postgresql://seatrush@postgres:5432/postgres",
    ],
)
def test_big_hall_refuses_every_other_database(address):
    with pytest.raises(SystemExit, match="only for the database in Docker"):
        seed_big_hall(create_engine(address))
