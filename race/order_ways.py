"""Three ways to hold several seats. Entry 82 of the log has the rules of their race.

Way 3 is the one of the service. Ways 1 and 2 are here only to show what goes wrong with them, and
never in the live image.

Each of them gives back the seats that the buyer holds then. An empty list: none, because a seat was
taken.
"""

from uuid import UUID, uuid4

from sqlalchemy import Connection, insert

from app.booking import hold_seat
from app.errors import Problem
from app.orders import hold_seats, lock_seats
from app.tables import orders


def one_by_one(connection: Connection, seat_ids: list[int], buyer_id: int) -> list[int]:
    """Way 1: each seat in a transaction of its own, with the function for one seat. Who finds a
    seat taken goes on with the next one, and keeps what they have."""
    held = []
    for seat_id in seat_ids:
        if hold_seat(connection, seat_id, buyer_id):
            held.append(seat_id)
        connection.commit()
    return held


def as_asked_for(connection: Connection, seat_ids: list[int], buyer_id: int) -> list[int]:
    """Way 2: all in one transaction, and the rows are locked in the order of the request."""
    order_id = new_order(connection, buyer_id)
    for seat_id in seat_ids:
        lock_seats(connection, [seat_id])
    return all_or_none(connection, order_id, seat_ids, buyer_id)


def smallest_first(connection: Connection, seat_ids: list[int], buyer_id: int) -> list[int]:
    """Way 3: all in one transaction, the smallest number first. Only the service's own function."""
    return all_or_none(connection, new_order(connection, buyer_id), seat_ids, buyer_id)


def new_order(connection: Connection, buyer_id: int) -> UUID:
    order_id = uuid4()
    connection.execute(insert(orders).values(id=order_id, buyer_id=buyer_id))
    return order_id


def all_or_none(
    connection: Connection, order_id: UUID, seat_ids: list[int], buyer_id: int
) -> list[int]:
    """The function of the service. In the race "taken" is a good answer, and no error."""
    try:
        hold_seats(connection, order_id, buyer_id, seat_ids)
    except Problem as problem:
        if problem.code != "seats_taken":
            raise
        connection.rollback()
        return []
    connection.commit()
    return seat_ids


WAYS = {
    "Way 1: each seat in a transaction of its own": one_by_one,
    "Way 2: one transaction, in the order of the request": as_asked_for,
    "Way 3: one transaction, the smallest number first (the service)": smallest_first,
}
