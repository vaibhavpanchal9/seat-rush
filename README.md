# seat-rush

A small ticket service: many buyers want the same seat at the same moment, and exactly one gets it.
A buyer can take up to 6 seats in one order, all of them or none. Tests and measurements show that
no seat is sold twice, and what each change did to the speed. The show and the payment are
pretended. The service and its database are real.

Built with Python 3.12, FastAPI, PostgreSQL 16, Redis, React, TypeScript, Docker, GitHub Actions.

**Try it: <https://vaibhavpanchal9.github.io/seat-rush/>.** Click "Start the rush", or
choose some seats and book them as a guest. The free server sleeps after 15 quiet minutes and needs
about a minute to wake up.

![50 pretend buyers want one seat. Buyer 6 had it after 1,001 ms, and 49 were told no. The last answer came after 1,708 ms.](docs/rush.png)

*On the live page, 31 December 2026.*

## What it claims, and the proof

| # | Claim | The number | The proof |
|---|---|---|---|
| 1 | A seat is never sold twice | 72,650 bookings in 92 load runs, 0 seats sold twice | A rule in the database: `test_second_booking_of_a_seat_is_refused` in [tests/test_tables.py](tests/test_tables.py). The runs: [docs/load.md](docs/load.md) |
| 2 | When many want one seat at the same moment, exactly one gets it | 200 buyers: 100 of 100 races, and 50 of 50 runs through the real service | [race_fixes.txt](results/race_fixes.txt), [big_runs.txt](results/big_runs.txt) |
| 3 | A request that is sent twice books once | 5 equal requests at the same moment: 1 payment, 1 booking | `test_same_key_at_the_same_moment` in [tests/test_booking.py](tests/test_booking.py) |
| 4 | The effect of each change on the speed is shown, also when it is bad | from 77.8 times as many requests to 12.9 percent fewer | [The table below](#what-each-change-did-to-the-speed), made by a script |
| 5 | The service stays correct when Redis is down | Redis stopped in the middle of a sale: 2,500 of 2,500 bookings, 0 errors | [limits.txt](results/limits.txt) |
| 6 | A commit with a failing test does not go live | tried once, on one day: asked 43 times in 21.0 minutes, 0 answers named it | [deploys.txt](results/deploys.txt), and [how a commit goes live](#how-a-commit-goes-live) |
| 7 | Of several seats a buyer gets all or none | 2 buyers want the same 3 seats from two ends: 100 of 100 races right. Two simpler ways: 0 of 100 each | [race_orders.txt](results/race_orders.txt), and `test_the_smallest_number_is_locked_first` in [tests/test_orders.py](tests/test_orders.py) |

## One seat, one winner

**The mistake.** The simple way reads the seat, sees that it is free, and then writes. Two buyers
can both read "free" before one of them writes. In 100 of 100 races, more than one buyer was told
that the seat is theirs ([race_simple.txt](results/race_simple.txt)).

**The fix.** Look and change in one single step. Shortened:

```sql
UPDATE seats
SET hold_id = :new_hold, held_until = clock_timestamp() + interval '2 minutes'
WHERE id = :seat AND NOT booked
  AND (held_until IS NULL OR held_until <= clock_timestamp())
RETURNING held_until;
```

Only one buyer at a time can change a row. The second one waits, and then Postgres checks the
`WHERE` again with the new row. The seat is no longer free, so nothing changes, and the buyer hears
"taken". It is `hold_seat` in [app/booking.py](app/booking.py). Today the rush and the older
addresses for one seat use it. The page always buys through an order, also a single seat.

**The last guard.** If this code were wrong, a `UNIQUE` rule in the database refuses a second
booking of the same seat.

## Several seats, all or none

**Two ways that go wrong.** Two buyers want the same three free seats, one asks for 1, 2, 3 and the
other for 3, 2, 1. With a transaction for each seat, both got only a part in 100 of 100 races. With
one transaction in the order of the request, each waited for the other in 100 of 100 races. That is
a deadlock, and Postgres ended one of them with an error.

**The way of the service.** Everybody locks the smallest number first. Shortened:

```sql
SELECT id, booked, held_until FROM seats WHERE id IN (:seats)
ORDER BY id FOR UPDATE;  -- the rows stay locked until the transaction ends
```

Only then it looks, and if one seat is taken, none is held. 100 of 100 races were right
([race_orders.txt](results/race_orders.txt)). It is `lock_seats` in [app/orders.py](app/orders.py).

![Seats D 5 to 7 are held for 1:59.](docs/seats.png)

*One order on the live page, 1 January 2027.*

**A race alone is not enough here.** A copy without the `ORDER BY` was right in 100 of 100 races too
([entry 84](docs/decisions.md)). So a test checks it without luck: while an order waits for its
smallest seat, its other seats must still be unlocked.

## How it is built

```mermaid
flowchart TD
    visitor([Visitor]) --> page["The page<br>React, GitHub Pages"]
    page -->|asks| service["The service<br>Python, FastAPI, Render"]
    service -->|decides who gets a seat| postgres[("Postgres<br>Neon")]
    service -->|counts for the limits| redis[("Redis<br>Upstash")]
    ci["GitHub Actions<br>all tests"] -->|green| page
    ci -->|green| service
```

How one booking goes:

1. The page loads the seat map. It can be a second old, but Postgres decides, and not the map.
2. The buyer chooses up to 6 free seats of one evening. Nothing is held yet.
3. One request asks for all of them, with a number that the page made. All are held, or none.
   If the answer gets lost, the same number is still the same order.
4. The hold lasts two minutes, by the clock of Postgres. Then the seats count as free again.
5. The buyer confirms. In one transaction the service locks the seats, checks the holds, takes one
   pretend payment and writes a booking for every seat.
6. Every "confirm" carries a key. If the answer gets lost, the same key gets the same answer again,
   and nothing is paid or booked twice.

## What each change did to the speed

In the **rush** 200 buyers want one seat, 70 times. In the **sale** 50 buyers load the map, hold and
confirm. **Browsing** only loads the map.

<!-- Made by load/table.py. Do not change it by hand. -->

| The change | The test | Before | After | In words |
|---|---|---|---|---|
| A copy of the seat map for one second | Browsing | 67.6 per second | 5,263.9 per second | 77.8 times as many |
| A copy of the seat map for one second | The sale | 138.7 per second | 1,140.9 per second | 8.2 times as many |
| Limits | One normal hold beside a greedy client, middle time | 55.4 ms | 8.2 ms | without limits 6.7 times as long. Without the greedy client it is 8.3 ms |
| Limits | The rush | 855.3 per second | 765.2 per second | the price: 10.5 percent fewer |
| The log, the time limits and all later parts | The rush | 744.0 per second | 667.0 per second | slower: 10.4 percent fewer |
| The log, the time limits and all later parts | The sale | 1,018.7 per second | 929.5 per second | no clear difference (8.8 percent fewer) |
| The log, the time limits and all later parts | Browsing | 4,848.9 per second | 4,708.4 per second | no clear difference (2.9 percent fewer) |
| Version 2.0, for a single hold by the older address | The rush | 654.3 per second | 655.8 per second | no clear difference (0.2 percent more) |
| Version 2.0, for a single hold by the older address | The sale | 927.0 per second | 924.4 per second | no clear difference (0.3 percent fewer) |
| An order with one seat, and not a single hold | The rush | 655.8 per second | 763.4 per second | faster: 16.4 percent more |
| An order with one seat, and not a single hold | The sale | 924.4 per second | 805.6 per second | slower: 12.9 percent fewer |
| 15 kept database connections, not 5 and up to 10 extra | The rush | 824.7 per second | 836.6 per second | no clear difference (1.4 percent more) |
| 15 kept database connections, not 5 and up to 10 extra | The sale | 168.7 per second | 161.3 per second | no clear difference (4.3 percent fewer) |
| 15 kept database connections, not 5 and up to 10 extra | Browsing | 69.4 per second | 64.0 per second | no clear difference (7.8 percent fewer) |

All 92 load runs together had 2,521,469 requests and 72,650 bookings, with no wrong answer and no
seat sold twice.

<!-- The end of what load/table.py makes. -->

The rows with version 2.0 and with an order are new, all others are version 1.0 or older. The page
buys with orders. With one seat an order is faster in the rush, where nearly everybody is refused,
and slower in the sale. Why, and the speed with more seats, was not measured. Compare only the two
numbers of one row. "No clear difference" means less than 10 percent, or not in all three rounds.
The later parts are also `/metrics` and the rush: slower in all nine pairs. Everything ran on one
laptop, with a hall of 5,000 seats. The live server is much slower, and with 200 seats the copy
helps less. All runs: [docs/load.md](docs/load.md).

## The rush on a tenth of a processor

The free server has only that. The rule was there before the trial: 20 rushes, one winner each,
every rush within 6 seconds, and every seat map meanwhile within 3.

| Where | Rushes with 50 buyers | Slowest rush | Slowest map |
|---|---|---|---|
| In Docker, with a tenth of a processor | 20 | 3.10 s | 2.18 s |
| On the live server, from the click to the answer | 3 | 3.07 s | 2.49 s |

Each of them had exactly one winner. The slowest live one was the first after a start.

## Three mistakes on the way

- **The trial measured its own health check.** Docker started a program every 10 seconds to ask if
  the service is healthy, on the same tenth of a processor, so 50 buyers broke the rule. The live
  server is asked from outside. A review found the cause, and the trial was repeated with the same
  rule ([entry 65](docs/decisions.md)).
- **A white page behind 79 green tests.** After "Sign up" the page went white in a real Chrome. The
  pretended browser of the tests lacked one function. It never was live. Now CI also uses a real
  Chrome ([entry 59](docs/decisions.md)).
- **A deploy that did not wait for CI.** Render began to deploy a new setting while the tests were
  still running. They were green in the end ([entry 55](docs/decisions.md)).

## How a commit goes live

Work happens on a branch. Main only moves to a commit that was green there. Then CI runs again: lint
and all tests, the page, and the walk in a real Chrome. When all are green, the page and the service
go live by themselves.

**One file is different:** [render.yaml](render.yaml), the settings of the server. Until 31 December
2026 a change of it was deployed at once and did not wait for CI. Since then Auto Sync is off, and
such a change needs green CI and then a click by hand. Nobody has tried it since.

## Run it and its tests

You need Docker, and the ports 8020, 8010, 5434 and 6380 free.

    docker compose up

The page is then at <http://127.0.0.1:8020>, and the addresses of the service are at
<http://127.0.0.1:8010/docs>. `docker compose down` stops everything. The tests of the service, of
the page, and the walk in Chrome (on a Mac, while the service runs):

    docker compose run --rm test
    docker compose run --rm web-test
    ./walk/run.sh

## What does not work, and where it loses

- **Speed.** One Python process does the work, and it is the limit, not Postgres. How many requests
  the live server can answer was not measured.
- **An order** has at most 6 seats, all of one evening. While seats are held, no other one can be
  chosen. If the login ends before the answer is clear, a reload forgets the order.
- **Blocking.** Five accounts can keep all 200 seats of an evening held without paying. One buyer
  can book as many seats as they like, 20 a minute.
- **The limits** do not stop somebody with many internet addresses, and around the edge of two
  minutes twice as many requests get through. With ten wrong passwords a minute, somebody can keep
  the owner of a name from logging in.
- **The payment** is pretended. A real one could not run where it runs now: inside the transaction,
  while the seats are locked.
- **When Postgres hangs** but its computer still answers, up to 15 requests wait until it is back.
  The others get an error.
- **During a rush** a visitor can wait two or three seconds for the seat map. When many people log
  in at once, some are told to try again.
- **Accounts** cannot be deleted, and a forgotten password cannot be replaced. A guest loses sight
  of the bookings when the tab is closed or after one hour. Nobody sees a list of their own holds.
- **Never tried:** a real screen reader, two copies of the service, an attack from outside.
- **Not planned:** real payments, giving a booked seat back, e-mail, a waiting list.

## Read more

- [docs/decisions.md](docs/decisions.md): every decision, with its date and reason
- [docs/load.md](docs/load.md): all measurements. [SPEC.md](SPEC.md): the plan, with its changes
- [docs/testing.md](docs/testing.md): the tests. [docs/api.md](docs/api.md): all addresses
- [docs/safety.md](docs/safety.md): what is protected. [docs/runbook.md](docs/runbook.md): repairs
