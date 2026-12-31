"""The numbers in the README are those of the result files, which scripts have written."""

import re
from pathlib import Path

import pytest

from app.seed import RUSH_BUYERS
from load.recorded import recorded
from load.table import BEGIN, END, put_into, speed_row, table, times_as_many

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


def test_the_table_of_the_load_runs_is_made_from_their_files():
    text = Path("README.md").read_text()
    assert put_into(text, table()) == text


def test_the_table_is_put_between_its_marks():
    old = f"before\n{BEGIN}\nold\n{END}\nafter\n"
    assert put_into(old, f"{BEGIN}\nnew\n{END}") == old.replace("old", "new")
    with pytest.raises(ValueError, match="two marks"):
        put_into("no marks", "new")


@pytest.mark.parametrize(
    ("before", "after", "price", "words"),
    [
        (100, 825.9, False, "8.2 times as many"),  # rounded down
        (100, 109, False, "no clear difference (9.0 percent more)"),
        (100, 92.2, False, "no clear difference (7.8 percent fewer)"),
        (100, 80, False, "slower: 20.0 percent fewer"),
        (100, 89.5, True, "the price: 10.5 percent fewer"),
    ],
)
def test_what_a_row_says_in_words(before, after, price, words):
    a, b = (
        [{"round": n, "requests_per_second": speed, "not_valid_because": []} for n in (1, 2, 3)]
        for speed in (before, after)
    )
    assert speed_row("x", "y", a, b, price).endswith(f"| {words} |")


def test_times_are_rounded_down():
    assert times_as_many(1.99, 1) == "1.9 times"


def test_the_live_check():
    number = r"(\d+) requests   middle +([\d.]+) ms   slowest +([\d.]+) ms"
    for name, kind in (("Seat map", "map"), ("Hold", "hold"), ("Confirm", "confirm")):
        [(requests, middle, slowest)] = result("live_check.txt", rf"^  {kind} +{number}")
        assert f"| {name} | {requests} | {middle} ms | {slowest} ms |" in README

    (booked, planned), errors, before, after, first_try, slowest = result(
        "live_check.txt",
        r"^Bookings: +(\d+) of (\d+)",
        r"^Errors: +(\d+)",
        rf"^  before +{number}",
        rf"^  after +{number}",
        r"^  Got in at the first try: +(\d+)",
        r"^  Slowest first answer: +([\d.]+) s",
    )
    assert f"They booked {booked} of {planned} seats, with {errors} errors." in README
    assert f"took {before[1]} ms before and {after[1]} ms after" in README
    assert f"{first_try} got in at the first try, and the slowest one waited {slowest} s" in README


def test_only_the_live_check_knows_the_live_service():
    files = [path for folder in ("load", "race") for path in Path(folder).glob("*.*")]
    assert [str(path) for path in files if "onrender" in path.read_text()] == ["load/live_check.py"]


def test_the_commit_that_did_not_go_live():
    [red] = result("deploys.txt", r"CI     \w+  red: (.+)$")
    [(times, minutes)] = result("deploys.txt", r"was asked (\d+) times, over ([\d.]+) minutes")
    [named] = result("deploys.txt", r"In the whole file (\d+) answers name this commit")
    assert f"CI was red with {red}." in README
    assert f"In the next {minutes} minutes the live service was asked {times} times" in README
    assert f"and {named} answers named this one." in README


OLD, NEW = "a program inside", "a request from outside"


@pytest.mark.parametrize(
    ("file", "health", "buyers"),
    [
        ("rush_50.txt", OLD, 50),
        ("rush_40.txt", OLD, 40),
        ("rush_30.txt", OLD, 30),
        ("rush_50_outside.txt", NEW, 50),
    ],
)
def test_the_trials_of_the_rush(file, health, buyers):
    slowest = r"([\d.]+)  \(rule: at most \d\)"
    rush, seat_map, verdict = result(
        file, rf"^slowest rush +{slowest}", rf"^slowest map +{slowest}", r"^(GOOD|NOT GOOD):"
    )
    word = "kept" if verdict == "GOOD" else "broken"
    assert f"| {health} | {buyers} | {rush} s | {seat_map} s | {word} |" in README
    # In every round exactly one winner, and nobody without an answer.
    rounds = Path("results", file).read_text()
    good = rf"^ +\d+ +(?:[\d:]+ +)?{buyers} +1 +0 "
    assert len(re.findall(good, rounds, re.MULTILINE)) == 20
    if health == NEW:
        assert (len(RUSH_BUYERS) == buyers) == (word == "kept")


def test_the_recorded_rush_of_the_page_is_the_one_of_the_trial():
    page = Path("web/src/recorded.json").read_text()
    assert page == recorded(f"results/rush_{len(RUSH_BUYERS)}_outside.txt")


def test_the_three_rushes_on_the_live_service():
    text = Path("results/rush_live.txt").read_text()
    row = r"^(\d) +50 +1 +0 +([\d.]+) +([\d.]+) +([\d.]+) +\d +([\d.]+)$"
    rows = re.findall(row, text, re.MULTILINE)
    assert [number for number, *_ in rows] == ["1", "2", "3"]  # each with one winner, none silent
    assert "Rush 1 is the first one after a start" in text
    assert "GOOD: every rush is right." in text
    for number, winner, last, whole, slowest_map in rows:
        name = f"{number}, the first after a start" if number == "1" else number
        assert f"| {name} | {winner} ms | {last} ms | {whole} s | {slowest_map} s |" in README


def test_the_part_that_the_page_links_to_is_there():
    # web/src/links.ts has the address of this heading.
    lines = Path("README.md").read_text().splitlines()
    assert lines.count("## One seat, one winner") == 1
