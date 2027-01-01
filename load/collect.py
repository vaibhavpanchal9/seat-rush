"""After a load run: put its numbers together, look at the tables, and say if the run is valid.

It reads the lines of k6, of load/watch.py and of load/run.sh, and prints one JSON document.
load/run.sh writes it to a file.
"""

import json
import os
import platform
import sys
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from sqlalchemy import Connection, func, select, text

from app.check import count_cases, one_moment
from app.db import EXTRA, KEPT, engine
from app.tables import bookings, holds

# Buying one seat, entry 88: by the service of version 1.0, by the one of version 2.0, and there as
# an order with one seat.
ONE_SEAT = ("before", "now", "order")
TOGETHER = 50  # percent, see entry 24 of the log

WORK = json.loads((Path(__file__).parent / "work.json").read_text())


def planned(script: str) -> tuple[int, int | None]:
    """How many bookings there must be, and how many requests. None: that depends on the speed."""
    if script == "rush":
        seats = WORK["rush"]["seats"]
        return seats, WORK["rush"]["buyers"] * seats + seats
    if script == "sale":
        rounds = WORK["sale"]["rounds"]
        booked = rounds * WORK["sale"]["different"]
        return booked, 2 * rounds * WORK["sale"]["buyers"] + booked
    if script == "greedy":  # only the normal buyers book
        return WORK["greedy"]["buyers"] * WORK["greedy"]["seats_each"], None
    return 0, None


def busy(samples: list[dict], name: str, begin_ms: float, end_ms: float) -> float:
    """How many processors this container used between the first request and the last answer."""

    def used_at(moment: float) -> float:
        earlier = [sample for sample in samples if sample["ms"] <= moment] or samples[:1]
        later = [sample for sample in samples if sample["ms"] > moment] or samples[-1:]
        a, b = earlier[-1], later[0]
        if a["ms"] == b["ms"]:
            return a[name]
        share = (moment - a["ms"]) / (b["ms"] - a["ms"])
        return a[name] + min(max(share, 0), 1) * (b[name] - a[name])

    return (used_at(end_ms) - used_at(begin_ms)) / ((end_ms - begin_ms) / 1000)


def wrong_version(run: dict) -> list[str]:
    """Did the run measure what its version says? For the runs about the limits, entry 31."""
    version, wrong = run["version"], []
    greedy = run["kinds"].get("greedy", {"requests": 0, "answers": {}})
    refused = greedy["answers"].get("429", 0)
    if version == "G0" and greedy["requests"]:
        wrong.append("there was a greedy client")
    if version in ("G1", "G2") and not greedy["requests"]:
        wrong.append("there was no greedy client")
    if version == "G1" and refused:
        wrong.append("the greedy client was refused, although there were no limits")
    if version == "G2" and not refused:
        wrong.append("the greedy client was never refused")
    if version == "O" and run["redis_commands"] > run["requests"]:
        wrong.append("Redis was asked, although there were no limits")
    if version == "H" and run["redis_commands"] < run["requests"]:
        wrong.append("Redis did not count every request")
    if version in ("old", "new", *ONE_SEAT):  # reading is counted in the memory of the service
        kinds = (run["kinds"].get(name, {"requests": 0}) for name in ("hold", "confirm"))
        if run["redis_commands"] < sum(kind["requests"] for kind in kinds):
            wrong.append("Redis did not count every hold and confirmation")
    if version in ONE_SEAT:
        planned = run["bookings"] if version == "order" else 0
        if run["booked_as_order"] != planned:
            wrong.append(f"{run['booked_as_order']} bookings as an order instead of {planned}")
    if version in ("S", "P"):
        broken = run["redis_broken"]
        if not broken or not 0 < broken["after_bookings"] < run["planned_bookings"]:
            wrong.append("Redis did not go away in the middle of the run")
        if not run["redis_pauses"]:
            wrong.append("the service did not notice that Redis was gone")
    return wrong


def what_is_wrong(run: dict) -> list[str]:
    """Why this run is not valid. Empty: it is. The rule is in the log."""
    wrong = []
    if run["k6_exit_code"] != 0:
        wrong.append(f"k6 ended with {run['k6_exit_code']}")
    if run["wrong_answers"]:
        wrong.append(f"{run['wrong_answers']} wrong answers")
    if sum(run["errors"].values()) != run["wrong_answers"]:
        wrong.append("not every wrong answer was written down")
    if run["script"] == "rush" and (run["together_percent"] or 0) < TOGETHER:
        wrong.append(
            "the buyers were not together: in the middle wave the slowest hold took "
            f"{run['together_percent'] or 0:.0f} percent of the time of the wave"
        )
    if run["version"] == "A" and run["copies"]:
        wrong.append(f"{run['copies']} seat maps were copies, and version A has none")
    if run["version"] != "A" and "map" in run["kinds"] and not run["copies"]:
        wrong.append("no seat map was a copy")
    if run["redis_pauses"] and run["version"] not in ("S", "P"):  # there it must fail
        wrong.append(f"Redis failed, and {run['redis_pauses']} times nobody asked it for a while")
    if run["requests"] == 0:
        wrong.append("no requests")
    if run["planned_requests"] not in (None, run["requests"]):
        wrong.append(f"{run['requests']} requests instead of {run['planned_requests']}")
    if run["bookings"] != run["planned_bookings"]:
        wrong.append(f"{run['bookings']} bookings instead of {run['planned_bookings']}")
    if any(run["check"].values()):
        wrong.append("the checking script is red")
    return wrong + wrong_version(run)


def collect(about: dict, lines: list[str]) -> dict:
    """Everything about one run, except for what the tables say."""
    found: dict = {"k6": {"begin_ms": 0, "end_ms": 0, "wrong_answers": 0, "kinds": {}}}
    errors: Counter[str] = Counter()
    log: Counter[str] = Counter()
    for line in lines:
        if line.startswith("LOAD-ERROR "):
            kind, status, code = line.split()[1:]
            errors[f"{kind}: answer {status}, k6 error code {code}"] += 1
        elif line.startswith("SERVICE-LOG "):
            log[line.removeprefix("SERVICE-LOG ")] += 1
        elif line.startswith("{"):
            found |= json.loads(line)
    k6, watch = found["k6"], found["watch"]
    seconds = (k6["end_ms"] - k6["begin_ms"]) / 1000
    requests = sum(kind["requests"] for kind in k6["kinds"].values())
    planned_bookings, planned_requests = planned(about["script"])
    return about | {
        "requests": requests,
        "seconds": seconds,
        "requests_per_second": requests / seconds if seconds else 0,
        "kinds": k6["kinds"],
        "wrong_answers": k6["wrong_answers"],
        "copies": k6.get("copies", 0),
        "together_percent": k6.get("together_percent"),
        "errors": dict(errors),
        "service_log": dict(log),  # its warnings and errors
        "redis_commands": found.get("redis_commands", 0),
        "redis_broken": found.get("redis_broken"),
        "new_connections": watch["connections"],
        "processors_used": {
            name: busy(watch["samples"], name, k6["begin_ms"], k6["end_ms"]) if seconds else 0
            for name in ("service", "postgres", "redis", "k6")
        },
        "planned_requests": planned_requests,
        "planned_bookings": planned_bookings,
    }


def booked_as_order(connection: Connection) -> int:
    # The service of version 1.0 has no such column.
    if "order_id" not in holds.c:
        return 0
    found = select(func.count()).select_from(bookings.join(holds, holds.c.id == bookings.c.hold_id))
    return connection.scalar(found.where(holds.c.order_id.is_not(None)))


def main() -> None:
    script, number, name, exit_code, others, waited, redis_pauses = sys.argv[1:]
    with one_moment(engine) as connection:
        in_tables = {
            "bookings": connection.scalar(select(func.count()).select_from(bookings)),
            "booked_as_order": booked_as_order(connection),
            "check": count_cases(connection),
        }
        postgres = connection.scalar(text("SHOW server_version")).split()[0]
    about = {
        "script": script,
        "round": int(number),
        "version": name,
        "connections_kept": KEPT,
        "connections_extra": EXTRA,
        "date": f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        "commit": os.environ["COMMIT"],
        "service_commit": os.environ["SERVICE_COMMIT"],
        "machine": os.environ["MACHINE"],
        "low_power_mode": os.environ["LOW_POWER_MODE"],
        "processors_in_docker": os.cpu_count(),
        "software": {
            "k6": "2.4.0",
            "Postgres": postgres,
            "Python": platform.python_version(),
            "FastAPI": version("fastapi"),
            "uvicorn": version("uvicorn"),
            "SQLAlchemy": version("SQLAlchemy"),
            "psycopg": version("psycopg"),
            "redis-py": version("redis"),
        },
        "k6_exit_code": int(exit_code),
        "other_programs_used": float(others),  # processors of the Mac, see load/mac.sh
        "waited_for_a_quiet_mac": int(waited),
        "redis_pauses": int(redis_pauses),  # lines in the log of the service, app/redis_client.py
    }
    run = collect(about, sys.stdin.read().splitlines()) | in_tables
    run["not_valid_because"] = what_is_wrong(run)
    print(json.dumps(run, indent=1))


if __name__ == "__main__":
    main()
