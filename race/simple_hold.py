"""The simple hold, with its mistake. It is here on purpose, and never in the live image.

It reads the seat, and if the seat is free, it writes. Between the two, others can read the same
seat, and they also find it free.
"""

from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import Connection, func, insert, select, update

from app.tables import holds, seats

TWO_MINUTES = timedelta(minutes=2)


def simple_hold(connection: Connection, seat_id: int, buyer_id: int) -> UUID | None:
    """Gives back the id of the new hold, or None if the seat is taken."""
    # The clock of Postgres comes with the seat. All times here are made from it.
    clock = func.clock_timestamp().label("clock")
    seat = connection.execute(
        select(seats.c.booked, seats.c.held_until, clock).where(seats.c.id == seat_id)
    ).one()
    still_held = seat.held_until is not None and seat.held_until > seat.clock
    if seat.booked or still_held:
        return None

    # The mistake: what was read may no longer be true here.
    hold_id, ends_at = uuid4(), seat.clock + TWO_MINUTES
    connection.execute(
        insert(holds).values(
            id=hold_id, seat_id=seat_id, buyer_id=buyer_id, started_at=seat.clock, ends_at=ends_at
        )
    )
    connection.execute(
        update(seats).where(seats.c.id == seat_id).values(hold_id=hold_id, held_until=ends_at)
    )
    return hold_id
