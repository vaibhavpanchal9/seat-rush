"""Two things for every test run.

The tables: they are built once from nothing, with the Alembic steps, and they are empty before
every test. The copies of the seat map are thrown away too.

A skipped test makes the run red. It has checked nothing, but the run would still look green.
Nothing here has a reason to be skipped: the tests run inside the image, with Postgres and Redis
beside them.
"""

import pytest
from sqlalchemy import text

from app import shows
from app.db import engine, upgrade_tables
from tests.database import empty_tables, refuse_other_databases


@pytest.fixture(scope="session")
def tables():
    with engine.begin() as connection:
        refuse_other_databases(connection)
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    upgrade_tables()


@pytest.fixture(autouse=True)
def clean_tables(tables):
    empty_tables(engine)
    shows.copies.finished.clear()  # the ids begin at 1 again, so an old copy would look right


def skipped(reporter):
    """How many tests, or whole test files, were skipped in this run."""
    return len(reporter.stats.get("skipped", []))


def pytest_sessionfinish(session, exitstatus):
    """At the end of a run that was green so far: red, if anything was skipped."""
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if exitstatus == 0 and skipped(reporter):
        session.exitstatus = 1


def pytest_terminal_summary(terminalreporter):
    """One line that says why such a run is red."""
    count = skipped(terminalreporter)
    if count:
        reason = f"{count} skipped. No test may be skipped, so this run is red"
        terminalreporter.write_sep("=", reason, red=True, bold=True)
