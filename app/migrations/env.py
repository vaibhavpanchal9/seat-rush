"""Alembic runs this file. It says which database is changed, and which tables the code knows."""

from alembic import context

from app.db import engine
from app.tables import metadata

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=metadata, compare_server_default=True)
    # One transaction: a step that fails in the middle leaves nothing behind.
    with context.begin_transaction():
        context.run_migrations()
