"""Holding one seat, confirming the hold, and letting it go. Here it is decided who gets a seat.

Only the seat's own row decides, and only the clock of Postgres. The reasons are in the entries 8,
17, 19 to 21 and 37 of the log. Several seats at once are in orders.py. Nothing here sees the seats
of an order: with the hold of one of them, a buyer could confirm this seat alone.
"""

from datetime import datetime, timedelta
from typing import Annotated, NamedTuple
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel
from sqlalchemy import Connection, Row, func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as insert_or_not
from sqlalchemy.exc import IntegrityError

from app.accounts import buyer_within_limits, not_logged_in
from app.db import engine, for_request
from app.errors import Problem
from app.payment import take_payment
from app.shows import IndiaTime
from app.tables import RUSH, bookings, holds, idempotency_keys, seats, shows

router = APIRouter()
HoldingBuyer = Annotated[int, Depends(buyer_within_limits("hold"))]
ConfirmingBuyer = Annotated[int, Depends(buyer_within_limits("confirm"))]
LettingGoBuyer = Annotated[int, Depends(buyer_within_limits("let go"))]


# --- Holding --------------------------------------------------------------------------------------

TWO_MINUTES = timedelta(minutes=2)


class Hold(NamedTuple):
    id: UUID
    ends_at: datetime


class HeldSeat(BaseModel):
    hold_id: UUID
    seat_id: int
    ends_at: IndiaTime
    # By the clock of Postgres. The page counts down from it, because the clock of a visitor can be
    # wrong by minutes (entry 56 of the log).
    seconds_left: float


def hold_seat(
    connection: Connection, seat_id: int, buyer_id: int, hall: str | None = None
) -> Hold | None:
    """Change the seat only if it is free, in one statement, and see whether it did.

    Of two at the same moment, the second one waits for the first. Then Postgres checks the
    conditions again, with the row as it is now, and finds the seat held. None: not held.

    Without a hall it holds every seat except the one of the rush. A booking is final, so one real
    booking there would end the rush for good.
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
            shows.c.hall == hall if hall else shows.c.hall != RUSH,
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


def own_hold(connection: Connection, seat_id: int, buyer_id: int) -> tuple[Hold, float] | None:
    """The living hold of this buyer on this seat, and how many seconds are left. This only reads,
    so the end never moves."""
    left = func.extract("epoch", seats.c.held_until - func.clock_timestamp())
    found = connection.execute(
        select(seats.c.hold_id, seats.c.held_until, left)
        .join(holds, holds.c.id == seats.c.hold_id)
        .where(
            seats.c.id == seat_id,
            holds.c.buyer_id == buyer_id,
            holds.c.order_id.is_(None),  # not a seat of an order
            seats.c.booked.is_(False),
            seats.c.held_until > func.clock_timestamp(),
        )
    ).first()
    return (Hold(*found[:2]), float(found[2])) if found else None


def why_not(connection: Connection, seat_id: int) -> Problem:
    """The answer for a seat that could not be held. This only reads, it decides nothing."""
    begun = shows.c.starts_at <= func.clock_timestamp()
    this_seat = (seats.c.id == seat_id, shows.c.hall != RUSH)
    seat = connection.execute(select(begun).join(seats).where(*this_seat)).first()
    if seat is None:
        return Problem("no_such_seat")
    if seat[0]:
        return Problem("show_has_begun")
    return Problem("seat_taken")


THE_SAME_HOLD = {200: {"model": HeldSeat, "description": "You already hold it: the same hold"}}


@router.post("/seats/{seat_id}/hold", status_code=201, responses=THE_SAME_HOLD)
def hold(seat_id: int, buyer_id: HoldingBuyer, response: Response) -> HeldSeat:
    """Hold a free seat for two minutes. Who holds it already gets the same hold back."""
    if abs(seat_id) >= 2**63:  # Postgres stores no larger id, and would answer with an error
        raise Problem("no_such_seat")
    try:
        with for_request(engine) as connection:
            held = hold_seat(connection, seat_id, buyer_id)
            seconds_left = TWO_MINUTES.total_seconds()  # it has begun just now
            if held is None:
                # The answer to the first request may have been lost. This comes before "the evening
                # has begun", because such a hold can still be confirmed.
                own = own_hold(connection, seat_id, buyer_id)
                if own is None:
                    raise why_not(connection, seat_id)
                held, seconds_left = own
                response.status_code = 200
    except IntegrityError as error:
        if error.orig.diag.constraint_name == "holds_buyer_id_fkey":
            raise not_logged_in() from None  # a good token, but of a buyer who is not there
        raise
    return HeldSeat(
        hold_id=held.id, seat_id=seat_id, ends_at=held.ends_at, seconds_left=seconds_left
    )


# --- Confirming -----------------------------------------------------------------------------------

LONGEST_KEY = 100


class Booking(BaseModel):
    booking_id: int
    hold_id: UUID
    seat_id: int


def lock_seat(connection: Connection, hold_id: UUID, buyer_id: int) -> Row:
    """Lock the row of the seat that this hold is for. Until this transaction ends, nobody else can
    hold, confirm or let go this seat. If somebody was faster, this waits, and then it gets the row
    as it is now.
    """
    seat = connection.execute(
        select(seats.c.id, seats.c.booked, seats.c.hold_id, seats.c.held_until)
        .join(holds, holds.c.seat_id == seats.c.id)
        .where(holds.c.id == hold_id, holds.c.buyer_id == buyer_id, holds.c.order_id.is_(None))
        .with_for_update(of=seats)
    ).first()
    if seat is None:  # the same answer for a hold of somebody else, so nobody learns that it exists
        raise Problem("no_such_hold")
    return seat


def confirm_hold(connection: Connection, hold_id: UUID, buyer_id: int, key: str) -> Booking | None:
    """Book the seat of this hold. None: the payment was refused, and that is written down.

    Every other "no" is raised, and then nothing of this transaction stays.
    """
    seat = lock_seat(connection, hold_id, buyer_id)

    # Only after the lock: the same request may have been running until now.
    this_key = (idempotency_keys.c.buyer_id == buyer_id, idempotency_keys.c.key == key)
    before = connection.execute(select(idempotency_keys).where(*this_key)).first()
    if before is not None:
        if before.hold_id != hold_id:
            raise Problem("key_used")
        if before.booking_id is None:
            return None
        return Booking(booking_id=before.booking_id, hold_id=hold_id, seat_id=seat.id)

    its_own = seat.hold_id == hold_id
    if seat.booked and its_own:
        raise Problem("already_booked")

    # Reserve the key before the payment. The lock is only for this seat: the same key could be used
    # for another hold at this very moment. Then this waits until the other one has ended. The row
    # says 402 until the payment has worked.
    row = {"buyer_id": buyer_id, "key": key, "hold_id": hold_id, "status": 402}
    reserve = insert_or_not(idempotency_keys).values(**row).on_conflict_do_nothing()
    if connection.scalar(reserve.returning(idempotency_keys.c.key)) is None:
        raise Problem("key_used")

    # A statement of its own, after all waiting. A time from before could be too old.
    clock = connection.scalar(select(func.clock_timestamp()))
    if seat.booked or not its_own or seat.held_until <= clock:
        raise Problem("hold_ended")

    # From here on the hold may end: the lock keeps the others out.
    if not take_payment():
        # Write the seat's row as it is. Somebody may be waiting to hold this seat. Postgres checks
        # their conditions and reads their clock again only if the row was written (entry 20).
        same = {"held_until": seats.c.held_until}
        connection.execute(update(seats).where(seats.c.id == seat.id).values(same))
        return None

    row = {"seat_id": seat.id, "hold_id": hold_id, "buyer_id": buyer_id}
    booking_id = connection.scalar(
        # The moment before the payment, when the hold was alive. The checking script looks at it.
        insert(bookings).values(**row, booked_at=clock).returning(bookings.c.id)
    )
    connection.execute(update(seats).where(seats.c.id == seat.id).values(booked=True))
    connection.execute(
        update(idempotency_keys).where(*this_key).values(status=201, booking_id=booking_id)
    )
    return Booking(booking_id=booking_id, hold_id=hold_id, seat_id=seat.id)


@router.post("/holds/{hold_id}/confirm", status_code=201)
def confirm(
    hold_id: UUID,
    buyer_id: ConfirmingBuyer,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> Booking:
    """Pay and book. The same request with the same key books and pays only once."""
    key = (idempotency_key or "").strip()
    if not 1 <= len(key) <= LONGEST_KEY:
        raise Problem("wrong_key")
    with for_request(engine) as connection:
        booking = confirm_hold(connection, hold_id, buyer_id, key)
    # Only now, after the transaction is stored: raised inside, the 402 would be forgotten.
    if booking is None:
        raise Problem("payment_refused")
    return booking


# --- Letting go -----------------------------------------------------------------------------------


@router.delete("/holds/{hold_id}", status_code=204)
def let_go(hold_id: UUID, buyer_id: LettingGoBuyer) -> None:
    """End a hold now, so that the seat is free. If it has ended already, nothing changes."""
    with for_request(engine) as connection:
        seat = lock_seat(connection, hold_id, buyer_id)
        if seat.hold_id != hold_id:
            return  # it has ended, and the seat has a newer hold by now. That one is not touched
        if seat.booked:
            raise Problem("booking_is_final")
        # A statement of its own, after the waiting. And only a hold that is alive may get a new
        # end. For one that has ended, "now" is later than its end, so it would become longer.
        clock = connection.scalar(select(func.clock_timestamp()))
        if seat.held_until <= clock:
            return
        connection.execute(update(holds).where(holds.c.id == hold_id).values(ends_at=clock))
        connection.execute(update(seats).where(seats.c.id == seat.id).values(held_until=clock))
