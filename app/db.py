"""The connection to Postgres, and the Alembic steps that build its tables."""

import os

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine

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

engine = create_engine(
    os.environ["DATABASE_URL"],
    pool_size=KEPT,
    max_overflow=EXTRA,
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"connect_timeout": 5},
)


def alembic_config() -> Config:
    """Usually this is a file, alembic.ini. We need one setting only: the folder with the steps."""
    config = Config()
    config.set_main_option("script_location", "app:migrations")
    return config


def upgrade_tables() -> None:
    """Run every Alembic step that this database has not done yet."""
    command.upgrade(alembic_config(), "head")
