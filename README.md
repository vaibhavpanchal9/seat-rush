# seat-rush

**The live service sells seats, with a pretend payment.** It lists the coming evenings and shows
every seat of an evening as free, held or booked. A buyer makes an account, holds a free seat for
two minutes, and confirms the hold. No money moves, and there is no real show.

## Try it

**The page: <https://vaibhavpanchal9.github.io/seat-rush/>.** Click "Start the rush": 50 pretend
buyers want the same seat at the same moment, and one gets it. Or book a seat yourself: choose an
evening and click a free seat. Go on as a guest or with an account, and the seat is yours for two
minutes. Confirm it, and you see the ticket. The map asks for news every 5 seconds.

**The service** is live at <https://seat-rush.onrender.com/shows>. The free server sleeps after 15
minutes without a request. The first request after such a pause takes about a minute, or gets the
error 502. Then ask again.

| Address | Answer |
|---|---|
| [/shows](https://seat-rush.onrender.com/shows) | the next 14 evenings, with the number of free seats |
| [/shows/1](https://seat-rush.onrender.com/shows/1) | one evening, by its id from the list |
| [/shows/1/seats](https://seat-rush.onrender.com/shows/1/seats) | the 200 seats of this evening |
| [/health](https://seat-rush.onrender.com/health) | the process runs, and which commit |
| [/ready](https://seat-rush.onrender.com/ready) | if Postgres and Redis answer. It can be 10 seconds old |
| [/metrics](https://seat-rush.onrender.com/metrics) | how many requests there were since the last start, and how long they took |

The accounts are `POST /auth/signup`, `POST /auth/login` and `GET /me`. Take a made-up name. The
service stores the name, a hash of the password, when the account was made, and the holds and
bookings of this buyer. How to hold and confirm a seat is described
[below](#run-it-on-your-computer). A booking is final: nobody can give the seat back.

## What this will be

A small ticket service for one show. The show plays every evening, and every evening has 200 seats
of its own. Many buyers want the same seat at the same moment, and exactly one of them may get it.

The project wants to show two things, with tests and with measurements:

- the service never sells a seat twice;
- how fast it stays when many buyers come at once, and what each change did to its speed.

A claim comes into this file only together with its proof: a test that a reader can run, or a file
that a script in this repository wrote. A test compares the numbers below with these files.

## One seat, one winner

**The mistake.** The simple way reads the seat and then writes it. In 100 of 100 races, more than
one buyer was told that the seat is theirs. In every race 200 buyers wanted one free seat, all
inside the database at the same time: [results/race_simple.txt](results/race_simple.txt). This way
is only in the tests, never in the service.

**Two fixes**, in the same kind of race: [results/race_fixes.txt](results/race_fixes.txt).

| Fix | Correct races | Middle time of a race |
|---|---|---|
| A: lock the row, then decide | 100 of 100 | 121.8 ms |
| B: one `UPDATE` | 100 of 100 | 124.4 ms |

The service uses B. The rule for this was written before the comparison: if the two are less than 10
percent apart, B wins, because it needs fewer steps. It did not win by its speed.

**Through the real service**, over HTTP. Who gets a seat confirms it:
[results/big_runs.txt](results/big_runs.txt).

| Buyers | Seats | Runs | Correct runs | Requests | Bookings | Different seats booked | Errors |
|---|---|---|---|---|---|---|---|
| 200 | 1 | 50 | 50 of 50 | 10050 | 50 | 50 | 0 |
| 1000 | 200 | 10 | 10 of 10 | 12000 | 2000 | 2000 | 0 |

All of this ran on one laptop, with the buyers on the same machine. It shows that the answers are
correct, not how fast a server would be.

**The last guard.** Even if the code were wrong, the database refuses a second booking of a seat:
`test_second_booking_of_a_seat_is_refused` in [tests/test_tables.py](tests/test_tables.py).

## How fast, and what each change did

In the **rush** 200 buyers want the same seat at the same moment, 70 times. In the **sale** 50
buyers load the seat map, hold and confirm. **Browsing** only loads the seat map. Before and after
are the middle runs of three each, and the two versions ran in turns. "Per second" counts requests.

<!-- Made by load/table.py. Do not change it by hand. -->

| The change | The test | Before | After | In words |
|---|---|---|---|---|
| 15 kept database connections, not 5 and up to 10 extra | The rush | 824.7 per second | 836.6 per second | no clear difference (1.4 percent more) |
| 15 kept database connections, not 5 and up to 10 extra | The sale | 168.7 per second | 161.3 per second | no clear difference (4.3 percent fewer) |
| 15 kept database connections, not 5 and up to 10 extra | Browsing | 69.4 per second | 64.0 per second | no clear difference (7.8 percent fewer) |
| A copy of the seat map for one second | The sale | 138.7 per second | 1,140.9 per second | 8.2 times as many |
| A copy of the seat map for one second | Browsing | 67.6 per second | 5,263.9 per second | 77.8 times as many |
| Limits | The rush | 855.3 per second | 765.2 per second | the price: 10.5 percent fewer |
| Limits | One normal hold beside a greedy client, middle time | 55.4 ms | 8.2 ms | without limits 6.7 times as long. Without the greedy client it is 8.3 ms |
| Everything that came after stage 4 | The rush | 744.0 per second | 667.0 per second | slower: 10.4 percent fewer |
| Everything that came after stage 4 | The sale | 1,018.7 per second | 929.5 per second | no clear difference (8.8 percent fewer) |
| Everything that came after stage 4 | Browsing | 4,848.9 per second | 4,708.4 per second | no clear difference (2.9 percent fewer) |

All 74 load runs together had 2,282,339 requests and 49,520 bookings, with no wrong answer and no
seat sold twice.

<!-- The end of what load/table.py makes. -->

How to read this:

- The last three rows are the price of what came after stage 4: the log, the time limits for
  Postgres, `/metrics`, letting go, the rush. The rush lost 10.4 percent. The new service was slower
  in all nine pairs, so it is probably also slower where the rule sees no clear difference.
- Only the two numbers of one row can be compared. The work changed between the series.
- Everything ran on one laptop, with the buyers and Postgres on the same machine.
- The gain of the copy is the best case. The big hall has 5,000 seats, and everybody asked for the
  same map. An evening on the live service has 200 seats.
- What held the speed back was the one Python process of the service, and not Postgres.
- "No clear difference" means less than 10 percent, or not in all three rounds.

The reports with every run: [connections](results/load_connections.txt), [seat
map](results/seat_map.txt), [limits](results/limits.txt), [after
stage 4](results/stages.txt). The method and its rules are in the entries 24 to 32, 70 and 71 of
[docs/decisions.md](docs/decisions.md).

### A small check of the live service

This is no load test, and its numbers do not belong to the table. Ten buyers from one laptop in
India used the free server for a minute: [results/live_check.txt](results/live_check.txt).

| | Requests | Middle time | Slowest |
|---|---|---|---|
| Seat map | 80 | 107.2 ms | 501.0 ms |
| Hold | 80 | 121.7 ms | 451.9 ms |
| Confirm | 80 | 122.8 ms | 414.4 ms |

They booked 80 of 80 seats, with 0 errors. The way to the server and back is part of every time:
`/health`, which does no work, took 117.9 ms before and 87.7 ms after. When all ten logged in at the
same moment, 10 got in at the first try, and the slowest one waited 2.74 s.

## A broken commit does not go live

A commit goes live only after its tests were green. To see this once, a commit with one test that
fails on purpose was pushed to main: [results/deploys.txt](results/deploys.txt). CI was red with
1 failed, 366 passed. In the next 21.0 minutes the live service was asked 43 times which commit it
runs, and 0 answers named this one. The commit that took it back went live by itself. After that, a
rollback to an older version was tried once too.

This was one commit on one day.

## Run it on your computer

You need Docker with Compose, and the ports 8010, 5434 and 6380 free.

    docker compose up

When it starts, the service makes its tables and adds an evening for every day of the next six
months. Then it answers:

| Address | Answer |
|---|---|
| <http://127.0.0.1:8020> | the page, with the evenings and the seat map |
| <http://127.0.0.1:8010/shows> | the next 14 evenings, with the number of free seats |
| <http://127.0.0.1:8010/shows/1> | one evening |
| <http://127.0.0.1:8010/shows/1/seats> | its 200 seats |
| <http://127.0.0.1:8010/health> | the process runs, and which commit |
| <http://127.0.0.1:8010/ready> | if Postgres and Redis answer. It can be 10 seconds old |
| <http://127.0.0.1:8010/metrics> | how many requests there were, and how long they took |
| <http://127.0.0.1:8010/docs> | a page to try all addresses |

With the token from the login a buyer can do four more things:

| Request | Answer |
|---|---|
| `POST /seats/{id}/hold` | The seat is held for two minutes. The answer says how many seconds are left. Who holds it already gets the same hold back, with the same end. 409 if it is taken, 410 if its evening has begun. |
| `POST /holds/{id}/confirm` with a header `Idempotency-Key` | A pretend payment, and the seat is booked. The same request with the same key pays and books only once. 410 if the hold has ended. |
| `DELETE /holds/{id}` | The hold is let go, and the seat is free at once. The same request twice does no harm. 409 if the seat is booked. |
| `GET /me/bookings` | The bookings of this buyer, the newest first. At most 200, and `more` says if there are others. |

All answers and their reasons are in the entries 19, 21, 37 and 38 of
[docs/decisions.md](docs/decisions.md).

**Errors.** Every error has the same shape:

    {"detail": "This seat is taken.", "code": "seat_taken", "request": "54a9cd2dec63524e"}

`detail` is a sentence for people, `code` is a fixed word for a program, and `request` is the number
of the request in the log. All code words are in [app/errors.py](app/errors.py). If Postgres does
not answer, a buyer gets 503 after some seconds. After a 503 at "confirm", send the same request
with the same key again: it says if the seat is booked.

The seat map can be a second old: the service keeps the finished answer in its memory for that long.
It sells nothing twice, because Postgres decides about every seat. The runs
that compare it with a copy in Redis and with no copy are in
[results/seat_map.txt](results/seat_map.txt).

**Limits.** Who asks too often gets 429 and the seconds to wait. This is live since 30 December
2026. The limit for an internet address was tested there: a laptop over the limit was refused, false
address headers did not help it, and a phone with another address still got the list.

| What | For one buyer or one name | For one internet address | In |
|---|---|---|---|
| Signing up | | 20 | 10 minutes |
| Logging in | 10 | 30 | 1 minute |
| Holding | 20 | 120 | 1 minute |
| Confirming | 20 | 120 | 1 minute |
| Letting go | 20 | 120 | 1 minute |
| Starting a rush | | 3 | 1 minute |
| Reading | | 120 | 1 minute |

The counters lie in Redis. When Redis is down, the service counts in its own memory, and holding and
booking go on. For the limits an internet address is kept for at most ten minutes, and it is not
written into the log of the service. The reasons are in entry 30 of
[docs/decisions.md](docs/decisions.md), and the runs with a greedy client, with the price of the
limits and without Redis are in [results/limits.txt](results/limits.txt).

Lint and all tests, inside the image. The second one is for the page:

    docker compose run --rm test
    docker compose run --rm web-test

A walk through the page in a real Chrome, on a Mac, while `docker compose up` runs. CI does the same
on every push:

    ./walk/run.sh

The races and the big runs. Each one writes its result file anew:

    ./race/run.sh simple
    ./race/run.sh fixes
    ./race/run.sh big

One load run with k6 that does not count. It shows its numbers and writes no file:

    ./load/run.sh try rush H

Stop everything with `docker compose down`.

## The rush

One button on the page: 50 pretend buyers want the same seat at the same moment, and one gets it. The
same function decides as for a real hold. The page shows how long each of them waited. They start
inside the service, so the way through the internet is not in these times. While the free server
wakes up, the page shows a recorded rush and says so.

The live server has a tenth of a processor. So the rush was tried in Docker with a tenth of a
processor, 20 times in a row, while a visitor asked for seat maps. The rule was there first: each
rush within 6 seconds, each map within 3.

| Who asks if the service is healthy | Buyers | Slowest rush | Slowest map | Rule |
|---|---|---|---|---|
| a program inside | 50 | 6.09 s | 5.48 s | broken |
| a program inside | 40 | 5.99 s | 4.10 s | broken |
| a program inside | 30 | 3.20 s | 2.90 s | kept |
| a request from outside | 50 | 3.10 s | 2.18 s | kept |

**On the live server** the page was opened on 31 December 2026, and the rush was started three times.
Each time exactly one of the 50 got the seat, and nobody was without an answer:

| Rush | The winner had the seat | Last answer | From the click to the answer | Slowest map |
|---|---|---|---|---|
| 1, the first after a start | 1002.5 ms | 2298.6 ms | 3.07 s | 2.49 s |
| 2 | 264.7 ms | 1068.4 ms | 1.34 s | 1.22 s |
| 3 | 281.4 ms | 994.9 ms | 1.26 s | 1.11 s |

The last two columns have the way through the internet in them. Three rushes are a small check and
say little about a bad day ([results/rush_live.txt](results/rush_live.txt)).

**Why there are two kinds of trials.** In the first three trials Docker started a program inside the container
every 10 seconds, only to ask if the service is healthy. That program was paid from the same tenth of
a processor. The live server is asked from outside. So the trial was repeated without that program,
with the same rule and again from 50 buyers down. The proof is in entry 65 of
[docs/decisions.md](docs/decisions.md). The files are [rush_50.txt](results/rush_50.txt),
[rush_40.txt](results/rush_40.txt), [rush_30.txt](results/rush_30.txt) and
[rush_50_outside.txt](results/rush_50_outside.txt).

## What does not work yet

- During a rush, a visitor can wait two or three seconds for the seat map. The first rush after a
  start of the service is slower than the next ones.
- Five accounts can keep all 200 seats of an evening blocked without paying: each one can hold 20
  seats a minute, and every hold lasts two minutes.
- Nobody can see a list of their own holds, only of their bookings.
- If Postgres hangs but its computer still answers, up to 15 requests wait until it is back. The
  others get 503.
- One buyer can book as many seats as they like. The limits only make it slower: 20 a minute.
- The limits do not stop somebody who uses many internet addresses. Around the edge of two minutes,
  twice as many requests can get through.
- Somebody can use up the logins of another name, with ten wrong passwords a minute. During that
  time its owner cannot log in.
- The payment is pretended. A real one could not run where this one runs: inside the transaction,
  while the seat's row is locked.
- An account cannot be deleted, and a forgotten password cannot be replaced.
- When many people log in at once, some of them get the answer "try again" (503). The free server is
  small.
- A guest loses the bookings from sight when the tab is closed or after one hour. The seats stay
  booked.
- How many requests per second the live service can answer has not been measured. The load runs were
  made on a laptop. The live server has a tenth of a processor, so it is much slower.

## What it will not do

There will be no real payments, no way to give a booked seat back, no e-mail, no waiting list, and
only one copy of the service. The full list is in part 3 of the plan.

## Read more

- [SPEC.md](SPEC.md): the plan. What is in, what is out, the stages with their dates, and what is
  cut first if time is short.
- [docs/decisions.md](docs/decisions.md): every decision, with its date and its reason.
- [docs/runbook.md](docs/runbook.md): what to do when something is wrong, and what was never tried.
- [docs/safety.md](docs/safety.md): what is protected, which test shows it, and what is not covered.
