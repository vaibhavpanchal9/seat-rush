"""The numbers in the README and in docs/ are those of the result files, written by scripts."""

import re
from pathlib import Path

import pytest

from app.errors import ERRORS
from app.limits import LIMITS
from app.orders import MOST_SEATS
from app.seed import RUSH_BUYERS
from load.recorded import recorded
from load.report import read_runs
from load.table import BEGIN, END, put_into, speed_row, table, times_as_many


def words(file):
    return " ".join(Path(file).read_text().split())


README = words("README.md")
API, LOAD, TESTING = (words(f"docs/{name}.md") for name in ("api", "load", "testing"))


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
    assert f"in {wrong} of {races} races, more than one buyer was told" in TESTING


@pytest.mark.parametrize(
    ("fix", "end", "name"),
    [("Fix A$", "Fix B", "A: lock the row, then decide"), ("Fix B$", "$", "B: one `UPDATE`")],
)
def test_fixes(fix, end, name):
    _, value = part("race_fixes.txt", fix, end)
    milliseconds = re.match(r"middle ([\d.]+) ms", value("Time of a race"))[1]

    assert f"| {name} | {value('Correct races')} | {milliseconds} ms |" in TESTING


@pytest.mark.parametrize(
    "way",
    [
        "1: each seat in a transaction of its own",
        "2: one transaction, in the order of the request",
        "3: one transaction, the smallest number first",
    ],
)
def test_the_ways_to_hold_several_seats(way):
    _, value = part("race_orders.txt", rf"Way {way}(?: \(the service\))?$", "$")
    only_a_part = value("Races in which a buyer had only a part")

    cells = (way, value("Right races"), only_a_part, value("Races with an error"))
    assert f"| {' | '.join(cells)} |" in TESTING


def test_the_crowd_that_wants_several_seats():
    _, value = part("race_orders.txt", "Way 3 with the crowd$", "$")
    three = re.match(r"fewest (\d), most (\d)", value("Buyers with three seats in one race"))

    assert f"only with way 3. {value('Right races')} races were right" in TESTING
    assert f"in each of them {three[1]} or {three[2]} buyers got all their seats" in TESTING


@pytest.mark.parametrize(("kind", "end"), [("One seat:", "Full hall"), ("Full hall:", "$")])
def test_big_runs(kind, end):
    text, value = part("big_runs.txt", kind, end)
    buyers, seats, runs = re.search(r"(\d+) buyers, (\d+) seat\(s\), (\d+) runs", text).groups()
    bookings, different = re.match(r"(\d+), of (\d+)", value("Bookings in table")).groups()

    assert (
        f"| {buyers} | {seats} | {runs} | {value('Correct runs')} | {value('Requests')} "
        f"| {bookings} | {different} | {value('Errors')} |"
    ) in TESTING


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
        (100, 200, False, "2.0 times as many"),
        (100, 199.9, False, "faster: 99.9 percent more"),
        (655.8, 763.4, False, "faster: 16.4 percent more"),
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
        assert f"| {name} | {requests} | {middle} ms | {slowest} ms |" in LOAD

    (booked, planned), errors, before, after, first_try, slowest = result(
        "live_check.txt",
        r"^Bookings: +(\d+) of (\d+)",
        r"^Errors: +(\d+)",
        rf"^  before +{number}",
        rf"^  after +{number}",
        r"^  Got in at the first try: +(\d+)",
        r"^  Slowest first answer: +([\d.]+) s",
    )
    assert f"They booked {booked} of {planned} seats, with {errors} errors." in LOAD
    assert f"took {before[1]} ms before and {after[1]} ms after" in LOAD
    assert f"{first_try} got in at the first try, and the slowest one waited {slowest} s" in LOAD


def test_only_the_live_check_knows_the_live_service():
    files = [path for folder in ("load", "race") for path in Path(folder).glob("*.*")]
    assert [str(path) for path in files if "onrender" in path.read_text()] == ["load/live_check.py"]


def test_the_commit_that_did_not_go_live():
    [red] = result("deploys.txt", r"CI     \w+  red: (.+)$")
    [(times, minutes)] = result("deploys.txt", r"was asked (\d+) times, over ([\d.]+) minutes")
    [named] = result("deploys.txt", r"In the whole file (\d+) answers name this commit")
    assert f"CI was red with {red}." in TESTING
    assert f"In the next {minutes} minutes the live service was asked {times} times" in TESTING
    assert f"and {named} answers named this one." in TESTING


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
    assert f"| {health} | {buyers} | {rush} s | {seat_map} s | {word} |" in LOAD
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
        assert f"| {name} | {winner} ms | {last} ms | {whole} s | {slowest_map} s |" in LOAD


def test_the_part_that_the_page_links_to_is_there():
    # web/src/links.ts has the address of this heading.
    lines = Path("README.md").read_text().splitlines()
    assert lines.count("## One seat, one winner") == 1


# --- The README alone -----------------------------------------------------------------------------


def test_the_readme_can_be_read_in_five_minutes():
    lines = Path("README.md").read_text().splitlines()
    without_tables = [line for line in lines if not line.startswith("|")]
    assert len(" ".join(without_tables).split()) <= 1600
    assert len(lines) <= 215  # 211, and 4 for the second picture (entries 90 and 93)


def claim(number):
    [row] = re.findall(rf"^\| {number} \| .*$", Path("README.md").read_text(), re.MULTILINE)
    return row


def test_the_numbers_of_the_claims():
    runs = [
        run
        for name in ("connections", "seat_map", "limits", "stages", "one_seat")
        for run in read_runs(name)
    ]
    bookings = sum(run["bookings"] for run in runs)
    twice = sum(run["check"]["a seat sold twice"] for run in runs)
    says = f"| {bookings:,} bookings in {len(runs)} load runs, {twice} seats sold twice |"
    assert says in claim(1)

    _, fix = part("race_fixes.txt", "Fix B$", "$")
    _, big = part("big_runs.txt", "One seat:", "Full hall")
    races, over_http = fix("Correct races"), big("Correct runs")
    assert f"| 200 buyers: {races} races, and {over_http} runs through the real" in claim(2)

    rows = [line for line in table().splitlines() if line.startswith("|") and "per second" in line]
    more = [float(n) for row in rows for n in re.findall(r"([\d.]+) times as many", row)]
    fewer = [
        float(n)
        for row in rows
        for n in re.findall(r"(?:price|slower): ([\d.]+) percent fewer", row)
    ]
    says = f"| from {max(more)} times as many requests to {max(fewer)} percent fewer |"
    assert says in claim(4)

    [stopped] = [run for run in runs if run["version"] == "S"]
    booked, planned = stopped["bookings"], stopped["planned_bookings"]
    wrong = stopped["wrong_answers"]
    assert f"sale: {booked:,} of {planned:,} bookings, {wrong} errors |" in claim(5)

    [(times, minutes)] = result("deploys.txt", r"was asked (\d+) times, over ([\d.]+) minutes")
    [named] = result("deploys.txt", r"In the whole file (\d+) answers name this commit")
    assert f"asked {times} times in {minutes} minutes, {named} answers named it |" in claim(6)


def test_several_seats_in_the_readme():
    names = (
        "1: each seat in a transaction of its own",
        "2: one transaction, in the order of the request",
        r"3: one transaction, the smallest number first \(the service\)",
    )
    ways = [part("race_orders.txt", f"Way {name}$", "$")[1] for name in names]
    alone, as_asked, smallest_first = [way("Right races") for way in ways]
    assert alone == as_asked == "0 of 100"
    says = f"two ends: {smallest_first} races right. Two simpler ways: {alone} each |"
    assert says in claim(7)
    assert f"{smallest_first} races were right ([race_orders.txt]" in README

    only_a_part = ways[0]("Races in which a buyer had only a part")
    assert f"for each seat, both got only a part in {only_a_part} of 100 races." in README
    errors = ways[1]("Races with an error")
    assert f"each waited for the other in {errors} of 100 races." in README


def test_the_readme_names_the_right_limit_and_the_right_test():
    assert f"up to {MOST_SEATS} seats in one order, all of them or none." in README
    assert f"has at most {MOST_SEATS} seats, all of one evening" in README
    assert "`test_the_smallest_number_is_locked_first` in [tests/test_orders.py]" in claim(7)
    assert (
        "def test_the_smallest_number_is_locked_first(" in Path("tests/test_orders.py").read_text()
    )


def test_the_rush_in_the_readme():
    slowest = r"([\d.]+)  \(rule"
    trial = result("rush_50_outside.txt", rf"^slowest rush +{slowest}", rf"^slowest map +{slowest}")
    assert f"a tenth of a processor | 20 | {trial[0]} s | {trial[1]} s |" in README

    live = Path("results/rush_live.txt").read_text()
    row = r"^\d +50 +1 +0 +[\d.]+ +[\d.]+ +([\d.]+) +\d +([\d.]+)$"
    rows = re.findall(row, live, re.MULTILINE)
    whole, seat_map = (max(column, key=float) for column in zip(*rows, strict=True))
    assert f"to the answer | {len(rows)} | {whole} s | {seat_map} s |" in README
    assert rows[0][0] == whole  # "the slowest live one was the first after a start"


def test_the_tools_are_named_at_the_top():
    software = read_runs("stages")[0]["software"]
    python = ".".join(software["Python"].split(".")[:2])
    postgres = software["Postgres"].split(".")[0]
    assert (
        f"Built with Python {python}, FastAPI, PostgreSQL {postgres}, Redis, React, TypeScript, "
        "Docker, GitHub Actions. **Try it:"
    ) in README


def test_the_table_begins_with_the_biggest_effect():
    rows = [line.split(" | ") for line in table().splitlines() if line.startswith("| ")][1:]
    changes = list(dict.fromkeys(row[0].removeprefix("| ") for row in rows))
    assert changes == [
        "A copy of the seat map for one second",
        "Limits",
        "The log, the time limits and all later parts",
        "Version 2.0, for a single hold by the older address",
        "An order with one seat, and not a single hold",
        "15 kept database connections, not 5 and up to 10 extra",
    ]
    assert "77.8 times" in rows[0][-1]


def test_the_readme_says_how_a_change_of_the_settings_goes_live():
    assert "Until 31 December 2026 a change of it was deployed at once and did not wait" in README
    assert "such a change needs green CI and then a click by hand. Nobody has tried" in README


# --- docs/api.md and docs/load.md -----------------------------------------------------------------


def test_every_error_is_in_the_list():
    text = Path("docs/api.md").read_text()
    rows = re.findall(r"^\| `(\w+)` \| (\d+) \| (.*) \|$", text, re.MULTILINE)
    assert rows == [(code, str(status), words) for code, (status, words) in ERRORS.items()]


def test_the_limits_are_those_of_the_service():
    names = {
        "Signing up": ("", "signup address"),
        "Logging in": ("login name", "login address"),
        "Holding": ("hold buyer", "hold address"),
        "Confirming": ("confirm buyer", "confirm address"),
        "Letting go": ("let go buyer", "let go address"),
        "Starting a rush": ("", "rush address"),
        "Reading": ("", "read address"),
    }
    assert {name for pair in names.values() for name in pair if name} == set(LIMITS)
    for what, (one, address) in names.items():
        minutes = LIMITS[address].seconds // 60
        assert not one or LIMITS[one].seconds == LIMITS[address].seconds
        cell = f" {LIMITS[one].most} " if one else " "
        time = f"{minutes} minute{'s' if minutes > 1 else ''}"
        assert f"| {what} |{cell}| {LIMITS[address].most} | {time} |" in API


def test_the_number_of_runs_of_each_series():
    for name, folder in [
        ("connections", "load"),
        ("seat_map", "seat_map"),
        ("limits", "limits"),
        ("stages", "stages"),
        ("one_seat", "one_seat"),
    ]:
        assert re.search(rf"\| {len(read_runs(name))} \|[^|]*\| \[results/{folder}\]", LOAD)
    busy = [run for run in read_runs("stages") if run["other_programs_used"] > 0.5]
    assert len(busy) == 4
    assert "In four of the 18 runs the other programs used" in LOAD
    [loud] = [run for run in read_runs("one_seat") if run["other_programs_used"] > 0.5]
    assert (loud["script"], loud["round"], loud["version"]) == ("rush", 1, "order")
    assert f"round 1 the other programs used {loud['other_programs_used']:.2f} processors" in LOAD
    drill = [run for run in read_runs("limits") if run["version"] in ("S", "P")]
    assert [(run["bookings"], run["wrong_answers"]) for run in drill] == [(2500, 0)] * 2
    assert "Both times all 2,500 bookings were there, with 0 errors" in LOAD
