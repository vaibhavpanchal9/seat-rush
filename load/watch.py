"""Beside a load run: how much processor time the four containers use, and new connections.

It begins before k6 and ends after it. It writes two lines: "ready", and at the end one with all
numbers. load/run.sh starts it.
"""

import json
import os
from pathlib import Path
from time import sleep, time

from sqlalchemy import create_engine, text

from app.db import engine

NAMES = ("service", "postgres", "redis", "k6")
# It asks from the database "postgres", so that its own connection is not counted.
beside = create_engine(engine.url.set(database="postgres"))


def connections() -> int:
    """How many connections to our database there have ever been. Postgres counts them."""
    question = text("SELECT sessions FROM pg_stat_database WHERE datname = :name")
    with beside.connect() as connection:
        return connection.scalar(question, {"name": engine.url.database})


def used(container: str) -> float | None:
    """The processor time that this container has used so far, in seconds. None: not running."""
    try:
        lines = Path("/cgroup/docker", container, "cpu.stat").read_text().splitlines()
    except OSError:
        return None
    return int(lines[0].removeprefix("usage_usec ")) / 1_000_000


def main() -> None:
    ids = dict(zip(NAMES, os.environ["WATCH"].split(), strict=True))
    before = connections()
    print("ready", flush=True)
    samples, k6_has_run, begin = [], False, time()
    while k6_has_run or time() < begin + 30:  # if k6 fails at once, it may never be seen
        sample = {"ms": time() * 1000} | {name: used(id) for name, id in ids.items()}
        if sample["redis"] is None:  # the drill has stopped it. From now on it uses nothing
            sample["redis"] = samples[-1]["redis"] if samples else 0
        if sample["k6"] is not None:
            k6_has_run = True
            samples.append(sample)
        elif k6_has_run:
            break
        sleep(0.1)
    sleep(2)  # Postgres does not write its counters at once
    print(json.dumps({"watch": {"connections": connections() - before, "samples": samples}}))


if __name__ == "__main__":
    main()
