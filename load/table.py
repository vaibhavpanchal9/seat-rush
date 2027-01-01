"""Makes the table of the README from the files of the load runs, and writes it between two marks.

    docker compose run --rm --no-deps -v ./README.md:/srv/README.md race python -m load.table

A test makes it again and compares it letter by letter. Every row has the middle runs of two
versions that ran in turns.
"""

import textwrap
from math import floor
from pathlib import Path

from load.report import compare, middle, read_runs
from load.report_limits import hold_time, middle_by_hold

BEGIN = "<!-- Made by load/table.py. Do not change it by hand. -->"
END = "<!-- The end of what load/table.py makes. -->"
SPEED = "requests_per_second"


def times_as_many(more: float, fewer: float) -> str:
    """Rounded down, so never in our favour."""
    return f"{floor(more / fewer * 10) / 10:.1f} times"


def percent(before: float, after: float) -> str:
    change = (after / before - 1) * 100
    return f"{abs(change):.1f} percent {'more' if change > 0 else 'fewer'}"


def pair(runs: list[dict], script: str, first: str, second: str) -> tuple[list, list]:
    found = [run for run in runs if run["script"] == script]
    return tuple([run for run in found if run["version"] == name] for name in (first, second))


def speed_row(change: str, test: str, before: list[dict], after: list[dict], price=False) -> str:
    a, b = middle(before)[SPEED], middle(after)[SPEED]
    says = compare(before, after)  # the rule of entry 24
    if price:
        words = f"the price: {percent(a, b)}"
    elif says == "no clear difference":
        words = f"{says} ({percent(a, b)})"
    elif says == "faster" and b < 2 * a:  # "1.1 times" would hide too much
        words = f"faster: {percent(a, b)}"
    elif says == "faster":
        words = f"{times_as_many(b, a)} as many"
    else:
        words = f"slower: {percent(a, b)}"
    return f"| {change} | {test} | {a:,.1f} per second | {b:,.1f} per second | {words} |"


def greedy_row(limits: list[dict]) -> str:
    greedy = [run for run in limits if run["script"] == "greedy"]
    alone, before, after = (hold_time(middle_by_hold(greedy, name)) for name in ("G0", "G1", "G2"))
    words = (
        f"without limits {times_as_many(before, after)} as long. "
        f"Without the greedy client it is {alone:.1f} ms"
    )
    return (
        "| Limits | One normal hold beside a greedy client, middle time "
        f"| {before:.1f} ms | {after:.1f} ms | {words} |"
    )


def table() -> str:
    series = map(read_runs, ("connections", "seat_map", "limits", "stages", "one_seat"))
    connections, seat_map, limits, stages, one_seat = series
    everything = connections + seat_map + limits + stages + one_seat
    pool = "15 kept database connections, not 5 and up to 10 extra"
    copy = "A copy of the seat map for one second"
    later = "The log, the time limits and all later parts"
    version_2 = "Version 2.0, for a single hold by the older address"
    order = "An order with one seat, and not a single hold"
    rows = [  # the biggest effect first
        speed_row(copy, "Browsing", *pair(seat_map, "browse", "A", "M")),
        speed_row(copy, "The sale", *pair(seat_map, "sale", "A", "M")),
        greedy_row(limits),
        speed_row("Limits", "The rush", *pair(limits, "rush", "O", "H"), price=True),
        speed_row(later, "The rush", *pair(stages, "rush", "old", "new")),
        speed_row(later, "The sale", *pair(stages, "sale", "old", "new")),
        speed_row(later, "Browsing", *pair(stages, "browse", "old", "new")),
        *(
            speed_row(change, test, *pair(one_seat, script, *versions))
            for change, versions in ((version_2, ("before", "now")), (order, ("now", "order")))
            for test, script in (("The rush", "rush"), ("The sale", "sale"))
        ),
        speed_row(pool, "The rush", *pair(connections, "rush", "A", "B")),
        speed_row(pool, "The sale", *pair(connections, "sale", "A", "B")),
        speed_row(pool, "Browsing", *pair(connections, "browse", "A", "B")),
    ]
    requests = sum(run["requests"] for run in everything)
    bookings = sum(run["bookings"] for run in everything)
    wrong = sum(run["wrong_answers"] for run in everything)
    twice = sum(run["check"]["a seat sold twice"] for run in everything)
    others = sum(sum(run["check"].values()) for run in everything) - twice
    if wrong or twice or others or any(run["not_valid_because"] for run in everything):
        raise ValueError("a run has an error, and the sentence below would be wrong")
    total = (
        f"All {len(everything)} load runs together had {requests:,} requests and {bookings:,} "
        "bookings, with no wrong answer and no seat sold twice."
    )
    head = "| The change | The test | Before | After | In words |\n|---|---|---|---|---|"
    return "\n".join([BEGIN, "", head, *rows, "", *textwrap.wrap(total, 100), "", END])


def put_into(text: str, new: str) -> str:
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise ValueError("the two marks must be in the README, each of them once")
    before, rest = text.split(BEGIN)
    return before + new + rest.split(END)[1]


if __name__ == "__main__":
    readme = Path("README.md")
    readme.write_text(put_into(readme.read_text(), table()))
