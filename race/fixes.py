"""Fix A, which lost against fix B by the rule in entry 17 of the log.

Fix B is the one that the service uses: hold_seat in app/booking.py.
"""

from uuid import uuid4

from sqlalchemy import Connection, func, insert, select, update

from app.booking import TWO_MINUTES, Hold
from app.tables import holds, seats, shows


def hold_with_lock(connection: Connection, seat_id: int, buyer_id: int) -> Hold | None:
    """Fix A: lock the seat's row, decide, write. The others wait until this transaction ends."""
    seat = connection.execute(
        select(seats.c.booked, seats.c.held_until, shows.c.starts_at)
        .join(shows)
        .where(seats.c.id == seat_id)
        .with_for_update(of=seats)
    ).first()
    # A statement of its own, after the lock. In the statement above, Postgres would read the clock
    # before it waits for the lock, and the time would be too old.
    clock = connection.scalar(select(func.clock_timestamp()))
    if seat is None or seat.booked or seat.starts_at <= clock:
        return None
    if seat.held_until is not None and seat.held_until > clock:
        return None

    hold = Hold(uuid4(), clock + TWO_MINUTES)
    row = {"id": hold.id, "seat_id": seat_id, "buyer_id": buyer_id}
    connection.execute(insert(holds).values(**row, started_at=clock, ends_at=hold.ends_at))
    connection.execute(
        update(seats).where(seats.c.id == seat_id).values(hold_id=hold.id, held_until=hold.ends_at)
    )
    return hold
