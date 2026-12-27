"""The numbers in the README are those of the result files, which scripts have written."""

import re
from pathlib import Path

import pytest

README = " ".join(Path("README.md").read_text().split())


def result(file, *patterns):
    """What stands in the file at each pattern. Every pattern has to be there exactly once."""
    text = Path("results", file).read_text()
    found = [re.findall(pattern, text, re.MULTILINE) for pattern in patterns]
    assert [len(places) for places in found] == [1] * len(patterns), file
    return [places[0] for places in found]


def part(file, begin, end):
    """The summary of one fix or of one kind of run."""
    [text] = result(file, rf"(?s)^({begin}.*?)(?=^{end}|^$)")

    def value(name):
        [line] = re.findall(rf"^  {name}: +(.*)$", text, re.MULTILINE)
        return line

    return text, value


def test_simple_hold():
    [wrong, races] = result(
        "race_simple.txt", r"^Races with more than one winner: +(\d+) of (\d+)"
    )[0]

    assert f"In {wrong} of {races} races, more than one buyer was told" in README


@pytest.mark.parametrize(
    ("fix", "end", "name"),
    [("Fix A$", "Fix B", "A: lock the row, then decide"), ("Fix B$", "$", "B: one `UPDATE`")],
)
def test_fixes(fix, end, name):
    _, value = part("race_fixes.txt", fix, end)
    milliseconds = re.match(r"middle ([\d.]+) ms", value("Time of a race"))[1]

    assert f"| {name} | {value('Correct races')} | {milliseconds} ms |" in README


@pytest.mark.parametrize(("kind", "end"), [("One seat:", "Full hall"), ("Full hall:", "$")])
def test_big_runs(kind, end):
    text, value = part("big_runs.txt", kind, end)
    buyers, seats, runs = re.search(r"(\d+) buyers, (\d+) seat\(s\), (\d+) runs", text).groups()
    bookings, different = re.match(r"(\d+), of (\d+)", value("Bookings in table")).groups()

    assert (
        f"| {buyers} | {seats} | {runs} | {value('Correct runs')} | {value('Requests')} "
        f"| {bookings} | {different} | {value('Errors')} |"
    ) in README
