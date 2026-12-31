"""An order: several seats of one evening, held together and paid once.

All or nothing: if one seat is taken, none is held. The rows of the seats are always locked in the
same order, the smallest number first. So two orders that want some of the same seats wait in one
direction only, and never both for each other. The reasons are in entry 82 of the log.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import AfterValidator, BaseModel, Field
from pydantic_core import PydanticCustomError
from sqlalchemy import Connection, Row, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as insert_or_not
from sqlalchemy.exc import IntegrityError

from app.accounts import Sent, counted_buyer, not_logged_in
from app.booking import LONGEST_KEY, TWO_MINUTES, ConfirmingBuyer, LettingGoBuyer
from app.db import engine, for_request
from app.errors import Problem
from app.payment import take_payment
from app.shows import IndiaTime
from app.tables import RUSH, bookings, holds, idempotency_keys, orders, seats, shows

router = APIRouter()
MOST_SEATS = 6  # the checking script has the same number


def each_only_once(ids: list[int]) -> list[int]:
    if len(set(ids)) < len(ids):
        raise PydanticCustomError("seat_twice", "A seat stands there twice.")
    return ids


SeatNumber = Annotated[int, Field(ge=1, lt=2**63)]
SeatNumbers = Annotated[
    list[SeatNumber], Field(min_length=1, max_length=MOST_SEATS), AfterValidator(each_only_once)
]


class Wanted(BaseModel):
    seat_ids: SeatNumbers


async def holding_buyer(wanted: Wanted, request: Request, sent: Sent) -> int:
    """Every seat counts for the limit. Otherwise one buyer could hold a whole evening."""
    return await counted_buyer("hold", request, sent, many=len(wanted.seat_ids))


class HeldOrder(BaseModel):
    order_id: UUID
    seat_ids: list[int]
    ends_at: IndiaTime
    seconds_left: float


class OneBooking(BaseModel):
    booking_id: int
    seat_id: int


class BookedOrder(BaseModel):
    order_id: UUID
    bookings: list[OneBooking]


# --- Holding --------------------------------------------------------------------------------------


def lock_seats(connection: Connection, seat_ids: list[int]) -> list[Row]:
    """Lock these rows, always the smallest number first. Who comes later waits, and then gets the
    rows as they are now. The seat of the rush is not found: a real booking would end the rush."""
    return connection.execute(
        select(seats, shows.c.starts_at)
        .join(shows)
        .where(seats.c.id.in_(seat_ids), shows.c.hall != RUSH)
        .order_by(seats.c.id)
        .with_for_update(of=seats)
    ).all()


def hold_seats(
    connection: Connection, order_id: UUID, buyer_id: int, seat_ids: list[int]
) -> datetime:
    """Hold all of these seats, or none. Every "no" is raised, and then nothing of this stays."""
    found = lock_seats(connection, seat_ids)
    # A statement of its own, after all waiting. A time from before could be too old.
    clock = connection.scalar(select(func.clock_timestamp()))
    if len(found) < len(seat_ids):
        raise Problem("no_such_seat")
    if len({seat.show_id for seat in found}) > 1:
        raise Problem("different_evenings")
    if found[0].starts_at <= clock:
        raise Problem("show_has_begun")
    taken = [one.id for one in found if one.booked or (one.held_until and one.held_until > clock)]
    if taken:
        raise Problem("seats_taken", more={"seat_ids": taken})

    ends_at = clock + TWO_MINUTES
    held = connection.execute(
        update(seats)
        .where(seats.c.id.in_(seat_ids))
        .values(hold_id=func.gen_random_uuid(), held_until=ends_at)
        .returning(seats.c.id, seats.c.hold_id)
    ).all()
    same = {"buyer_id": buyer_id, "order_id": order_id, "started_at": clock, "ends_at": ends_at}
    rows = [{"id": one.hold_id, "seat_id": one.id} | same for one in held]
    connection.execute(insert(holds).values(rows))
    return ends_at


def the_same_order(
    connection: Connection, order_id: UUID, buyer_id: int, seat_ids: list[int]
) -> tuple[datetime, float]:
    """When this order ends, and how many seconds are left. The answer to the first request may have
    been lost. This only reads, so the end never moves."""
    left = func.extract("epoch", holds.c.ends_at - func.clock_timestamp())
    found = connection.execute(
        select(holds.c.seat_id, holds.c.ends_at, left.label("left"), bookings.c.id.label("booked"))
        .outerjoin(bookings, bookings.c.hold_id == holds.c.id)
        .where(holds.c.order_id == order_id, holds.c.buyer_id == buyer_id)
        .order_by(holds.c.seat_id)
    ).all()
    if [one.seat_id for one in found] != sorted(seat_ids):
        raise Problem("order_used")
    if found[0].booked:
        raise Problem("already_paid")
    if found[0].left <= 0:
        raise Problem("order_ended")
    return found[0].ends_at, float(found[0].left)


THE_SAME_ORDER = {200: {"model": HeldOrder, "description": "You already hold it: the same order"}}


@router.put("/orders/{order_id}", status_code=201, responses=THE_SAME_ORDER)
def hold_order(
    order_id: UUID,
    wanted: Wanted,
    buyer_id: Annotated[int, Depends(holding_buyer)],
    response: Response,
) -> HeldOrder:
    """Hold up to six seats of one evening for two minutes, all or none.

    The page makes the number of the order. So the same request twice is one order.
    """
    try:
        with for_request(engine) as connection:
            row = {"id": order_id, "buyer_id": buyer_id}
            new = insert_or_not(orders).values(**row).on_conflict_do_nothing()
            if connection.scalar(new.returning(orders.c.id)) is None:
                ends_at, left = the_same_order(connection, order_id, buyer_id, wanted.seat_ids)
                response.status_code = 200
            else:
                ends_at = hold_seats(connection, order_id, buyer_id, wanted.seat_ids)
                left = TWO_MINUTES.total_seconds()
    except IntegrityError as error:
        if error.orig.diag.constraint_name == "orders_buyer_id_fkey":
            raise not_logged_in() from None  # a good token, but of a buyer who is not there
        raise
    seat_ids = sorted(wanted.seat_ids)
    return HeldOrder(order_id=order_id, seat_ids=seat_ids, ends_at=ends_at, seconds_left=left)


# --- Confirming -----------------------------------------------------------------------------------


def lock_order(connection: Connection, order_id: UUID, buyer_id: int) -> list[Row]:
    """The seats of this order, locked in the same direction as everywhere."""
    found = connection.execute(
        select(
            seats.c.id,
            seats.c.booked,
            seats.c.held_until,
            holds.c.id.label("hold_id"),
            (seats.c.hold_id == holds.c.id).label("its_own"),  # false: a newer hold has the seat
        )
        .join(holds, holds.c.seat_id == seats.c.id)
        .where(holds.c.order_id == order_id, holds.c.buyer_id == buyer_id)
        .order_by(seats.c.id)
        .with_for_update(of=seats)
    ).all()
    if not found:  # the same answer for an order of somebody else
        raise Problem("no_such_order")
    return found


def confirm_order(
    connection: Connection, order_id: UUID, buyer_id: int, key: str
) -> list[OneBooking] | None:
    """Book all seats of this order. None: the payment was refused, and that is written down.

    The steps are those of confirm_hold, and their reasons stand there.
    """
    mine = lock_order(connection, order_id, buyer_id)

    this_key = (idempotency_keys.c.buyer_id == buyer_id, idempotency_keys.c.key == key)
    before = connection.execute(select(idempotency_keys).where(*this_key)).first()
    if before is not None:
        if before.order_id != order_id:
            raise Problem("key_used")
        return bookings_of(connection, order_id) if before.status == 201 else None

    if all(seat.booked and seat.its_own for seat in mine):
        raise Problem("already_paid")

    row = {"buyer_id": buyer_id, "key": key, "order_id": order_id, "status": 402}
    reserve = insert_or_not(idempotency_keys).values(**row).on_conflict_do_nothing()
    if connection.scalar(reserve.returning(idempotency_keys.c.key)) is None:
        raise Problem("key_used")

    clock = connection.scalar(select(func.clock_timestamp()))
    if any(seat.booked or not seat.its_own or seat.held_until <= clock for seat in mine):
        raise Problem("order_ended")

    seat_ids = [seat.id for seat in mine]
    if not take_payment():  # once, for the whole order
        same = {"held_until": seats.c.held_until}  # as in confirm_hold, for those who wait
        connection.execute(update(seats).where(seats.c.id.in_(seat_ids)).values(same))
        return None

    same = {"buyer_id": buyer_id, "booked_at": clock}
    rows = [{"seat_id": one.id, "hold_id": one.hold_id} | same for one in mine]
    connection.execute(insert(bookings).values(rows))
    connection.execute(update(seats).where(seats.c.id.in_(seat_ids)).values(booked=True))
    connection.execute(update(idempotency_keys).where(*this_key).values(status=201))
    return bookings_of(connection, order_id)


def bookings_of(connection: Connection, order_id: UUID) -> list[OneBooking]:
    found = connection.execute(
        select(bookings.c.id.label("booking_id"), bookings.c.seat_id)
        .join(holds, holds.c.id == bookings.c.hold_id)
        .where(holds.c.order_id == order_id)
        .order_by(bookings.c.seat_id)
    ).mappings()
    return [OneBooking(**row) for row in found]


@router.post("/orders/{order_id}/confirm", status_code=201)
def confirm(
    order_id: UUID,
    buyer_id: ConfirmingBuyer,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> BookedOrder:
    """Pay once and book all seats. The same request with the same key books and pays only once."""
    key = (idempotency_key or "").strip()
    if not 1 <= len(key) <= LONGEST_KEY:
        raise Problem("wrong_key")
    with for_request(engine) as connection:
        booked = confirm_order(connection, order_id, buyer_id, key)
    if booked is None:
        raise Problem("payment_refused")
    return BookedOrder(order_id=order_id, bookings=booked)


# --- Letting go -----------------------------------------------------------------------------------


@router.delete("/orders/{order_id}", status_code=204)
def let_go(order_id: UUID, buyer_id: LettingGoBuyer) -> None:
    """End an order now, so that its seats are free. If it has ended already, nothing changes."""
    with for_request(engine) as connection:
        mine = lock_order(connection, order_id, buyer_id)
        if any(seat.booked and seat.its_own for seat in mine):
            raise Problem("booking_is_final")
        clock = connection.scalar(select(func.clock_timestamp()))
        alive = [seat for seat in mine if seat.its_own and seat.held_until > clock]
        if not alive:
            return
        of_seats = seats.c.id.in_([seat.id for seat in alive])
        of_holds = holds.c.id.in_([seat.hold_id for seat in alive])
        connection.execute(update(holds).where(of_holds).values(ends_at=clock))
        connection.execute(update(seats).where(of_seats).values(held_until=clock))
