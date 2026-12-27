"""100 races with the simple hold, written to results/race_simple.txt.

Start it with ./race/run.sh. The rule for the result is entry 12 of the log.
"""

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
from race.buyers import BUYERS, Race, run_races
from race.simple_hold import simple_hold
from tests.database import refuse_other_databases

ROUNDS = 100
FILE = Path("results/race_simple.txt")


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
            f"Races:     {ROUNDS}, each with one new free seat and {BUYERS} buyers",
            "Buyers:    each has a thread and a database connection of its own",
        ]


def table(races: list[Race]) -> list[str]:
    lines = ["race  inside  told held  told taken  errors  holds in the table  correct"]
    for number, race in enumerate(races, start=1):
        lines.append(
            f"{number:>4}  {race.inside:>6}  {race.held:>9}  {race.taken:>10}  "
            f"{len(race.errors):>6}  {race.holds_in_table:>18}  {'yes' if race.correct else 'no'}"
        )
    return lines


def summary(races: list[Race], check_is_red: bool) -> list[str]:
    winners = sorted(race.held for race in races)
    wrong = sum(count > 1 for count in winners)
    errors = Counter(error for race in races for error in race.errors)
    shown = wrong > 0 and check_is_red
    return [
        f"Races with more than one winner:   {wrong} of {len(races)}",
        f"Races without a winner:            {winners.count(0)} of {len(races)}",
        f"Correct races:                     {sum(race.correct for race in races)} of {len(races)}",
        f"Winners in one race:               fewest {winners[0]}, most {winners[-1]}",
        f"Fewest buyers inside together:     {min(race.inside for race in races)} of {BUYERS}",
        f"Errors:                            {sum(errors.values())}",
        *(f"  {count} times {error}" for error, count in errors.most_common()),
        f"The mistake is shown (entry 12):   {'yes' if shown else 'NO'}",
    ]


def main() -> None:
    with engine.connect() as connection:
        refuse_other_databases(connection)
    upgrade_tables()
    head = settings()
    races = run_races(engine, simple_hold, ROUNDS)
    check = subprocess.run([sys.executable, "-m", "app.check"], capture_output=True, text=True)
    lines = [
        "The race with the simple hold: it reads the seat, then it writes.",
        "Written by race/simple.py. Do not change it by hand.",
        "",
        *head,
        "",
        *summary(races, check.returncode == 1),
        "",
        f"The checking script (python -m app.check) after all races, exit code {check.returncode}:",
        "",
        *(check.stdout + check.stderr).splitlines(),
        "",
        *table(races),
    ]
    FILE.write_text("\n".join(lines) + "\n")
    print(FILE.read_text())


if __name__ == "__main__":
    main()
