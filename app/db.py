"""The connection to Postgres, and the Alembic steps that build its tables."""

import os
from collections.abc import Iterator
from contextlib import contextmanager

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, ExceptionContext, create_engine, event, text

# DATABASE_URL is the address, just as Neon gives it. The engine keeps some connections open and
# lends them out. With pool_pre_ping it tests a connection before it lends it: Neon closes idle ones
# after five quiet minutes, and without the test the next request would fail.
#
# A request borrows a connection inside its own function, "with engine.connect()", and never through
# Depends. Entry 9 of the log says why. With hide_parameters an error in the log does not show the
# values of a query, like the hash of a password.
#
# The pool keeps this many connections open. If all are lent out, it opens this many extra ones, and
# throws each of them away after use. Together they are the most that are open at one time. With 0
# extra ones, a request waits until a connection comes back. Entry 26 of the log says why.
KEPT = int(os.environ.get("DB_CONNECTIONS_KEPT") or 15)
EXTRA = int(os.environ.get("DB_CONNECTIONS_EXTRA") or 0)

# Two time limits for requests, in seconds: for one statement, and for getting a free connection.
# After them the buyer gets 503 (app/errors.py).
STATEMENT_SECONDS = float(os.environ.get("DB_STATEMENT_SECONDS") or 5)
WAIT_SECONDS = float(os.environ.get("DB_WAIT_SECONDS") or 5)

# If the way to Postgres is cut, nobody says so, and a request would wait for many minutes. With
# these, Linux asks after 5 quiet seconds if the other side is there, and gives up after 10.
WAY_IS_CUT = {
    "keepalives_idle": 5,
    "keepalives_interval": 5,
    "keepalives_count": 2,
    "tcp_user_timeout": 10_000,  # milliseconds
}

engine = create_engine(
    os.environ["DATABASE_URL"],
    pool_size=KEPT,
    max_overflow=EXTRA,
    pool_timeout=WAIT_SECONDS,
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"connect_timeout": 5} | WAY_IS_CUT,
)


@event.listens_for(engine, "handle_error")
def a_failed_test_means_a_new_connection(error: ExceptionContext) -> None:
    """Postgres can close a connection in the very moment in which it is tested before lending. Then
    the error does not say so, SQLAlchemy does not understand it, and the request would get a 500.
    So every error of this test means: throw the connection away and open a new one. If Postgres is
    gone, that fails too, and the buyer gets 503 as always. Errors of our own queries stay as they
    are (entry 91 of the log).
    """
    if error.is_pre_ping:
        error.is_disconnect = True


@contextmanager
def for_request(engine: Engine) -> Iterator[Connection]:
    """A transaction with the time limit for statements. Every request uses this one.

    The limit is set anew in every transaction. Our address at Neon may go through a pool there, and
    such a pool does not take it for a whole connection. The table steps, the evenings at the start
    and the checking script may take longer, so they do not use this.
    """
    with engine.begin() as connection:
        limit = int(STATEMENT_SECONDS * 1000)
        connection.execute(text(f"SET LOCAL statement_timeout = {limit}"))
        yield connection


def alembic_config() -> Config:
    """Usually this is a file, alembic.ini. We need one setting only: the folder with the steps."""
    config = Config()
    config.set_main_option("script_location", "app:migrations")
    return config


def upgrade_tables() -> None:
    """Run every Alembic step that this database has not done yet."""
    command.upgrade(alembic_config(), "head")
