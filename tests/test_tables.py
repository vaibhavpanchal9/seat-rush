"""The tables: what the database refuses, whatever the code does."""

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.db import alembic_config, engine
from app.tables import metadata
from tests.database import add_booking, add_buyer, add_hold, add_show, empty_tables


def test_tables_in_the_code_and_alembic_steps_agree():
    command.check(alembic_config())  # an error, if a new step would be needed

    # Alembic does not compare primary keys, so that is done here.
    for table in metadata.sorted_tables:
        in_the_database = inspect(engine).get_pk_constraint(table.name)["constrained_columns"]
        assert in_the_database == [column.name for column in table.primary_key], table.name


def test_unique_rules_are_those_of_the_design():
    rules = text("""
        SELECT conrelid::regclass || ' ' || pg_get_constraintdef(oid) FROM pg_constraint
        WHERE connamespace = 'public'::regnamespace AND contype IN ('u', 'p')
        AND conkey <> '{1}'  -- without the plain ids, which are the first column
    """)
    with engine.connect() as connection:
        found = set(connection.scalars(rules))

    assert found == {
        "buyers UNIQUE (name)",
        "shows UNIQUE (hall, starts_at)",
        "seats UNIQUE (show_id, row_name, number)",
        "bookings UNIQUE (seat_id)",
        "bookings UNIQUE (hold_id)",
        "idempotency_keys PRIMARY KEY (buyer_id, key)",
    }


def test_second_booking_of_a_seat_is_refused():
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        first, second = add_buyer(connection, "first"), add_buyer(connection, "second")
        ended = add_hold(connection, seat, first, starts="-3 minutes", ends="-1 minute")
        alive = add_hold(connection, seat, second)
        add_booking(connection, seat, ended, first)

    with pytest.raises(IntegrityError) as refused, engine.begin() as connection:
        add_booking(connection, seat, alive, second)

    assert refused.value.orig.diag.constraint_name == "bookings_seat_id_key"


def test_second_booking_of_a_hold_is_refused():
    with engine.begin() as connection:
        _, [seat, other_seat] = add_show(connection, seat_count=2)
        buyer = add_buyer(connection, "buyer")
        hold = add_hold(connection, seat, buyer)
        add_booking(connection, seat, hold, buyer)

    with pytest.raises(IntegrityError) as refused, engine.begin() as connection:
        add_booking(connection, other_seat, hold, buyer)

    assert refused.value.orig.diag.constraint_name == "bookings_hold_id_key"


def test_only_a_test_database_is_emptied():
    # The database "postgres" is always there and has none of our tables. So nothing would be lost,
    # even if the refusal were broken.
    other = create_engine(engine.url.set(database="postgres"))

    with pytest.raises(RuntimeError, match="does not end with _test"):
        empty_tables(other)
