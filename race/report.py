"""What every result file says about its run: when, which code, which machine, and the check."""

import os
import platform
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from sqlalchemy import text

from app.db import engine, upgrade_tables
from race.buyers import Race
from tests.database import refuse_other_databases


def prepare() -> None:
    """Only a test database, and with all tables."""
    with engine.connect() as connection:
        refuse_other_databases(connection)
    upgrade_tables()


def settings() -> list[str]:
    with engine.connect() as connection:

        def show(name: str) -> str:
            return connection.scalar(text(f"SHOW {name}"))

        return [
            f"Date:      {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
            f"Commit:    {os.environ['COMMIT']}",
            f"Machine:   {os.environ['MACHINE']}",
            f"Docker:    {os.cpu_count()} processors, {platform.machine()}. Buyers and Postgres "
            "run on this one machine.",
            f"Software:  Python {platform.python_version()}, SQLAlchemy {version('SQLAlchemy')}, "
            f"psycopg {version('psycopg')}, Postgres {show('server_version').split()[0]}",
            f"Postgres:  {show('transaction_isolation')}, "
            f"max_connections {show('max_connections')}",
        ]


def run_check() -> tuple[int, list[str]]:
    """Run the checking script like anybody would. Gives back its exit code and its lines."""
    check = subprocess.run([sys.executable, "-m", "app.check"], capture_output=True, text=True)
    lines = (check.stdout + check.stderr).splitlines()
    head = "The checking script (python -m app.check) after all races"
    return check.returncode, [f"{head}, exit code {check.returncode}:", "", *lines]


def count_errors(errors: list[str]) -> list[str]:
    return [f"  {count} times {error}" for error, count in Counter(errors).most_common()]


def race_line(number: int, race: Race) -> str:
    """One race as one line, in the columns of RACE_HEAD."""
    return (
        f"{number:>4}  {race.inside:>6}  {race.held:>9}  {race.taken:>10}  "
        f"{len(race.errors):>6}  {race.holds_in_table:>18}  {'yes' if race.correct else 'no':>7}"
    )


RACE_HEAD = "race  inside  told held  told taken  errors  holds in the table  correct"


def write(file: str, lines: list[str]) -> None:
    path = Path("results") / file
    path.write_text("\n".join(lines) + "\n")
    print(path.read_text())
