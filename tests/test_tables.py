"""The tables: what the database refuses, whatever the code does."""

import pytest
from alembic import command
from sqlalchemy import create_engine, insert, inspect, text
from sqlalchemy.exc import IntegrityError

from app import db
from app.check import count_cases
from app.db import alembic_config, engine
from app.tables import idempotency_keys, metadata
from tests.database import (
    add_booking,
    add_buyer,
    add_hold,
    add_order,
    add_show,
    empty_tables,
)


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


@pytest.mark.parametrize("of", ["a hold and an order", "nothing"])
def test_a_key_belongs_to_a_hold_or_to_an_order(of):
    with engine.begin() as connection:
        _, [seat, other_seat] = add_show(connection, seat_count=2)
        buyer = add_buyer(connection, "buyer")
        both = {
            "hold_id": add_hold(connection, seat, buyer),
            "order_id": add_order(connection, [other_seat], buyer),
        }

    row = {"buyer_id": buyer, "key": "k", "status": 402} | ({} if of == "nothing" else both)
    with pytest.raises(IntegrityError) as refused, engine.begin() as connection:
        connection.execute(insert(idempotency_keys).values(row))

    assert refused.value.orig.diag.constraint_name == "idempotency_keys_check"


@pytest.fixture
def old_tables(monkeypatch):
    """The tables as they were before orders, in a corner of their own: a schema of this database.
    The Alembic steps run there too."""
    corner = "before_orders"
    old = create_engine(engine.url, connect_args={"options": f"-csearch_path={corner}"})
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA IF EXISTS {corner} CASCADE"))
        connection.execute(text(f"CREATE SCHEMA {corner}"))
    monkeypatch.setattr(db, "engine", old)  # app/migrations/env.py takes it from there
    command.upgrade(alembic_config(), "0001")
    yield old
    old.dispose()
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA {corner} CASCADE"))


def test_the_step_for_orders_keeps_every_row(old_tables):
    """The live tables have holds, bookings and keys already. This step runs on them."""
    names = ["buyers", "shows", "seats", "holds", "bookings", "idempotency_keys"]

    def everything():
        with old_tables.connect() as connection:
            return {
                name: [
                    dict(row)
                    for row in connection.execute(text(f"SELECT * FROM {name}")).mappings()
                ]
                for name in names
            }

    with old_tables.begin() as connection:
        _, [booked, held, _] = add_show(connection, seat_count=3)
        asha, ravi = add_buyer(connection, "asha"), add_buyer(connection, "ravi")
        add_hold(connection, booked, ravi, "-9 minutes", "-7 minutes")
        hold = add_hold(connection, booked, asha, "-5 minutes", "-3 minutes")
        add_booking(connection, booked, hold, asha)
        add_hold(connection, held, ravi)
        key = text("INSERT INTO idempotency_keys VALUES (:buyer, :key, :hold, :booking, :status)")
        for name, booking, status in [("refused", None, 402), ("paid", 1, 201)]:
            values = {"key": name, "booking": booking, "status": status}
            connection.execute(key, {"buyer": asha, "hold": hold} | values)
    before = everything()
    assert [len(before[name]) for name in names] == [2, 1, 3, 3, 1, 2]

    command.upgrade(alembic_config(), "head")

    for name in ("holds", "idempotency_keys"):
        before[name] = [row | {"order_id": None} for row in before[name]]
    assert everything() == before
    with old_tables.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM orders")) == 0
        assert not any(count_cases(connection).values())


def test_only_a_test_database_is_emptied():
    # The database "postgres" is always there and has none of our tables. So nothing would be lost,
    # even if the refusal were broken.
    other = create_engine(engine.url.set(database="postgres"))

    with pytest.raises(RuntimeError, match="does not end with _test"):
        empty_tables(other)
