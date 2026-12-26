"""Step 1: all six tables. The reasons for the design are in entry 8 of docs/decisions.md.

This file stays as it is, also when the tables change later. A database that has done this step
never does it again. So every change is a new step, in a new file.
"""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE buyers (
            id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            name          text NOT NULL UNIQUE,
            password_hash text NOT NULL,
            created_at    timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE shows (
            id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            hall      text NOT NULL,
            title     text NOT NULL,
            starts_at timestamptz NOT NULL,
            UNIQUE (hall, starts_at)
        )
    """)
    op.execute("""
        CREATE TABLE seats (
            id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            show_id    bigint NOT NULL REFERENCES shows,
            row_name   text NOT NULL,
            number     integer NOT NULL,
            booked     boolean NOT NULL DEFAULT false,
            hold_id    uuid,  -- no foreign key, because holds already points to seats
            held_until timestamptz,
            UNIQUE (show_id, row_name, number)
        )
    """)
    op.execute("""
        CREATE TABLE holds (
            id         uuid PRIMARY KEY,
            seat_id    bigint NOT NULL REFERENCES seats,
            buyer_id   bigint NOT NULL REFERENCES buyers,
            started_at timestamptz NOT NULL,
            ends_at    timestamptz NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE bookings (
            id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            seat_id   bigint NOT NULL UNIQUE REFERENCES seats,
            hold_id   uuid NOT NULL UNIQUE REFERENCES holds,
            buyer_id  bigint NOT NULL REFERENCES buyers,
            booked_at timestamptz NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE idempotency_keys (
            buyer_id   bigint NOT NULL REFERENCES buyers,
            key        text NOT NULL,
            hold_id    uuid NOT NULL REFERENCES holds,
            booking_id bigint REFERENCES bookings,
            status     integer NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (buyer_id, key)
        )
    """)
