"""The part of the report about the limits: the greedy client, the price of the limits, the drill.

load/report.py calls it. The method and the rule are in entry 31 of the log.
"""

TWICE = 2  # with the limits, a normal hold may take at most twice the time of G0


def hold_time(run: dict) -> float:
    return run["kinds"]["hold"]["middle_ms"]


def middle_by_hold(runs: list[dict], version: str) -> dict:
    """The run with the middle time of a normal hold."""
    found = [run for run in runs if run["version"] == version]
    if len(found) != 3:
        raise ValueError(f"three runs of {version} are needed, and here are {len(found)}")
    return sorted(found, key=hold_time)[1]


def limits_work(runs: list[dict]) -> bool:
    """The rule. A normal buyer that is refused is a wrong answer, and then the run is not valid."""
    if any(run["not_valid_because"] for run in runs):
        return False
    return hold_time(middle_by_hold(runs, "G2")) <= TWICE * hold_time(middle_by_hold(runs, "G0"))


def greedy_part(runs: list[dict]) -> list[str]:
    lines = [
        "",
        "The greedy client: 50 connections that never wait, beside 20 normal buyers",
        "",
        "version  round  normal holds: middle  slowest 5 percent  slowest  "
        "greedy: requests/s  refused  Redis commands  errors  busy: service  others  valid",
    ]
    for run in runs:
        hold = run["kinds"]["hold"]
        greedy = run["kinds"].get("greedy", {"requests": 0, "answers": {}})
        lines.append(
            f"{run['version']:<7}  {run['round']:>5}  {hold['middle_ms']:>17.1f} ms  "
            f"{hold['slowest_5_percent_ms']:>14.1f} ms  {hold['slowest_ms']:>4.0f} ms  "
            f"{greedy['requests'] / run['seconds']:>18.1f}  "
            f"{greedy['answers'].get('429', 0):>7}  {run['redis_commands']:>14}  "
            f"{run['wrong_answers']:>6}  {run['processors_used']['service']:>13.2f}  "
            f"{run['other_programs_used']:>6.2f}  "
            f"{'no' if run['not_valid_because'] else 'yes':>5}"
        )
    if any(run["not_valid_because"] for run in runs) or len(runs) != 9:
        return [*lines, "", "The rule says nothing: a run is not valid, or a run is missing."]
    times = [hold_time(middle_by_hold(runs, version)) for version in ("G0", "G1", "G2")]
    return [
        *lines,
        "",
        "The middle time of a normal hold in the middle runs: "
        f"G0 {times[0]:.1f} ms, G1 {times[1]:.1f} ms, G2 {times[2]:.1f} ms.",
        f"No normal buyer was refused. G2 has {times[2] / times[0]:.2f} times the time of G0, and "
        f"{TWICE} times is allowed.",
        f"The rule says: the limits {'do' if limits_work(runs) else 'DO NOT do'} their work.",
    ]


def price_line(without: dict, with_limits: dict) -> str:
    a, b = without["requests_per_second"], with_limits["requests_per_second"]
    return (
        f"The price of the limits, in the middle runs: O {a:.1f}, H {b:.1f} requests per second "
        f"({(b / a - 1) * 100:+.1f} percent). H sent {with_limits['redis_commands']} commands to "
        "Redis. No rule: the limits stay."
    )


def drill_part(runs: list[dict]) -> list[str]:
    lines = ["", "The drill: Redis goes away in the middle of the sale"]
    for run in runs:
        broken = run["redis_broken"] or {"how": "never broken", "after_bookings": 0}
        lines += [
            "",
            f"  {run['version']}: Redis {broken['how']} after {broken['after_bookings']} of "
            f"{run['planned_bookings']} bookings",
            f"    {run['requests']} requests in {run['seconds']:.1f} s, {run['wrong_answers']} "
            f"errors, {run['bookings']} bookings, checking script "
            f"{'RED' if any(run['check'].values()) else 'green'}, "
            f"valid: {'no' if run['not_valid_because'] else 'yes'}",
        ]
        for name, kind in run["kinds"].items():
            lines.append(
                f"    {name:<7}  middle {kind['middle_ms']:>7.1f} ms   slowest 1 percent from "
                f"{kind['slowest_1_percent_ms']:>7.1f} ms   slowest {kind['slowest_ms']:>7.1f} ms"
            )
        lines += [f"    log, {count} times: {line}" for line, count in run["service_log"].items()]
    return lines
