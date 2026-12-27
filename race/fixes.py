"""The two fixes for the mistake of the simple hold. Entry 17 of the log compares them.

Both give back the hold, or None if the seat cannot be held.
"""

from datetime import datetime, timedelta
from typing import NamedTuple
from uuid import UUID, uuid4

from sqlalchemy import Connection, func, insert, or_, select, update

from app.tables import holds, seats, shows

TWO_MINUTES = timedelta(minutes=2)


class Hold(NamedTuple):
    id: UUID
    ends_at: datetime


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


def hold_with_one_update(connection: Connection, seat_id: int, buyer_id: int) -> Hold | None:
    """Fix B: change the seat only if it is free, in one statement, and see whether it did.

    Of two at the same moment, the second one waits for the first. Then Postgres checks the
    conditions again, with the row as it is now, and finds the seat held.
    """
    hold_id = uuid4()
    clock = func.clock_timestamp()
    ends_at = connection.scalar(
        update(seats)
        .where(
            seats.c.id == seat_id,
            seats.c.booked.is_(False),
            or_(seats.c.held_until.is_(None), seats.c.held_until <= clock),
            shows.c.id == seats.c.show_id,
            shows.c.starts_at > clock,
        )
        .values(hold_id=hold_id, held_until=clock + TWO_MINUTES)
        .returning(seats.c.held_until)
    )
    if ends_at is None:
        return None
    row = {"id": hold_id, "seat_id": seat_id, "buyer_id": buyer_id}
    connection.execute(
        insert(holds).values(**row, started_at=ends_at - TWO_MINUTES, ends_at=ends_at)
    )
    return Hold(hold_id, ends_at)
