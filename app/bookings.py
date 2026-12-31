"""GET /me/bookings: what this buyer has booked. It only reads."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from app.accounts import logged_in_buyer
from app.db import engine, for_request
from app.limits import reading
from app.shows import IndiaTime
from app.tables import bookings, holds, seats, shows

router = APIRouter()
MOST = 200  # bookings in one answer


class BookedSeat(BaseModel):
    booking_id: int
    order_id: UUID | None  # the seats of one order were paid together
    show_id: int
    title: str
    starts_at: IndiaTime
    seat_id: int
    row: str
    number: int


class MyBookings(BaseModel):
    bookings: list[BookedSeat]
    more: bool  # there are older ones that are not in this answer


@router.get("/me/bookings", dependencies=[Depends(reading)])
def my_bookings(buyer_id: Annotated[int, Depends(logged_in_buyer)]) -> MyBookings:
    """The bookings of this buyer, the newest first."""
    query = (
        select(
            bookings.c.id.label("booking_id"),
            holds.c.order_id,
            shows.c.id.label("show_id"),
            shows.c.title,
            shows.c.starts_at,
            seats.c.id.label("seat_id"),
            seats.c.row_name.label("row"),
            seats.c.number,
        )
        .join(holds, holds.c.id == bookings.c.hold_id)
        .join(seats, seats.c.id == bookings.c.seat_id)
        .join(shows, shows.c.id == seats.c.show_id)
        .where(bookings.c.buyer_id == buyer_id)
        .order_by(bookings.c.booked_at.desc(), bookings.c.id.desc())
        .limit(MOST + 1)  # one more, to see if there are more
    )
    with for_request(engine) as connection:
        found = connection.execute(query).mappings().all()
    return MyBookings(bookings=[BookedSeat(**row) for row in found[:MOST]], more=len(found) > MOST)
