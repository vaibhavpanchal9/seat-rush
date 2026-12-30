"""The six tables, so that the queries can use them. The reasons are in entry 8 of the log.

The tables themselves are made by the Alembic steps in app/migrations. A test checks that both
agree.
"""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
)

# The hall with the one seat of app/rush.py. For real buyers it does not exist.
RUSH = "rush"

metadata = MetaData()
Time = DateTime(timezone=True)

buyers = Table(
    "buyers",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("name", Text, nullable=False, unique=True),
    Column("password_hash", Text, nullable=False),
    Column("created_at", Time, nullable=False, server_default=func.now()),
)

# One row for each evening.
shows = Table(
    "shows",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("hall", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("starts_at", Time, nullable=False),
    UniqueConstraint("hall", "starts_at"),
)

# The row of a seat alone says whether the seat is free. It never says "held": a hold ends by the
# clock, and nobody would change the word.
seats = Table(
    "seats",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("show_id", BigInteger, ForeignKey("shows.id"), nullable=False),
    Column("row_name", Text, nullable=False),
    Column("number", Integer, nullable=False),
    Column("booked", Boolean, nullable=False, server_default=false()),
    Column("hold_id", Uuid),  # no foreign key, because holds already points to seats
    Column("held_until", Time),
    UniqueConstraint("show_id", "row_name", "number"),
)

# Every hold that there ever was. None is changed for the next buyer, and none is deleted. If a
# buyer lets one go, its end moves to that moment.
holds = Table(
    "holds",
    metadata,
    Column("id", Uuid, primary_key=True),  # the service makes it
    Column("seat_id", BigInteger, ForeignKey("seats.id"), nullable=False),
    Column("buyer_id", BigInteger, ForeignKey("buyers.id"), nullable=False),
    Column("started_at", Time, nullable=False),
    Column("ends_at", Time, nullable=False),
)

# The two UNIQUE rules are the last guard: a second booking of a seat cannot be stored.
bookings = Table(
    "bookings",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("seat_id", BigInteger, ForeignKey("seats.id"), nullable=False, unique=True),
    Column("hold_id", Uuid, ForeignKey("holds.id"), nullable=False, unique=True),
    Column("buyer_id", BigInteger, ForeignKey("buyers.id"), nullable=False),
    Column("booked_at", Time, nullable=False),
)

# What was answered to a "confirm" with this key, so that the same request twice books once.
idempotency_keys = Table(
    "idempotency_keys",
    metadata,
    Column("buyer_id", BigInteger, ForeignKey("buyers.id"), primary_key=True),
    Column("key", Text, primary_key=True),
    Column("hold_id", Uuid, ForeignKey("holds.id"), nullable=False),
    Column("booking_id", BigInteger, ForeignKey("bookings.id")),  # empty, if nothing was booked
    Column("status", Integer, nullable=False),
    Column("created_at", Time, nullable=False, server_default=func.now()),
)
