"""The checking script: do the tables hold anything that must never happen?

    python -m app.check

It only reads. All rules look at the same moment of the tables, also while others write. It ends
with 0 if no rule finds a case, and with 1 if one does.
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, text

from app.db import engine

# Each query gives back one row for each case that it finds.
RULES = {
    "a seat sold twice": """
        SELECT seat_id FROM bookings GROUP BY seat_id HAVING count(*) > 1
    """,
    "a booking without a hold": """
        SELECT b.id FROM bookings b LEFT JOIN holds h ON h.id = b.hold_id WHERE h.id IS NULL
    """,
    # Counted for each evening. A booking of a seat that is not there belongs to no evening, and
    # "no evening" has 0 seats.
    "an evening with more seats sold than exist": """
        SELECT s.show_id FROM bookings b LEFT JOIN seats s ON s.id = b.seat_id
        GROUP BY s.show_id
        HAVING count(*) > (SELECT count(*) FROM seats x WHERE x.show_id = s.show_id)
    """,
    # In the order of their beginnings, it is enough to compare each hold with the next one of the
    # same seat: if a later one begins before this one has ended, then the next one does so too.
    # Every hold with every other one would take very long at the seat of the rush (entry 61).
    "two holds of one seat at the same moment": """
        SELECT id FROM (
            SELECT id, ends_at, lead(started_at) OVER (
                PARTITION BY seat_id ORDER BY started_at, ends_at) AS next_begins
            FROM holds) AS in_order
        WHERE next_begins < ends_at
    """,
    "a hold that began after the hold that was booked": """
        SELECT later.id FROM bookings b
        JOIN holds won ON won.id = b.hold_id
        JOIN holds later ON later.seat_id = b.seat_id
        WHERE later.started_at > won.started_at
    """,
    "a booking whose seat or buyer is not the one of its hold": """
        SELECT b.id FROM bookings b JOIN holds h ON h.id = b.hold_id
        WHERE h.seat_id <> b.seat_id OR h.buyer_id <> b.buyer_id
    """,
    # If the seat is booked, its row names the hold of the booking. If not, its row names a hold of
    # this seat, or none, and then no hold of this seat may still be alive. No other hold may have
    # begun after the end of the one that it names. The end is the same in both tables. The holds of
    # each seat are collected once, and not again for every seat.
    "a seat whose row does not agree with holds and bookings": """
        WITH of_seat AS (
            SELECT seat_id, max(started_at) AS last_begin, max(ends_at) AS last_end
            FROM holds GROUP BY seat_id)
        SELECT s.id FROM seats s
        LEFT JOIN holds h ON h.id = s.hold_id
        LEFT JOIN of_seat ON of_seat.seat_id = s.id
        WHERE s.booked <> EXISTS (SELECT FROM bookings b WHERE b.seat_id = s.id)
           OR s.booked AND NOT EXISTS (
                  SELECT FROM bookings b WHERE b.seat_id = s.id AND b.hold_id = s.hold_id)
           OR NOT s.booked AND s.hold_id IS NOT NULL AND (h.id IS NULL OR h.seat_id <> s.id)
           OR h.ends_at <> s.held_until
           OR (s.hold_id IS NULL) <> (s.held_until IS NULL)
           OR s.hold_id IS NULL AND of_seat.last_end > now()
           OR NOT s.booked AND of_seat.last_begin >= h.ends_at
    """,
    "a booking made before or after the time of its hold": """
        SELECT b.id FROM bookings b JOIN holds h ON h.id = b.hold_id
        WHERE b.booked_at < h.started_at OR b.booked_at >= h.ends_at
    """,
    "a hold that began after its evening had begun": """
        SELECT h.id FROM holds h JOIN seats s ON s.id = h.seat_id JOIN shows e ON e.id = s.show_id
        WHERE h.started_at >= e.starts_at
    """,
    # Letting go makes a hold shorter. If it touched one that has ended, that one would get longer.
    "a hold that is longer than two minutes, or ends before it begins": """
        SELECT id FROM holds
        WHERE ends_at > started_at + interval '2 minutes' OR ends_at < started_at
    """,
    # 201 means booked, everything else means not booked.
    "a stored answer that does not fit its booking": """
        SELECT k.key FROM idempotency_keys k LEFT JOIN bookings b ON b.id = k.booking_id
        WHERE k.hold_id IS NOT NULL AND (
              (k.status = 201) <> (k.booking_id IS NOT NULL)
           OR b.hold_id <> k.hold_id OR b.buyer_id <> k.buyer_id)
    """,
    "an order that is booked only in part": """
        SELECT h.order_id FROM holds h LEFT JOIN bookings b ON b.hold_id = h.id
        WHERE h.order_id IS NOT NULL
        GROUP BY h.order_id HAVING count(b.id) NOT IN (0, count(*))
    """,
    # From 1 to 6 seats of one evening, all held by its buyer and for the same two minutes.
    "an order whose holds do not belong together": """
        SELECT o.id FROM orders o
        LEFT JOIN holds h ON h.order_id = o.id LEFT JOIN seats s ON s.id = h.seat_id
        GROUP BY o.id
        HAVING count(h.id) NOT BETWEEN 1 AND 6 OR count(DISTINCT s.show_id) > 1
            OR count(DISTINCT (h.started_at, h.ends_at)) > 1 OR bool_or(h.buyer_id <> o.buyer_id)
    """,
    "a stored answer that does not fit its order": """
        SELECT k.key FROM idempotency_keys k JOIN orders o ON o.id = k.order_id
        WHERE o.buyer_id <> k.buyer_id OR k.booking_id IS NOT NULL
           OR k.status = 201 AND NOT EXISTS (
                  SELECT FROM holds h JOIN bookings b ON b.hold_id = h.id WHERE h.order_id = o.id)
    """,
    # Every payment that worked has a key with 201.
    "a booked order that was not paid exactly once": """
        WITH booked AS (
            SELECT DISTINCT h.order_id FROM holds h JOIN bookings b ON b.hold_id = h.id
            WHERE h.order_id IS NOT NULL)
        SELECT booked.order_id FROM booked
        LEFT JOIN idempotency_keys k ON k.order_id = booked.order_id AND k.status = 201
        GROUP BY booked.order_id HAVING count(k.key) <> 1
    """,
}


@contextmanager
def one_moment(engine: Engine) -> Iterator[Connection]:
    """A transaction that cannot write, and that sees the tables as they were at its first query."""
    with engine.connect() as connection:
        yield connection.execution_options(
            isolation_level="REPEATABLE READ", postgresql_readonly=True
        )


def count_cases(connection: Connection) -> dict[str, int]:
    """For each rule, how many cases it finds."""
    return {
        rule: connection.scalar(text(f"SELECT count(*) FROM ({query}) AS cases"))
        for rule, query in RULES.items()
    }


def main() -> None:
    with one_moment(engine) as connection:
        cases = count_cases(connection)
    for rule, count in cases.items():
        print(f"{count:>8}  {rule}")
    red = any(cases.values())
    print("RED: the tables hold what must never happen." if red else "GREEN: no rule is broken.")
    sys.exit(1 if red else 0)


if __name__ == "__main__":
    main()
