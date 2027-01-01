"""Puts all measured load runs of one series into one report.

    python -m load.report limits > results/limits.txt

load/run.sh does this at the end. It reads only the files in the folder of the series.
"""

import json
import sys
from pathlib import Path

from load.report_limits import drill_part, greedy_part, price_line

SCRIPTS = {
    "rush": "The rush: all buyers want one seat after the other",
    "sale": "The sale: map, hold and confirm in the big hall",
    "browse": "Browsing: the map of the big hall",
    "login": "Logging in. Measured only as built",
}

# What is different in the series. The method and the rules are in the log.
SERIES = {
    "connections": {
        "folder": "results/load",
        "title": "the number of database connections (docs/decisions.md, 24 and 25)",
        "versions": [
            "A as built: 5 connections are kept, up to 10 extra ones are thrown away",
            "after use. B: 15 are kept, no extra ones.",
        ],
        "order": "A, B in round 1, B, A in round 2, A, B in round 3.",
        "pairs": ["AB"],
    },
    "seat_map": {
        "folder": "results/seat_map",
        "title": "a copy of the seat map (docs/decisions.md, 28)",
        "versions": [
            "A: the map is made anew for every request. R: a copy in Redis, for one",
            "second. M: a copy in the memory of the service, for one second.",
        ],
        "order": "A, R, M in round 1, R, M, A in round 2, M, A, R in round 3.",
        "pairs": ["AR", "AM", "MR"],
    },
    "limits": {
        "folder": "results/limits",
        "title": "the limits, and Redis that goes away (docs/decisions.md, 30 and 31)",
        "versions": [
            "G0: no greedy client. G1: with it, without limits. G2: with it, with limits.",
            "O: without limits. H: limits so high that nobody is refused.",
            "S: like H, and Redis is stopped in the middle. P: it is paused, so it hangs.",
        ],
        "order": "G0, G1, G2, then G1, G2, G0, then G2, G0, G1. O, H, then H, O, then O, H. S, P.",
        "pairs": [],
    },
    "stages": {
        "folder": "results/stages",
        "title": "the price of what came after stage 4 (docs/decisions.md, 70)",
        "versions": [
            "old: the service of commit 7ac2c8a, the end of stage 4.",
            "new: the service of commit c72efca, live since 31 December 2026.",
            "Both with limits so high that nobody is refused.",
        ],
        "order": "old, new in round 1, new, old in round 2, old, new in round 3.",
        "pairs": [("old", "new")],
    },
    "one_seat": {
        "folder": "results/one_seat",
        "title": "buying one seat with version 2.0 (docs/decisions.md, 88 and 91)",
        "versions": [
            "before: the service of commit c72efca, version 1.0, with single holds.",
            "now: the service of commit 42dc292, version 2.0, with single holds.",
            "order: the same service, and every hold is an order with one seat.",
            "All with limits so high that nobody is refused.",
        ],
        "order": "before, now, order, then now, order, before, then order, before, now.",
        "pairs": [("before", "now"), ("now", "order")],
    },
}
APART = 110  # the faster middle run has at least 110 percent of the slower one
MUCH = 25  # percent fewer in all three rounds: then the reason is looked for (entry 88)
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


def much_slower(a_runs: list[dict], b_runs: list[dict]) -> bool:
    """Has B more than 25 percent fewer requests per second in all three rounds?"""
    b_of_round = {run["round"]: run["requests_per_second"] for run in b_runs}
    most = (100 - MUCH) / 100
    return all(b_of_round[a["round"]] < a["requests_per_second"] * most for a in a_runs)


def decide(runs: list[dict]) -> str:
    """Which seat map stays: "A", "R" or "M". The rule is in entry 28 of the log."""

    def clearly_faster(script: str, version: str, than: str) -> bool:
        found = {
            name: [run for run in runs if (run["script"], run["version"]) == (script, name)]
            for name in (version, than)
        }
        return compare(found[than], found[version]) == "faster"

    if not any(clearly_faster("browse", version, than="A") for version in "RM"):
        return "A"
    if any(clearly_faster(script, "R", than="M") for script in ("sale", "browse")):
        return "R"
    return "M"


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


def copies_lines(runs: list[dict]) -> list[str]:
    """Only for the seat map: how many of the maps were no copy, and how busy Redis was."""
    lines = []
    for run in runs:
        if "copies" in run and "map" in run["kinds"]:
            maps = run["kinds"]["map"]["requests"]
            lines.append(
                f"  {run['version']}, round {run['round']}: {maps - run['copies']} of {maps} maps "
                f"were made anew, Redis used {run['processors_used']['redis']:.2f} processors"
            )
    return ["", *lines] if lines else []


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


def script_part(title: str, runs: list[dict], pairs: list[str]) -> list[str]:
    lines = ["", title, "", HEAD, *map(run_line, runs), *together_line(runs)]
    lines += [*copies_lines(runs), *problems(runs)]
    names = (*"ABRMOH", "old", "new", "before", "now", "order")
    by_version = {name: [run for run in runs if run["version"] == name] for name in names}
    by_version = {name: found for name, found in by_version.items() if found}
    if any(len(found) != 3 for found in by_version.values()):
        return [*lines, "", "Not all three runs are there, so there is no middle run."]

    middles = {name: middle(found) for name, found in by_version.items()}
    names = ", ".join(f"{name} round {run['round']}" for name, run in middles.items())
    lines += ["", f"The middle run ({names}):"]
    for run in middles.values():
        lines += kind_lines(run)
    if len(by_version) == 1:
        return lines
    if any(run["not_valid_because"] for run in runs):
        return [*lines, "The rule says nothing, because a run is not valid."]
    for first, second in pairs:
        a, b = (middles[name]["requests_per_second"] for name in (first, second))
        difference = (b / a - 1) * 100
        lines.append(
            f"The middle runs: {first} {a:.1f}, {second} {b:.1f} requests per second "
            f"({difference:+.1f} percent). The rule says about {second}: "
            f"{compare(by_version[first], by_version[second])}."
        )
    return lines


def report(name: str, runs: list[dict]) -> list[str]:
    series = SERIES[name]
    first = runs[0]
    dates = sorted(run["date"] for run in runs)
    software = ", ".join(f"{name} {number}" for name, number in first["software"].items())
    low_power = ", ".join(sorted({run["low_power_mode"] for run in runs}))
    commits = ", ".join(sorted({run["commit"] for run in runs}))
    lines = [
        f"The load runs: {series['title']}",
        "",
        f"Date:      {dates[0]} to {dates[-1]}",
        f"Commit:    {commits}",
        f"Machine:   {first['machine']}. Docker has {first['processors_in_docker']} processors.",
        "           The buyers, the service and Postgres run on this one machine.",
        f"           Low Power Mode: {low_power}.",
        f"Software:  {software}",
        f"Versions:  {series['versions'][0]}",
        *(f"           {line}" for line in series["versions"][1:]),
        "Busy:      how many processors a container used on average. 1.00 is one whole processor.",
        "Others:    how many processors the other programs of the Mac used during the run, without",
        "           Docker. Waited: how often the script found them too busy before the run.",
        f"Order:     {series['order']}",
        "Times:     many buyers ask at the same time and wait in line. So the waiting time grows",
        "           with the number of buyers. It is not the time that one request needs alone.",
        f"Runs:      one file for each in {series['folder']}/, "
        "also with the checking script's counts.",
    ]
    if name == "limits":
        return lines + limits_parts(runs)
    for script, title in SCRIPTS.items():
        found = [run for run in runs if run["script"] == script]
        if found:
            found.sort(key=lambda run: (run["round"], run["version"]))
            lines += script_part(title, found, series["pairs"])
        whole = len(found) == 9 and not any(run["not_valid_because"] for run in found)
        if name == "one_seat" and whole:
            now, order = (
                [run for run in found if run["version"] == version] for version in ("now", "order")
            )
            word = "YES, so the reason is looked for" if much_slower(now, order) else "no"
            lines.append(f"Is order more than {MUCH} percent slower in all three rounds? {word}.")
    if name == "seat_map" and len(runs) == 18 and not any(run["not_valid_because"] for run in runs):
        lines += ["", f"By the rule of entry 28 this version stays: {decide(runs)}"]
    return lines


def limits_parts(runs: list[dict]) -> list[str]:
    runs = sorted(runs, key=lambda run: (run["round"], run["version"]))
    by_script = {name: [run for run in runs if run["script"] == name] for name in SCRIPTS}
    greedy = [run for run in runs if run["script"] == "greedy"]
    lines = [*greedy_part(greedy), *problems(greedy)] if greedy else []
    if rushes := by_script["rush"]:
        lines += script_part(SCRIPTS["rush"], rushes, [])
        if len(rushes) == 6:
            without, with_limits = (
                middle([run for run in rushes if run["version"] == version]) for version in "OH"
            )
            lines.append(price_line(without, with_limits))
    if sales := by_script["sale"]:
        lines += [*drill_part(sales), *problems(sales)]
    return lines


def read_runs(name: str) -> list[dict]:
    files = sorted(Path(SERIES[name]["folder"]).glob("*.json"))
    return [json.loads(path.read_text()) for path in files]


if __name__ == "__main__":
    print("\n".join(report(sys.argv[1], read_runs(sys.argv[1]))))
