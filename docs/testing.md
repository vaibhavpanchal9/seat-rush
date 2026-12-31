# What is tested, and how

CI does all of this on every push of every branch, except for the races, the big runs, the load runs
and what is tried by hand. "Entry" means an entry in the [log](decisions.md).

## What is tested how

| What | How | Where |
|---|---|---|
| The service | Real requests against a real Postgres and a real Redis, in Docker. A race cannot be tested against a pretended database | [tests/](../tests) |
| Things at the same moment | Every request has a thread of its own, and a gate lets all start together | `together` in [tests/test_booking.py](../tests/test_booking.py) |
| The tables | A checking script looks for what must never happen, for example a seat sold twice. It runs after the races, after the big runs, after every load run, and after the walk in CI | [app/check.py](../app/check.py) |
| The page | A pretended browser, a pretended service and a pretended clock | [web/src](../web/src) |
| The page and the service together | A walk in a real Chrome: book as a guest, be too late, sign up, log in, the keyboard alone, the rush, a sleeping service, and two phone sizes | [walk/walk.mjs](../walk/walk.mjs) |
| How the page looks | The rules of entry 78, measured in the same walk at four sizes of a phone, two of a phone held sideways, and 1470 x 830: the chosen seat, the marks, the margins, the evenings, the bar, the rush box | [walk/look.mjs](../walk/look.mjs) |
| The live image | CI starts it and asks `/health` and `/shows` | [ci.yml](../.github/workflows/ci.yml) |
| The numbers in the documents | Tests compare the README, [load.md](load.md), [api.md](api.md) and this file with the result files and the code | [tests/test_readme.py](../tests/test_readme.py) |

No test may be skipped: a skipped one makes the run red.

## The races

Each race has 200 buyers and one free seat, and all of them are inside the database at the same
time. They are not a part of CI, because they take long.

**The simple way**, with its mistake: in 100 of 100 races, more than one buyer was told that the
seat is theirs ([race_simple.txt](../results/race_simple.txt)). This way is only in the races and
the tests, never in the service.

**Two fixes**, in the same kind of race ([race_fixes.txt](../results/race_fixes.txt)):

| Fix | Correct races | Middle time of a race |
|---|---|---|
| A: lock the row, then decide | 100 of 100 | 121.8 ms |
| B: one `UPDATE` | 100 of 100 | 124.4 ms |

The service uses B. The rule for this was written before the comparison: if the two are less than 10
percent apart, B wins, because it needs fewer steps. It did not win by its speed.

**Through the real service**, over HTTP. Who gets a seat confirms it
([big_runs.txt](../results/big_runs.txt)):

| Buyers | Seats | Runs | Correct runs | Requests | Bookings | Different seats booked | Errors |
|---|---|---|---|---|---|---|---|
| 200 | 1 | 50 | 50 of 50 | 10050 | 50 | 50 | 0 |
| 1000 | 200 | 10 | 10 of 10 | 12000 | 2000 | 2000 | 0 |

All of this ran on one laptop, with the buyers on the same machine. It shows that the answers are
correct, not how fast a server would be. Each command writes its file anew:

    ./race/run.sh simple
    ./race/run.sh fixes
    ./race/run.sh big

## What is broken on purpose

A test that cannot fail shows nothing.

- **The simple way** stays in `race/`, so that the races can be seen to find the mistake.
- **Every rule of the checking script** is broken once in
  [tests/test_check.py](../tests/test_check.py), and the script has to turn red.
- **A commit with one test that fails on purpose** was pushed to main once
  ([deploys.txt](../results/deploys.txt)). CI was red with 1 failed, 366 passed. In the next 21.0
  minutes the live service was asked 43 times which commit it runs, and 0 answers named this one.
  The commit that took it back went live by itself. After that, a rollback to an older version was
  tried once too. This was one commit on one day.
- **Redis is stopped and paused** in the middle of a load run ([load.md](load.md)), and Postgres was
  stopped, paused and cut off by hand (entry 42).
- **Broken copies.** For a new test one line of the code is broken in a copy, and the test has to
  turn red. This is done by hand while something is built, and the repository has no script for it.

## What the tests cannot see

- **The pretended browser is not a browser.** It lacked a function that Chrome has, and so the tests
  were green while the page went white (entry 59). Therefore the walk uses a real Chrome.
- **Only Chrome.** Safari and Firefox are never started by a script.
- **One real phone, once, and no real screen reader.** On 31 December 2026 Vaibhav booked a seat on
  the live page with an Android phone, by hand. On the same day Vaibhav looked at the page of
  version 1.1 on a phone, once. No iPhone was tried. The walk only makes Chrome as small as a phone.
- **The live service.** No test goes there. It has a tenth of a processor, its Postgres and Redis
  are other computers, and it sleeps. Small checks were done by hand: [load.md](load.md).
- **Races are luck.** 100 correct races do not prove that a mistake is impossible. That is why the
  last guard is a rule inside the database.
- **An attack.** Nobody from outside has tried to break in. What is covered is in
  [safety.md](safety.md).
