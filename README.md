# seat-rush

**The live service sells seats, with a pretend payment.** It lists the coming evenings and shows
every seat of an evening as free, held or booked. A buyer makes an account, holds a free seat for
two minutes, and confirms the hold. No money moves, and there is no real show.

## Try it

It is live at <https://seat-rush.onrender.com/shows>. The free server sleeps after 15 minutes
without a request. The first request after such a pause takes about a minute, or gets the error 502.
Then ask again.

| Address | Answer |
|---|---|
| [/shows](https://seat-rush.onrender.com/shows) | the next 14 evenings, with the number of free seats |
| [/shows/1](https://seat-rush.onrender.com/shows/1) | one evening, by its id from the list |
| [/shows/1/seats](https://seat-rush.onrender.com/shows/1/seats) | the 200 seats of this evening |
| [/health](https://seat-rush.onrender.com/health) | `{"status":"up"}`: the process runs, and nothing more |

The accounts are `POST /auth/signup`, `POST /auth/login` and `GET /me`. Take a made-up name. The
service stores the name, a hash of the password, when the account was made, and the holds and
bookings of this buyer. How to hold and confirm a seat is described
[below](#run-it-on-your-computer). A booking is final: nobody can give the seat back.

## What this will be

A small ticket service for one show. The show plays every evening, and every evening has 200 seats of
its own. Many buyers want the same seat at the same moment, and exactly one of them may get it.

The project wants to show two things, with tests and with measurements:

- the service never sells a seat twice;
- how fast it stays when many buyers come at once, and what each change did to its speed.

The second one is not shown yet. A claim comes into this file only together with its proof: a test
that a reader can run, or a file that a script in this repository wrote. A test compares the numbers
below with these files.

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

## Run it on your computer

You need Docker with Compose, and the ports 8010, 5434 and 6380 free.

    docker compose up

When it starts, the service makes its tables and adds an evening for every day of the next six
months. Then it answers:

| Address | Answer |
|---|---|
| <http://127.0.0.1:8010/shows> | the next 14 evenings, with the number of free seats |
| <http://127.0.0.1:8010/shows/1> | one evening |
| <http://127.0.0.1:8010/shows/1/seats> | its 200 seats |
| <http://127.0.0.1:8010/health> | `{"status":"up"}`: the process runs, and nothing more |
| <http://127.0.0.1:8010/ready> | if Postgres and Redis answer. It can be 10 seconds old |
| <http://127.0.0.1:8010/docs> | a page to try all addresses |

With the token from the login a buyer can do two more things:

| Request | Answer |
|---|---|
| `POST /seats/{id}/hold` | The seat is held for two minutes. Who holds it already gets the same hold back, with the same end. 409 if it is taken, 410 if its evening has begun. |
| `POST /holds/{id}/confirm` with a header `Idempotency-Key` | A pretend payment, and the seat is booked. The same request with the same key pays and books only once. 410 if the hold has ended. |

All answers and their reasons are in the entries 19 and 21 of [docs/decisions.md](docs/decisions.md).

The seat map can be a second old: the service keeps the finished answer in its memory for that long.
It sells nothing twice, because Postgres decides about every seat. The runs
that compare it with a copy in Redis and with no copy are in
[results/seat_map.txt](results/seat_map.txt).

**Limits.** Who asks too often gets 429 and the seconds to wait. This is live since 30 December
2026.

| What | For one buyer or one name | For one internet address | In |
|---|---|---|---|
| Signing up | | 20 | 10 minutes |
| Logging in | 10 | 30 | 1 minute |
| Holding | 20 | 120 | 1 minute |
| Confirming | 20 | 120 | 1 minute |
| Reading | | 120 | 1 minute |

The counters lie in Redis. When Redis is down, the service counts in its own memory, and holding and
booking go on. For the limits an internet address is kept for at most ten minutes, and it is not
written into the log of the service. The reasons are in entry 30 of
[docs/decisions.md](docs/decisions.md), and the runs with a greedy client, with the price of the
limits and without Redis are in [results/limits.txt](results/limits.txt).

Lint and all tests, inside the image:

    docker compose run --rm test

The races and the big runs. Each one writes its result file anew:

    ./race/run.sh simple
    ./race/run.sh fixes
    ./race/run.sh big

One load run with k6 that does not count. It shows its numbers and writes no file:

    ./load/run.sh try rush H

Stop everything with `docker compose down`.

## What does not work yet

- Nobody can let a hold go, or see their own holds and bookings.
- One buyer can book as many seats as they like. The limits only make it slower: 20 a minute.
- The limits for an internet address are live, but not tested there yet. It is still open if the live
  service always sees the right address.
- The limits do not stop somebody who uses many internet addresses. Around the edge of two minutes,
  twice as many requests can get through.
- Somebody can use up the logins of another name, with ten wrong passwords a minute. During that
  time its owner cannot log in.
- The payment is pretended. A real one could not run where this one runs: inside the transaction,
  while the seat's row is locked.
- An account cannot be deleted, and a forgotten password cannot be replaced.
- When many people log in at once, some of them get the answer "try again" (503). The free server is
  small.
- There is no page. The answers are plain JSON.
- How many requests per second the live service can answer has not been measured. The load runs were
  made on a laptop, against Docker: [the report](results/load_connections.txt) and [the
  method](docs/decisions.md), entries 24 to 32. The live server has a tenth of a processor, so it is
  much slower. A table for this page comes later in stage 4.

## What it will not do

There will be no real payments, no way to give a booked seat back, no e-mail, no waiting list, and
only one copy of the service. The full list is in part 3 of the plan.

## Read more

- [SPEC.md](SPEC.md): the plan. What is in, what is out, the stages with their dates, and what is cut
  first if time is short.
- [docs/decisions.md](docs/decisions.md): every decision, with its date and its reason.
