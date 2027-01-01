# How the speed was measured

"Entry" means an entry in the [log](decisions.md). Every number here comes from a file in
`results/`, and tests compare them.

## The method

- **The tool** is k6 2.4.0 in Docker. It plays the buyers and reaches the service by its name in the
  network of Docker, never over the internet.
- **The machine** is a laptop: Apple M4, macOS 27.3.1, with 10 processors for Docker. The buyers,
  the service, Postgres and Redis all run on it.
- **Before each run** the tables are set back, the service starts anew, a warm-up of 5 seconds does
  not count, and then come 60 seconds of pause, because this laptop has no fan. The charger is in,
  and Low Power Mode is off.
- **A quiet laptop.** The script waits until the other programs use at most half a processor, and
  the report says how much they used during the run (entry 25).
- **In turns.** Each version runs three times, and the two versions take turns at going first. A
  laptop is not equally fast all day.
- **A run is valid** only with no wrong answer, with exactly the planned bookings, and with a green
  checking script. A run that is not valid is kept, and everything stops. No run was repeated.
- **The middle run** of three counts, with all its numbers.
- **The rule** (entry 24): there is a clear difference only if one version was faster in all three
  rounds, and its middle run has at least 110 percent of the other one. It was written before the
  runs, like the rule of every series.

## The scripts

Their work is fixed in [load/work.json](../load/work.json).

| Script | Work |
|---|---|
| [rush.js](../load/rush.js) | 200 buyers want the same seat at the same moment, and the winner confirms. Then comes the next one of 70 seats |
| [sale.js](../load/sale.js) | 50 buyers load the map of the big hall, hold a seat and confirm it. Every seat is wanted by two of them. In the first series fewer rounds and more different seats (entries 24 and 28) |
| [browse.js](../load/browse.js) | 50 visitors load the map of the big hall for 30 seconds, again and again |
| [login.js](../load/login.js) | 50 buyers log in for 30 seconds, again and again |
| [greedy.js](../load/greedy.js) | One buyer with 50 connections never waits, beside 20 normal buyers |

The big hall has 5,000 seats and exists only for these runs. A buyer holds one seat by the older
address, `POST /seats/{id}/hold`. Only the version `order` of the last series is different: with
`ORDERS=yes` every hold is an order with one seat, `PUT /orders/{number}`.

## The series

| What was compared | Runs | Report | Files | Entries |
|---|---|---|---|---|
| 5 or 15 kept database connections, and logging in | 21 | [load_connections.txt](../results/load_connections.txt) | [results/load](../results/load) | 24 to 26 |
| A copy of the seat map: none, in Redis, in memory | 18 | [seat_map.txt](../results/seat_map.txt) | [results/seat_map](../results/seat_map) | 28, 29 |
| The limits: a greedy client, their price, and Redis that goes away | 17 | [limits.txt](../results/limits.txt) | [results/limits](../results/limits) | 30 to 32 |
| The service before and after its log, its time limits and all later parts | 18 | [stages.txt](../results/stages.txt) | [results/stages](../results/stages) | 70, 71 |
| One seat with version 1.0, with version 2.0, and as an order | 18 | [one_seat.txt](../results/one_seat.txt) | [results/one_seat](../results/one_seat) | 88, 91, 92 |

**Stage 4** was the part of the plan in which the service got its speed and its limits: the kept
connections, the copy of the seat map, and the counting in Redis. The fourth series compares the end
of it with the finished service. In between came the log, the time limits for Postgres, one shape
for errors, `/metrics`, letting go, my bookings and the rush.

**The last series is version 2.0,** and the four before it are version 1.0 or older. Version 1.1
changed only the page. For a single hold by the older address version 2.0 made no clear difference.
An order with one seat had more requests per second than a single hold in the rush, and fewer in the
sale. In the rush 13,930 of 14,000 holds are refused, in the sale half of them. Why an order is
faster there and slower here was not measured. An order with two to six seats was not measured
either.

The table in the [README](../README.md#what-each-change-did-to-the-speed) is made from these files
by [load/table.py](../load/table.py). How to read it:

- Only the two numbers of one row can be compared. The work changed between the series.
- The gain of the copy is the best case. The big hall has 5,000 seats, and everybody asked for the
  same map.
- What held the speed back was the one Python process of the service, and not Postgres.
- In the fourth series the laptop was not always quiet. In four of the 18 runs the other programs used
  more than half a processor. Those runs count, and entry 71 names them.
- In the last series the laptop was loud in one run: with `order` in the rush of round 1 the other
  programs used 0.90 processors. And `now` in the rush of round 1 waited about 80 minutes for a
  quiet laptop after its warm-up. Both count (entry 92).

**Redis goes away.** In the middle of a sale Redis was stopped once and paused once, so that it
hangs. Both times all 2,500 bookings were there, with 0 errors and a green checking script.

**No index is missing.** How Postgres runs the statements that matter is in
[explain.txt](../results/explain.txt) (entry 27). The statements of an order are not in this file.

## The rush on a tenth of a processor

The live server has a tenth of a processor. So the rush was tried in Docker with a tenth of a
processor, 20 times in a row, while a visitor asked for seat maps. The rule was there first
(entry 60): each rush within 6 seconds, each map within 3. All of this part was measured before
version 2.0.

| Who asks if the service is healthy | Buyers | Slowest rush | Slowest map | Rule |
|---|---|---|---|---|
| a program inside | 50 | 6.09 s | 5.48 s | broken |
| a program inside | 40 | 5.99 s | 4.10 s | broken |
| a program inside | 30 | 3.20 s | 2.90 s | kept |
| a request from outside | 50 | 3.10 s | 2.18 s | kept |

**Why there are two kinds.** In the first three trials Docker started a program inside the container
every 10 seconds, only to ask if the service is healthy. That program was paid from the same tenth
of a processor. The live server is asked from outside. So the trial was repeated without that
program, with the same rule and again from 50 buyers down. The proof is in entry 65. The files are
[rush_50.txt](../results/rush_50.txt), [rush_40.txt](../results/rush_40.txt),
[rush_30.txt](../results/rush_30.txt) and [rush_50_outside.txt](../results/rush_50_outside.txt).

**On the live server** the page was opened on 31 December 2026, and the rush was started three
times. Each time exactly one of the 50 got the seat, and nobody was without an answer:

| Rush | The winner had the seat | Last answer | From the click to the answer | Slowest map |
|---|---|---|---|---|
| 1, the first after a start | 1002.5 ms | 2298.6 ms | 3.07 s | 2.49 s |
| 2 | 264.7 ms | 1068.4 ms | 1.34 s | 1.22 s |
| 3 | 281.4 ms | 994.9 ms | 1.26 s | 1.11 s |

The last two columns have the way through the internet in them. Three rushes are a small check and
say little about a bad day ([rush_live.txt](../results/rush_live.txt), entries 67 to 69).

## A small check of the live service

This is no load test, and its numbers do not belong to the table. It was on 30 December 2026. Ten
buyers from one laptop in India used the free server for a minute:
[live_check.txt](../results/live_check.txt).

| | Requests | Middle time | Slowest |
|---|---|---|---|
| Seat map | 80 | 107.2 ms | 501.0 ms |
| Hold | 80 | 121.7 ms | 451.9 ms |
| Confirm | 80 | 122.8 ms | 414.4 ms |

They booked 80 of 80 seats, with 0 errors. The way to the server and back is part of every time:
`/health`, which does no work, took 117.9 ms before and 87.7 ms after. When all ten logged in at the
same moment, 10 got in at the first try, and the slowest one waited 2.74 s.

## Run it yourself

One load run that does not count. It shows its numbers and writes no file:

    ./load/run.sh try rush H

## What this does not show

- How many requests per second the live service can answer. No load goes there. The live server has
  a tenth of a processor, so it is much slower.
- Buyers who think between two clicks. Except beside the greedy client, everybody asks again as soon
  as the answer is there, so most of the waiting time is waiting in line.
- An order with two to six seats.
- Many shows at the same time, or two copies of the service.
- Which part of the later work costs how much. Only all of it together was measured.
