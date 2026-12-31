"""What the tests do with the database: empty it, and put a few rows into it."""

from time import monotonic, sleep
from uuid import uuid4

from sqlalchemy import func, insert, select, text, update

from app.db import engine
from app.tables import bookings, buyers, holds, metadata, orders, seats, shows


def refuse_other_databases(connection):
    """Whoever deletes something asks here first. The database itself says what its name is."""
    name = connection.scalar(text("SELECT current_database()"))
    if not name.endswith("_test"):
        raise RuntimeError(f"Nothing is deleted in {name}: its name does not end with _test")


def empty_tables(engine):
    """Throw all rows away. The ids begin at 1 again."""
    with engine.begin() as connection:
        refuse_other_databases(connection)
        connection.execute(text(f"TRUNCATE {', '.join(metadata.tables)} RESTART IDENTITY"))


def from_now(time):
    """A moment by the clock of Postgres, for example from_now("-1 minute")."""
    return func.now() + text(f"interval '{time}'")


def add_buyer(connection, name):
    row = insert(buyers).values(name=name, password_hash="none").returning(buyers.c.id)
    return connection.scalar(row)


def add_show(connection, starts="1 day", hall="small", seat_count=1):
    """One show with the seats A1, A2 and so on. Gives back its id and the ids of the seats."""
    show = insert(shows).values(hall=hall, title="A show", starts_at=from_now(starts))
    show_id = connection.scalar(show.returning(shows.c.id))
    rows = [{"show_id": show_id, "row_name": "A", "number": n + 1} for n in range(seat_count)]
    seat_ids = connection.scalars(insert(seats).returning(seats.c.id), rows).all()
    return show_id, sorted(seat_ids)


def add_hold(connection, seat_id, buyer_id, starts="0 minutes", ends="2 minutes", order_id=None):
    """A hold, written the way the service will do it: a row in holds, and the end at the seat."""
    hold_id = uuid4()
    row = {"id": hold_id, "seat_id": seat_id, "buyer_id": buyer_id}
    if order_id:
        row["order_id"] = order_id
    connection.execute(
        insert(holds).values(**row, started_at=from_now(starts), ends_at=from_now(ends))
    )
    seat = update(seats).where(seats.c.id == seat_id)
    connection.execute(seat.values(hold_id=hold_id, held_until=from_now(ends)))
    return hold_id


def add_order(connection, seat_ids, buyer_id, starts="0 minutes", ends="2 minutes"):
    """An order: a row in orders, and a hold for each of its seats, in the order of seat_ids."""
    order_id = uuid4()
    connection.execute(insert(orders).values(id=order_id, buyer_id=buyer_id))
    for seat_id in seat_ids:
        add_hold(connection, seat_id, buyer_id, starts, ends, order_id)
    return order_id


def add_booking(connection, seat_id, hold_id, buyer_id, at=None):
    """A booking: a row in bookings, and the word "booked" at the seat. It is made when the hold
    begins, if the test does not say something else."""
    row = {"seat_id": seat_id, "hold_id": hold_id, "buyer_id": buyer_id}
    begin = select(holds.c.started_at).where(holds.c.id == hold_id).scalar_subquery()
    booked_at = from_now(at) if at else func.coalesce(begin, func.now())
    connection.execute(insert(bookings).values(**row, booked_at=booked_at))
    connection.execute(update(seats).where(seats.c.id == seat_id).values(booked=True))


def wait_for_a_lock(count=1):
    """Until some transaction waits for a lock of another one, or so many of them."""
    waiting = text("""
        SELECT count(*) FROM pg_stat_activity
        WHERE wait_event_type = 'Lock' AND datname = current_database()
    """)
    end = monotonic() + 5
    while monotonic() < end:
        with engine.connect() as connection:
            if connection.scalar(waiting) >= count:
                return
        sleep(0.01)
    raise AssertionError(f"not {count} at the same time wait for a lock")
