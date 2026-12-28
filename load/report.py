"""Puts all measured load runs into one report. The entries 24 and 25 of the log have the method and
the rule.

    python -m load.report > results/load_connections.txt

load/run.sh does this at the end. It reads only the files in results/load/.
"""

import json
from pathlib import Path

RUNS = Path("results/load")
SCRIPTS = {
    "rush": "The rush: all buyers want one seat after the other",
    "sale": "The sale: map, hold and confirm in the big hall",
    "browse": "Browsing: the map of the big hall",
    "login": "Logging in. Measured only as built",
}
APART = 110  # the faster middle run has at least 110 percent of the slower one


LIMIT = 0.5  # load/run.sh waits before a run if the other programs use more processors


def middle(runs: list[dict]) -> dict:
    """The run with the middle number of requests per second. All its other numbers come with it."""
    if len(runs) != 3:
        raise ValueError(f"three runs are needed, and here are {len(runs)}")
    return sorted(runs, key=lambda run: run["requests_per_second"])[1]


def compare(a_runs: list[dict], b_runs: list[dict]) -> str:
    """What the rule says about B: "faster", "slower" or "no clear difference"."""
    if any(run["not_valid_because"] for run in a_runs + b_runs):
        raise ValueError("a run is not valid, so nothing is compared")
    a_middle, b_middle = middle(a_runs), middle(b_runs)
    b_of_round = {run["round"]: run for run in b_runs}
    pairs = [
        (a["requests_per_second"], b_of_round[a["round"]]["requests_per_second"]) for a in a_runs
    ]
    a, b = a_middle["requests_per_second"], b_middle["requests_per_second"]
    if all(b > a for a, b in pairs) and b * 100 >= a * APART:
        return "faster"
    if all(b < a for a, b in pairs) and a * 100 >= b * APART:
        return "slower"
    return "no clear difference"


HEAD = (
    "version  round  requests  seconds  requests/s  bookings  errors  new connections  "
    "busy: service  Postgres    k6  others  waited  valid"
)


def run_line(run: dict) -> str:
    busy = run["processors_used"]
    return (
        f"{run['version']:<7}  {run['round']:>5}  {run['requests']:>8}  {run['seconds']:>7.1f}  "
        f"{run['requests_per_second']:>10.1f}  {run['bookings']:>8}  {run['wrong_answers']:>6}  "
        f"{run['new_connections']:>15}  {busy['service']:>13.2f}  {busy['postgres']:>8.2f}  "
        f"{busy['k6']:>4.2f}  {run['other_programs_used']:>6.2f}  "
        f"{run['waited_for_a_quiet_mac']:>6}  {'no' if run['not_valid_because'] else 'yes':>5}"
    )


def kind_lines(run: dict) -> list[str]:
    lines = []
    for name, kind in run["kinds"].items():
        answers = ", ".join(f"{count} times {status}" for status, count in kind["answers"].items())
        lines.append(
            f"  {run['version']}  {name:<7}  middle {kind['middle_ms']:>7.1f} ms   "
            f"slowest 5 percent from {kind['slowest_5_percent_ms']:>7.1f} ms   "
            f"slowest 1 percent from {kind['slowest_1_percent_ms']:>7.1f} ms   {answers}"
        )
    return lines


def together_line(runs: list[dict]) -> list[str]:
    """Only for the rush: whether the buyers of a wave were together."""
    shares = [
        f"{run['version']}{run['round']} {run['together_percent']:.0f}"
        for run in runs
        if run.get("together_percent") is not None
    ]
    if not shares:
        return []
    return ["", f"The slowest hold in percent of its wave, middle wave: {', '.join(shares)}"]


def problems(runs: list[dict]) -> list[str]:
    lines = []
    for run in runs:
        about = f"{run['version']}, round {run['round']}"
        lines += [f"  {about}: NOT VALID: {reason}" for reason in run["not_valid_because"]]
        lines += [f"  {about}: {count} times {error}" for error, count in run["errors"].items()]
        if run["other_programs_used"] > LIMIT:
            lines.append(
                f"  {about}: the other programs used {run['other_programs_used']:.2f} processors "
                "during this run. That is a lot."
            )
    return lines


def script_part(title: str, runs: list[dict]) -> list[str]:
    lines = ["", title, "", HEAD, *map(run_line, runs), *together_line(runs), *problems(runs)]
    by_version = {name: [run for run in runs if run["version"] == name] for name in "AB"}
    by_version = {name: found for name, found in by_version.items() if found}
    if any(len(found) != 3 for found in by_version.values()):
        return [*lines, "", "Not all three runs are there, so there is no middle run."]

    middles = {name: middle(found) for name, found in by_version.items()}
    names = ", ".join(f"{name} round {run['round']}" for name, run in middles.items())
    lines += ["", f"The middle run ({names}):"]
    for run in middles.values():
        lines += kind_lines(run)
    if len(by_version) == 2:
        if any(run["not_valid_because"] for run in runs):
            return [*lines, "The rule says nothing, because a run is not valid."]
        a, b = (middles[name]["requests_per_second"] for name in "AB")
        difference = (b / a - 1) * 100
        lines.append(
            f"The middle runs: A {a:.1f}, B {b:.1f} requests per second ({difference:+.1f} "
            f"percent). The rule says about B: {compare(by_version['A'], by_version['B'])}."
        )
    return lines


def report(runs: list[dict]) -> list[str]:
    first = runs[0]
    dates = sorted(run["date"] for run in runs)
    software = ", ".join(f"{name} {number}" for name, number in first["software"].items())
    low_power = ", ".join(sorted({run["low_power_mode"] for run in runs}))
    commits = ", ".join(sorted({run["commit"] for run in runs}))
    lines = [
        "The load runs: the number of database connections (docs/decisions.md, 24 and 25)",
        "",
        f"Date:      {dates[0]} to {dates[-1]}",
        f"Commit:    {commits}",
        f"Machine:   {first['machine']}. Docker has {first['processors_in_docker']} processors.",
        "           The buyers, the service and Postgres run on this one machine.",
        f"           Low Power Mode: {low_power}.",
        f"Software:  {software}",
        "Versions:  A as built: 5 connections are kept, up to 10 extra ones are thrown away",
        "           after use. B: 15 are kept, no extra ones.",
        "Busy:      how many processors a container used on average. 1.00 is one whole processor.",
        "Others:    how many processors the other programs of the Mac used during the run, without",
        "           Docker. Waited: how often the script found them too busy before the run.",
        "Order:     A, B in round 1, B, A in round 2, A, B in round 3.",
        "Times:     many buyers ask at the same time and wait in line. So the waiting time grows",
        "           with the number of buyers. It is not the time that one request needs alone.",
        "Runs:      one file for each in results/load/, also with the checking script's counts.",
    ]
    for script, title in SCRIPTS.items():
        found = [run for run in runs if run["script"] == script]
        if found:
            lines += script_part(
                title, sorted(found, key=lambda run: (run["round"], run["version"]))
            )
    return lines


if __name__ == "__main__":
    print("\n".join(report([json.loads(path.read_text()) for path in sorted(RUNS.glob("*.json"))])))
