"""100 races with the simple hold, written to results/race_simple.txt.

Start it with ./race/run.sh simple. The rule for the result is entry 12 of the log.
"""

from app.db import engine
from race.buyers import BUYERS, Race, run_races
from race.report import RACE_HEAD, count_errors, prepare, race_line, run_check, settings, write
from race.simple_hold import simple_hold

ROUNDS = 100


def summary(races: list[Race], check_is_red: bool) -> list[str]:
    winners = sorted(race.held for race in races)
    wrong = sum(count > 1 for count in winners)
    errors = [error for race in races for error in race.errors]
    shown = wrong > 0 and check_is_red
    return [
        f"Races with more than one winner:   {wrong} of {len(races)}",
        f"Races without a winner:            {winners.count(0)} of {len(races)}",
        f"Correct races:                     {sum(race.correct for race in races)} of {len(races)}",
        f"Winners in one race:               fewest {winners[0]}, most {winners[-1]}",
        f"Fewest buyers inside together:     {min(race.inside for race in races)} of {BUYERS}",
        f"Errors:                            {len(errors)}",
        *count_errors(errors),
        f"The mistake is shown (entry 12):   {'yes' if shown else 'NO'}",
    ]


def main() -> None:
    prepare()
    head = settings()
    races = run_races(engine, [simple_hold], ROUNDS)
    code, check = run_check()
    write(
        "race_simple.txt",
        [
            "The race with the simple hold: it reads the seat, then it writes.",
            "Written by race/simple.py. Do not change it by hand.",
            "",
            *head,
            f"Races:     {ROUNDS}, each with one new free seat and {BUYERS} buyers",
            "Buyers:    each has a thread and a database connection of its own",
            "",
            *summary(races, code == 1),
            "",
            *check,
            "",
            RACE_HEAD,
            *(race_line(number, race) for number, race in enumerate(races, start=1)),
        ],
    )


if __name__ == "__main__":
    main()
