"""The load runs: the reset, the settings, the numbers of a run, and the rule for A and B."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select

from app.db import engine
from app.limits import LIMITS
from app.tables import bookings, buyers, holds, idempotency_keys, seats, shows
from load.collect import WORK, booked_as_order, busy, collect, planned, what_is_wrong
from load.report import LIMIT, compare, copies_lines, decide, middle, much_slower, read_runs, report
from load.report_limits import drill_part, greedy_part, limits_work, price_line
from load.reset import reset
from tests.database import add_booking, add_buyer, add_hold, add_order, add_show

# --- The reset ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "address",
    [
        "postgresql://owner:secret@cloud.invalid/neondb?sslmode=require",
        "postgresql://seatrush@cloud.invalid:5432/seatrush_test",
        "postgresql://seatrush@postgres:5432/seatrush_test?host=cloud.invalid",  # this host wins
        "postgresql://seatrush@postgres:5432/seatrush",  # in Docker, but not for tests
    ],
)
def test_reset_refuses_every_other_database(address):
    with pytest.raises(SystemExit, match="Only the test database in Docker"):
        reset(create_engine(address))


def test_reset_gives_the_same_start_every_time():
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        buyer = add_buyer(connection, "from the last run")
        add_booking(connection, seat, add_hold(connection, seat, buyer), buyer)

    reset(engine)

    with engine.connect() as connection:

        def count(table, *where):
            return connection.scalar(select(func.count()).select_from(table).where(*where))

        assert [count(table) for table in (holds, bookings, idempotency_keys)] == [0, 0, 0]
        assert count(seats, seats.c.booked | seats.c.held_until.is_not(None)) == 0
        assert count(seats, seats.c.show_id == 1) == 5000
        assert count(shows) > 180  # the evenings of the small hall are there too
        names = connection.scalars(select(buyers.c.name).order_by(buyers.c.id)).all()
        assert names == [f"buyer-{n}" for n in range(1, 201)]


# --- The settings and the scripts -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("kept", "extra", "expected"),
    [(None, None, "15 0"), ("", "", "15 0"), ("5", "10", "5 10")],
)
def test_the_number_of_connections_is_a_setting(kept, extra, expected):
    settings = {"DB_CONNECTIONS_KEPT": kept, "DB_CONNECTIONS_EXTRA": extra}
    environment = {name: value for name, value in os.environ.items() if name not in settings}
    environment |= {name: value for name, value in settings.items() if value is not None}
    code = "from app.db import engine as e; print(e.pool.size(), e.pool._max_overflow)"
    shown = subprocess.run(
        [sys.executable, "-c", code], env=environment, capture_output=True, text=True, check=True
    )
    assert shown.stdout.strip() == expected


def test_the_scripts_know_only_the_service_in_docker():
    scripts = "".join(path.read_text() for path in Path("load").glob("*.js"))
    assert re.findall(r"https?://[^'\"`\s]+", scripts) == ["http://service:8000"]


def test_the_work_fits_the_hall_and_the_buyers():
    sale = WORK["sale"]
    assert sale["different"] < sale["buyers"] <= 200  # so some buyers meet at a seat
    assert sale["rounds"] * sale["different"] <= 2500  # at most half of the hall
    assert WORK["rush"]["buyers"] == 200
    greedy = WORK["greedy"]
    assert greedy["buyers"] * greedy["seats_each"] < greedy["first_seat"]  # they never meet
    assert greedy["first_seat"] + greedy["seats"] - 1 <= 5000
    # A normal buyer stays under every limit, and so do those behind the greedy client's address.
    assert greedy["seats_each"] < LIMITS["hold buyer"].most
    together = greedy["behind_the_same_address"] * greedy["seats_each"]
    first_moment = LIMITS["hold buyer"].most + greedy["connections"]
    assert together + first_moment < LIMITS["hold address"].most


# --- The numbers of one run -----------------------------------------------------------------------


def k6_line(**changed):
    hold = {"requests": 8, "answers": {"201": 2, "409": 6}}
    numbers = {"begin_ms": 1000, "end_ms": 3000, "wrong_answers": 0, "kinds": {"hold": hold}}
    return json.dumps({"k6": numbers | changed})


# The service uses 2 processors all the time, the others use nothing.
NOTHING = {"postgres": 1.0, "redis": 1.0, "k6": 0.5}
SAMPLES = [{"ms": ms, "service": ms / 500} | NOTHING for ms in range(0, 4001, 100)]
WATCH = json.dumps({"watch": {"connections": 7, "samples": SAMPLES}})


def test_the_time_is_from_the_first_request_to_the_last_answer():
    run = collect({"script": "rush"}, [k6_line(), "ready", WATCH])

    assert (run["requests"], run["seconds"], run["requests_per_second"]) == (8, 2.0, 4.0)
    assert run["new_connections"] == 7
    assert run["processors_used"] == {
        "service": pytest.approx(2),
        "postgres": 0,
        "redis": 0,
        "k6": 0,
    }


def test_every_kind_of_error_is_counted():
    lines = ["LOAD-ERROR hold 503 1503", "LOAD-ERROR hold 0 1050", "LOAD-ERROR hold 503 1503"]
    run = collect({"script": "rush"}, [k6_line(wrong_answers=3), WATCH, *lines])

    assert run["errors"] == {
        "hold: answer 503, k6 error code 1503": 2,
        "hold: answer 0, k6 error code 1050": 1,
    }


def test_busy_between_two_samples():
    samples = [{"ms": 0, "k6": 0.0}, {"ms": 1000, "k6": 1.0}, {"ms": 2000, "k6": 4.0}]
    assert busy(samples, "k6", 500, 1500) == pytest.approx(2.0)  # half of 1 and half of 3


GOOD = {
    "script": "rush",
    "version": "A",
    "copies": 0,
    "redis_pauses": 0,
    "kinds": {"hold": {}},
    "together_percent": 50,
    "k6_exit_code": 0,
    "wrong_answers": 0,
    "errors": {},
    "requests": 100,
    "planned_requests": 100,
    "bookings": 5,
    "planned_bookings": 5,
    "check": {"a seat sold twice": 0},
}


def test_a_good_run_is_valid():
    assert what_is_wrong(GOOD) == []
    assert what_is_wrong(GOOD | {"planned_requests": None}) == []


@pytest.mark.parametrize(
    ("changed", "reason"),
    [
        ({"k6_exit_code": 99}, "k6 ended with 99"),
        ({"wrong_answers": 1, "errors": {"x": 1}}, "1 wrong answers"),
        ({"errors": {"x": 1}}, "not every wrong answer was written down"),
        ({"requests": 99}, "99 requests instead of 100"),
        ({"requests": 0, "planned_requests": None}, "no requests"),
        ({"bookings": 4}, "4 bookings instead of 5"),
        ({"check": {"a seat sold twice": 1}}, "the checking script is red"),
    ],
)
def test_a_run_that_is_not_valid(changed, reason):
    assert what_is_wrong(GOOD | changed) == [reason]


MAPS = {"script": "browse", "kinds": {"map": {}}}


@pytest.mark.parametrize(
    ("changed", "reason"),
    [
        ({"version": "A", "copies": 3}, "3 seat maps were copies, and version A has none"),
        ({"version": "R", "copies": 0}, "no seat map was a copy"),
        ({"version": "M", "copies": 0}, "no seat map was a copy"),
        (
            {"version": "R", "copies": 3, "redis_pauses": 1},
            "Redis failed, and 1 times nobody asked it for a while",
        ),
    ],
)
def test_a_run_that_did_not_measure_its_version_is_not_valid(changed, reason):
    assert what_is_wrong(GOOD | MAPS | changed) == [reason]
    assert what_is_wrong(GOOD | MAPS | {"version": "R", "copies": 3}) == []


@pytest.mark.parametrize("percent", [49.9, 12, None])
def test_a_rush_that_is_not_together_is_not_valid(percent):
    [reason] = what_is_wrong(GOOD | {"together_percent": percent})
    assert reason.startswith("the buyers were not together")
    assert what_is_wrong(GOOD | {"script": "sale", "together_percent": None}) == []


def test_the_planned_bookings_follow_from_the_list():
    rush, sale = WORK["rush"], WORK["sale"]
    # The same list as in load/sale.js, written down seat by seat.
    wanted = [
        turn * sale["different"] + buyer % sale["different"] + 1
        for turn in range(sale["rounds"])
        for buyer in range(sale["buyers"])
    ]
    bookings_of_sale = len(set(wanted))
    assert len(wanted) > bookings_of_sale  # with repeats
    assert planned("sale") == (bookings_of_sale, 2 * len(wanted) + bookings_of_sale)
    assert planned("rush") == (rush["seats"], (rush["buyers"] + 1) * rush["seats"])
    assert planned("browse") == planned("login") == (0, None)
    assert planned("greedy") == (20 * 8, None)


GREEDY = {"requests": 90, "answers": {"200": 20, "429": 70}}
NEVER_REFUSED = {"requests": 90, "answers": {"200": 90}}
BROKEN = {"how": "stopped", "after_bookings": 3}
ABOUT = {"redis_commands": 100, "redis_broken": None, "kinds": {"hold": {}}, "redis_pauses": 0}


@pytest.mark.parametrize(
    ("version", "good", "bad", "reason"),
    [
        ("G0", {}, {"kinds": {"greedy": GREEDY}}, "there was a greedy client"),
        ("G1", {"kinds": {"greedy": NEVER_REFUSED}}, {"kinds": {}}, "there was no greedy client"),
        ("G2", {"kinds": {"greedy": GREEDY}}, {"kinds": {}}, "there was no greedy client"),
        (
            "G1",
            {"kinds": {"greedy": NEVER_REFUSED}},
            {"kinds": {"greedy": GREEDY}},
            "the greedy client was refused, although there were no limits",
        ),
        (
            "G2",
            {"kinds": {"greedy": GREEDY}},
            {"kinds": {"greedy": NEVER_REFUSED}},
            "the greedy client was never refused",
        ),
        ("O", {}, {"redis_commands": 101}, "Redis was asked, although there were no limits"),
        ("H", {}, {"redis_commands": 99}, "Redis did not count every request"),
        (
            "S",
            {"redis_broken": BROKEN, "redis_pauses": 1},
            {"redis_broken": BROKEN | {"after_bookings": 5}, "redis_pauses": 1},
            "Redis did not go away in the middle of the run",
        ),
        (
            "P",
            {"redis_broken": BROKEN, "redis_pauses": 1},
            {"redis_broken": BROKEN},
            "the service did not notice that Redis was gone",
        ),
    ],
)
def test_a_run_about_the_limits_must_measure_its_version(version, good, bad, reason):
    run = GOOD | ABOUT | {"version": version}
    assert what_is_wrong(run | good) == []
    assert reason in what_is_wrong(run | bad)


def test_a_run_of_the_old_or_the_new_service_must_be_with_limits():
    kinds = {"hold": {"requests": 60}, "confirm": {"requests": 30}, "map": {"requests": 60}}
    for version in ("old", "new"):
        run = GOOD | {"version": version, "kinds": kinds, "copies": 5}
        assert what_is_wrong(run | {"redis_commands": 90}) == []
        [reason] = what_is_wrong(run | {"redis_commands": 89})
        assert reason == "Redis did not count every hold and confirmation"


@pytest.mark.parametrize(
    ("version", "as_order", "reason"),
    [
        ("before", 0, None),
        ("now", 0, None),
        ("order", 5, None),
        ("now", 5, "5 bookings as an order instead of 0"),
        ("order", 0, "0 bookings as an order instead of 5"),
        ("order", 4, "4 bookings as an order instead of 5"),
    ],
)
def test_a_run_with_one_seat_must_measure_its_way(version, as_order, reason):
    kinds = {"hold": {"requests": 60}, "confirm": {"requests": 30}}
    run = GOOD | {"version": version, "kinds": kinds, "booked_as_order": as_order}
    assert what_is_wrong(run | {"redis_commands": 90}) == ([reason] if reason else [])
    assert "Redis did not count every hold and confirmation" in what_is_wrong(
        run | {"redis_commands": 89}
    )


def test_what_was_booked_as_an_order_is_counted():
    with engine.begin() as connection:
        _, [alone, *together] = add_show(connection, seat_count=3)
        buyer = add_buyer(connection, "asha")
        add_booking(connection, alone, add_hold(connection, alone, buyer), buyer)
        assert booked_as_order(connection) == 0
        add_order(connection, together, buyer)
        for seat in together:
            hold = connection.scalar(select(seats.c.hold_id).where(seats.c.id == seat))
            add_booking(connection, seat, hold, buyer)
        assert booked_as_order(connection) == 2


# --- The rule -------------------------------------------------------------------------------------


def runs(*speeds, version="A", **changed):
    return [
        {"round": n, "version": version, "requests_per_second": speed, "not_valid_because": []}
        | changed
        for n, speed in enumerate(speeds, start=1)
    ]


def test_the_middle_run_is_one_whole_run():
    three = runs(300, 100, 200)
    assert middle(three) is three[2]


@pytest.mark.parametrize("speeds", [(100, 200), (100, 200, 300, 400)])
def test_the_middle_needs_three_runs(speeds):
    with pytest.raises(ValueError, match="three runs"):
        middle(runs(*speeds))


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ((100, 100, 100), (110, 110, 110), "faster"),  # exactly 10 percent
        ((100, 100, 100), (109, 109, 109), "no clear difference"),
        ((110, 110, 110), (100, 100, 100), "slower"),
        ((109, 109, 109), (100, 100, 100), "no clear difference"),
        ((100, 100, 200), (150, 150, 199), "no clear difference"),  # the third pair disagrees
        ((200, 100, 100), (199, 80, 80), "slower"),
        ((100, 100, 100), (150, 150, 100), "no clear difference"),  # the third pair is equal
    ],
)
def test_the_rule_for_a_and_b(a, b, expected):
    assert compare(runs(*a), runs(*b, version="B")) == expected


def test_a_run_that_is_not_valid_is_never_compared():
    with pytest.raises(ValueError, match="not valid"):
        compare(runs(1, 1, 1), runs(2, 2, 2, not_valid_because=["1 wrong answers"]))


def test_the_report_shows_every_run_and_every_problem():
    a_whole_run = {
        "script": "rush",
        "date": "2026-12-28 10:00 UTC",
        "commit": "abc1234",
        "machine": "a Mac",
        "low_power_mode": "off",
        "together_percent": 98.0,
        "processors_in_docker": 10,
        "software": {"k6": "2.4.0"},
        "requests": 10,
        "seconds": 1.0,
        "bookings": 1,
        "wrong_answers": 0,
        "errors": {},
        "new_connections": 3,
        "processors_used": {"service": 1.0, "postgres": 0.5, "k6": 0.1},
        "kinds": {},
        "other_programs_used": 0.2,
        "waited_for_a_quiet_mac": 0,
    }
    good = runs(100, 101, 102, **a_whole_run) + runs(120, 121, 122, version="B", **a_whole_run)
    text = "\n".join(report("connections", good))
    assert "A 101.0, B 121.0 requests per second (+19.8 percent)" in text
    assert "The rule says about B: faster." in text
    assert "Low Power Mode: off." in text
    assert "middle wave: A1 98, B1 98, A2 98, B2 98, A3 98, B3 98" in text

    assert "That is a lot" not in text

    good[0] |= {"other_programs_used": 0.51}
    good[4] |= {"not_valid_because": ["2 wrong answers"], "errors": {"hold: answer 503": 2}}
    text = "\n".join(report("connections", good))
    assert "A, round 1: the other programs used 0.51 processors during this run." in text
    assert "B, round 2: NOT VALID: 2 wrong answers" in text
    assert "B, round 2: 2 times hold: answer 503" in text
    assert "The rule says nothing, because a run is not valid." in text


def test_the_report_of_the_stages_compares_old_and_new():
    a_whole_run = {
        "script": "rush",
        "date": "2026-12-31 08:00 UTC",
        "commit": "abc1234",
        "machine": "a test",
        "low_power_mode": "off",
        "processors_in_docker": 2,
        "software": {"k6": "2.4.0"},
        "requests": 100,
        "seconds": 1.0,
        "bookings": 7,
        "wrong_answers": 0,
        "errors": {},
        "new_connections": 3,
        "processors_used": {"service": 1.0, "postgres": 0.5, "k6": 0.1},
        "kinds": {},
        "other_programs_used": 0.2,
        "waited_for_a_quiet_mac": 0,
    }
    old = runs(110, 111, 112, version="old", **a_whole_run)
    for speeds, says in [((90, 91, 92), "slower"), ((109, 110, 111), "no clear difference")]:
        text = "\n".join(report("stages", old + runs(*speeds, version="new", **a_whole_run)))
        assert f"The middle runs: old 111.0, new {speeds[1]}.0 requests per second" in text
        assert f"The rule says about new: {says}." in text


@pytest.mark.parametrize(
    ("order", "much"),
    [
        ((74.9, 74.9, 74.9), True),
        ((75, 75, 75), False),  # exactly 25 percent
        ((10, 10, 80), False),  # not in all three rounds
    ],
)
def test_when_an_order_is_so_slow_that_the_reason_is_looked_for(order, much):
    assert much_slower(runs(100, 100, 100), runs(*order, version="order")) is much


def test_the_report_of_the_connections_still_comes_from_its_21_files():
    old = Path("results/load_connections.txt").read_text()
    assert "\n".join(report("connections", read_runs("connections"))) + "\n" == old


def test_the_report_counts_the_new_maps_and_rounds_nothing():
    run = {
        "version": "M",
        "round": 1,
        "copies": 8513,
        "kinds": {"map": {"requests": 8516}},
        "processors_used": {"redis": 0.01},
    }
    assert copies_lines([run]) == [
        "",
        "  M, round 1: 3 of 8516 maps were made anew, Redis used 0.01 processors",
    ]


@pytest.mark.parametrize(
    ("browse", "sale", "stays"),
    [  # requests per second of A, R and M
        ((100, 109, 109), (100, 200, 200), "A"),  # not clearly faster in browsing
        ((100, 200, 200), (100, 100, 100), "M"),  # equal, and M has fewer parts
        ((100, 218, 200), (100, 109, 100), "M"),  # R is a little faster, but not clearly
        ((100, 220, 200), (100, 100, 100), "R"),
        ((100, 200, 200), (100, 110, 100), "R"),  # in one of the two is enough
        ((100, 200, 105), (100, 100, 100), "R"),
        ((100, 105, 200), (100, 100, 100), "M"),
    ],
)
def test_the_rule_for_the_seat_map(browse, sale, stays):
    found = []
    for script, speeds in (("browse", browse), ("sale", sale)):
        for version, speed in zip("ARM", speeds, strict=True):
            found += runs(speed, speed, speed, version=version, script=script)
    assert decide(found) == stays


def greedy_runs(g0, g1, g2, **changed):
    """Nine runs. The numbers are the middle times of a normal hold."""
    found = []
    for version, times in (("G0", g0), ("G1", g1), ("G2", g2)):
        for run, time in zip(runs(1, 2, 3, version=version, **changed), times, strict=True):
            hold = {"middle_ms": time, "slowest_5_percent_ms": time, "slowest_ms": time}
            found.append(
                run
                | {"kinds": {"hold": hold}, "seconds": 30.0, "redis_commands": 5}
                | {"wrong_answers": 0, "processors_used": {"service": 1.0}}
                | {"other_programs_used": 0.1}
            )
    return found


@pytest.mark.parametrize(
    ("g2", "works"),
    [((12, 12, 12), True), ((12.1, 12.1, 12.1), False), ((99, 1, 12), True), ((99, 99, 1), False)],
)
def test_the_rule_for_the_limits(g2, works):
    nine = greedy_runs((5, 6, 7), (130, 130, 130), g2)
    assert limits_work(nine) is works
    assert greedy_part(nine)[-1] == (
        f"The rule says: the limits {'do' if works else 'DO NOT do'} their work."
    )


def test_the_limits_do_not_work_if_a_run_is_not_valid():
    nine = greedy_runs((6, 6, 6), (6, 6, 6), (6, 6, 6), not_valid_because=["1 wrong answers"])
    assert limits_work(nine) is False
    assert "The rule says nothing" in greedy_part(nine)[-1]


def test_the_price_and_the_drill_in_the_report():
    line = price_line(
        {"requests_per_second": 800}, {"requests_per_second": 600, "redis_commands": 9}
    )
    assert "O 800.0, H 600.0 requests per second (-25.0 percent)" in line
    kind = {"middle_ms": 5, "slowest_1_percent_ms": 9, "slowest_ms": 312.3}
    run = GOOD | {
        "version": "S",
        "redis_broken": BROKEN,
        "seconds": 10,
        "kinds": {"hold": kind},
        "service_log": {"Redis failed": 2},
        "not_valid_because": [],
    }
    text = "\n".join(drill_part([run]))
    assert "S: Redis stopped after 3 of 5 bookings" in text
    assert "5 bookings, checking script green, valid: yes" in text
    assert "slowest   312.3 ms" in text
    assert "log, 2 times: Redis failed" in text


def test_the_lines_of_the_service_and_of_redis_are_collected():
    lines = ["SERVICE-LOG Redis failed", "SERVICE-LOG Redis failed", '{"redis_commands": 7}']
    run = collect({"script": "sale"}, [k6_line(), WATCH, *lines])
    assert run["service_log"] == {"Redis failed": 2}
    assert (run["redis_commands"], run["redis_broken"]) == (7, None)


# --- The other programs of the Mac ----------------------------------------------------------------


def test_what_the_other_programs_used(tmp_path):
    before, after = tmp_path / "before", tmp_path / "after"
    docker = "/Applications/Docker.app/Contents/MacOS/com.docker.backend"
    linux = "/System/x/com.apple.Virtualization.VirtualMachine.xpc/x/com.apple.Virtualization."
    before.write_text(
        "100.00\n    1   1:02.50 /sbin/launchd\n   20   0:10.00 /Applications/A Browser\n"
        f"   30   0:00.00 {docker}\n   31   0:00.00 {linux}VirtualMachine\n   40   9:00.00 ended\n"
    )
    after.write_text(
        "110.00\n    1   1:03.50 /sbin/launchd\n   20   0:13.00 /Applications/A Browser\n"
        f"   30   5:00.00 {docker}\n   31   5:00.00 {linux}VirtualMachine\n"
        "   32   0:07.00 /usr/local/bin/docker\n   50   0:00.50 /usr/bin/new\n"
    )
    shown = subprocess.run(
        ["bash", "load/mac.sh", "compare", before, after],
        capture_output=True,
        text=True,
        check=True,
    )
    # 1 + 3 + 0.5 seconds in 10 seconds. Docker does not count, and names come after the number.
    assert shown.stdout.splitlines() == ["0.45", "0.30 A Browser", "0.10 launchd", "0.05 new"]


def test_the_limit_for_a_quiet_mac_is_the_same_in_both_places():
    assert f"\nLIMIT={LIMIT} " in Path("load/run.sh").read_text()


# --- No token gets out ----------------------------------------------------------------------------


def test_no_file_in_results_contains_a_token():
    # A token is three parts with dots between them, and the first one always begins with eyJ.
    files = [path for path in Path("results").rglob("*") if path.is_file()]
    assert files
    found = [str(path) for path in files if re.search(r"eyJ[\w-]{10,}\.", path.read_text())]
    assert found == []
