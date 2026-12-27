"""Fix A against fix B, written to results/race_fixes.txt.

Start it with ./race/run.sh fixes. The rule that names the winner is entry 17 of the log.
"""

from statistics import median

from app.booking import hold_seat
from app.db import engine
from race.buyers import BUYERS, Race, run_races
from race.fixes import hold_with_lock
from race.report import RACE_HEAD, count_errors, prepare, race_line, run_check, settings, write

ROUNDS = 100


def middle(races: list[Race]) -> float:
    """The middle time of these races, in milliseconds."""
    return median(race.seconds for race in races) * 1000


def winner(a: list[Race], b: list[Race], check_is_green: bool) -> str:
    """The rule of entry 17, word by word."""
    a_correct = check_is_green and all(race.correct for race in a)
    b_correct = check_is_green and all(race.correct for race in b)
    if not a_correct and not b_correct:
        return "none, because no fix is correct"
    if a_correct != b_correct:
        return "A, the only correct one" if a_correct else "B, the only correct one"
    fast, slow = sorted([middle(a), middle(b)])
    if slow < fast * 1.1:
        return "B, because they are less than 10 percent apart and it needs fewer steps"
    return "A, the faster one" if middle(a) < middle(b) else "B, the faster one"


def summary(name: str, races: list[Race]) -> list[str]:
    times = sorted(race.seconds * 1000 for race in races)
    errors = [error for race in races for error in race.errors]
    return [
        f"{name}",
        f"  Correct races:                  {sum(race.correct for race in races)} of {len(races)}",
        f"  Fewest buyers inside together:  {min(race.inside for race in races)} of {BUYERS}",
        f"  Errors:                         {len(errors)}",
        *count_errors(errors),
        f"  Time of a race:                 middle {middle(races):.1f} ms, "
        f"fastest {times[0]:.1f} ms, slowest {times[-1]:.1f} ms",
    ]


def table(races: list[Race]) -> list[str]:
    lines = []
    for index, race in enumerate(races):
        line = race_line(index // 2 + 1, race)
        lines.append(f"{'AB'[index % 2]:>3}  {line}  {race.seconds * 1000:>12.1f}")
    return lines


def main() -> None:
    prepare()
    head = settings()
    races = run_races(engine, [hold_with_lock, hold_seat], ROUNDS)
    a, b = races[0::2], races[1::2]
    code, check = run_check()
    write(
        "race_fixes.txt",
        [
            "Fix A (lock the row, then decide) against fix B (one UPDATE with conditions).",
            "Written by race/compare.py. Do not change it by hand.",
            "",
            *head,
            f"Races:     {ROUNDS} for each fix, in turns, each with one new free seat and "
            f"{BUYERS} buyers",
            "Buyers:    each has a thread and a database connection of its own",
            "Time:      from the start signal until the last buyer has an answer",
            "",
            *summary("Fix A", a),
            *summary("Fix B", b),
            "",
            f"The winner by entry 17: {winner(a, b, code == 0)}",
            "",
            *check,
            "",
            f"fix  {RACE_HEAD}  milliseconds",
            *table(races),
        ],
    )


if __name__ == "__main__":
    main()
