# Decisions

Every decision, with its date and its reason. New entries go at the end. An old entry is not
rewritten: a wrong statement is corrected openly in a new entry. Numbers in brackets, like (2.5), are
tasks in [SPEC.md](../SPEC.md).

## 1. The project, its tools, and what is out (26 December 2026)

**Decided**

- The project is a ticket service for one show. Many buyers want one seat at the same moment, and
  exactly one gets it. Its name is `seat-rush`.
- The service is Python 3.12 with FastAPI. PostgreSQL 16 holds the truth about every seat, with
  SQLAlchemy 2 and Alembic. Redis holds only copies and counters. Tests use pytest, load tests use k6,
  the page uses React, TypeScript and Vite. The service, its database and its tests run in Docker.
- It is hosted on free tiers only: Render, Neon, Upstash and GitHub Pages.
- Out: real payments, giving a booked seat back, e-mail, holding several seats in one go, a waiting
  list, a background worker, several copies of the service. Part 3 of the plan has the full list.

**Why**

- "Who gets the seat?" is a small question with a hard answer. The answer can be tested, and its speed
  can be measured.
- Most of the work is in the backend, the database, and what a service needs to run.
- The budget is zero. What is out would add work, but it would add nothing to the two things that the
  project wants to show.

**Not chosen**

- Redis as the one that decides about a seat. Its copy of the seat map can be a second old.
- A background worker that ends old holds. The free tier has none, so a hold carries its end time.
- Database code with async. The plain way is easier to explain line by line. If the load tests show
  its limit, the limit is written down.
- A fake database for the tests. A race between two buyers cannot be tested against one.
- Big load tests against the free servers. They are too small for real numbers.

## 2. Ten corrections before the first line of code (26 December 2026)

The first plan was read once more, and ten places were wrong or missing. The plan in this repository
already holds the corrections.

| # | Decided | Why | Not chosen |
|---|---|---|---|
| 1 | The show plays every evening, with 200 fresh seats each time. A script makes the evenings in advance (1.5). | A booked seat never becomes free again. Once all are sold, a visitor could only look at a full hall. | One hall with 200 seats. |
| 2 | The number of threads and of database connections is set on purpose. The race test counts how many buyers were inside the database together (2.5). | By default Postgres takes 100 connections, SQLAlchemy opens at most 15, and FastAPI runs 40 plain handlers at a time. So at most 15 of 200 buyers would be inside at once. | The default limits, while calling it "the same moment". |
| 3 | The buyers of a load test log in before the measuring starts (4.2). | Checking a password is slow on purpose. It would hide what an index or a cache does. | Logging in during the measured time. |
| 4 | A change is compared with a run without it from the same day, with pauses between runs (4.3). | A laptop is not equally fast every day, and a hot one is slower. | Comparing Thursday with Friday. |
| 5 | In the load test every buyer has an internet address of its own. The service reads only the part of the header that a visitor cannot fake (4.7). | All buyers of a load test come from one address, so a limit per address would hit them all. And a visitor can write a false address into a header. | One address for all buyers, and trust in the whole header. |
| 6 | The effect of each change is shown, also when it is small or bad (claim 4). | Nobody knows the effect before it is measured. | The claim "each improvement made the service faster". |
| 7 | Render's setting "After CI Checks Pass" is on from the first deploy (1.2). Stage 5 proves it. | The service is live from 28 December. Without the setting, a failing test could go live until 2 January. | Switching it on in stage 5. |
| 8 | At the end of "the rush" the winner lets the seat go (6.6). | The winner's hold blocks the seat for 2 minutes. A second rush in that time would have no winner. | Waiting until the hold runs out. |
| 9 | Lint and tests run inside the image, by the same command everywhere (part 4). | The laptop has another Python version than the image. | Running the tests with the laptop's Python. |
| 10 | Three sentences now say what is true: an internet address is kept for a short time, the counters of `/metrics` live in the process, and the small live check (4.10) uses the free Redis (parts 3, 4, 10 and 12). | The first wording promised too much. | "No personal data is stored", "nothing keeps state inside the process", "load tests never touch the free Redis". |

## 3. The skeleton in Docker (26 December 2026)

| Decided | Why | Not chosen |
|---|---|---|
| Every Python package has an exact version, also the ones that only another package needs. The image installs only what is listed, and the build fails if a listed package needs one that is not there. | Two builds a month apart hold the same Python packages. | Naming only our own packages and letting pip choose the rest. |
| The images have exact versions: Python 3.12.16, Postgres 16.16, Redis 8.4.10. Redis is not the newest one, 8.12. | Upstash, the free host, supports Redis up to 8.4, and not all of it (upstash.com/docs/redis/overall/compatibility, read today). A newer one here could know commands that the live one does not. | Naming an image by its fingerprint. That is stricter, but security fixes for the same version would not arrive. |
| Postgres in Compose has no password. | Only this computer can reach it, and it holds no real data. A password in a public file would protect nothing. The live database gets a real one, kept in the settings of the host. | A password in the Compose file. |
| The tests use the database `seatrush_test`, and number 1 in Redis. They check that themselves. The service will use `seatrush` and number 0, the only number that Upstash has. | Later tests will empty their tables. They must not empty those of the running service. | A second Postgres container only for the tests. It would add one more part to start. |
| Compose builds the images again at every start. | Otherwise it would take the old image after a change, and the tests would be green for old code. | Remembering to add `--build`. |
| A skipped test makes the run red. | It has checked nothing, but the run would look green. | The usual way of pytest, where such a run is green. |

## 4. Correction to entry 1 (26 December 2026)

Entry 1 says that everything that is out would add nothing to the two things that the project wants to
show. That is wrong for several copies of the service: they would test both things harder. They stay
out, but for another reason. A free web service at Render cannot have more than one copy
(render.com/docs/free, read today). How the service behaves with several copies is not built and not
tested.

## 5. CI on GitHub Actions (26 December 2026)

| Decided | Why | Not chosen |
|---|---|---|
| CI runs the same command as the Mac, `docker compose run --rm test`, and then builds the live image. | There is one way to test. | Installing Python, Postgres and Redis on the CI machine. That would be a second way, and the two would drift apart. |
| It runs on every push of every branch, and by hand. | A branch has to be green before main moves. | Only on main. That would be too late. |
| It may only read the repository, and it has no secrets. | A bad package in a test run can then change nothing here and steal no key. | The default rights. |
| On main, every run has a group of its own. | In one group GitHub by default keeps one waiting run and cancels the older one, even when cancelling is switched off. A cancelled run would leave a commit on main without an answer, and the deploy will wait for that answer. | One group for main, also with `queue: max`. There the runs would wait for each other. |
| The checkout action is named by its commit. | A version tag can be moved to other code. | `actions/checkout@v7`. |

What CI does not see: it builds the live image, but it does not start it. In a copy without `uvicorn`
both steps were green, and the live image could not start.

## 6. What a review of the plan changed (26 December 2026)

After the skeleton was built, the plan was reviewed once more. SPEC.md already holds the changes. A
task that moves to another day keeps its number, so the older entries of this log still point to the
right task.

"Tried" means: on this day, in a container that was thrown away. No script in this repository
repeats it, so none of these numbers may go into the README. What stands here about the hosts comes
from their own pages, read on this day. Nothing was tried at the hosts themselves.

**Wednesday 30 December.** It held 11 tasks, which are about 15 small steps, and five hard topics
for one day. Nothing is cut, but some of the work moves:

| Decided | Why |
|---|---|
| The UNIQUE rule (3.3) is made on Monday, with 1.4. | The bookings table is made there. |
| The end of a hold, the first half of 3.5, comes on Monday (1.4, 1.6) and Tuesday (2.4). | Everything after it then has its final form. Otherwise fix A and fix B would be compared before an ended hold counts as free. |
| The checking script (3.9) is built on Tuesday, before 2.5. | The race test needs it. |
| Letting a hold go, the second half of 3.5, and "my bookings" (3.8) come on Saturday 2 January. | The page first needs them on 4 January. |
| Fix B (3.2) is built before fix A (3.1). If the comparison (3.4) is not finished at noon, fix A is dropped. | Of all cuts in part 9, this is the only one that saves time on Wednesday. Fix B is the one that stays in that case, so it comes first. |
| `/metrics` (5.3) is the last task on Saturday. | That day grows from 8 to 10 tasks, and `/metrics` is the first of them that may be cut (part 9). |

**The other changes**

| Decided | Why | Not chosen |
|---|---|---|
| Confirming locks the seat's row, and it writes "booked" into that row (part 4, 3.7). One test lets a hold end while its payment runs. | Tried with Postgres 16.16: a hold ended while its payment ran. One buyer was told "booked" and another one "held", for the same seat. The UNIQUE rule did not help, because only one booking was stored. | Checking the hold and writing the booking in one transaction, as the plan said before. Also not enough: only locking the row. Both were tried, and both times two buyers were told yes. |
| There is a table `holds`. Every hold has an id, an owner and an end (1.3, 1.4). | Confirming, letting go and the checking script all have to name one certain hold. | Only two columns in the seat's row. The next hold would overwrite the one before. |
| Only the buyer who has a hold may confirm it or let it go, with one test for each (3.7, 3.5, 5.7). | The plan did not say it. Any buyer who is logged in could try the numbers of other holds. | Trusting the number in the address. |
| The checking script also reports two holds of one seat at the same moment. It must turn red after the race with the simple hold (3.9). | With the UNIQUE rule on, a second booking is never stored. The number of double bookings is then always zero, also when the code is wrong. | Counting only double bookings. |
| A script sets the tables back before every load run. It refuses every database except the one in Docker (4.2, 4.3). | A booking is final. Every run would start with a fuller hall than the one before, and the runs could not be compared. | Throwing the whole database away before every run. The buyers would have to be made again every time as well. |
| Run 2 changes only the number of database connections. If `EXPLAIN ANALYZE` shows that an index is missing, the index gets a run of its own. If none is missing, the load report says so (4.5). Friday starts with Thursday's last run (4.6). | With two changes in one run, nobody can say which one had the effect. | Indexes and connections in one run. |
| The proof of claim 6 comes before the way back is tried (5.6, then 5.5). | Render's rollback switches automatic deploys off. After it, the red commit would stay away for the wrong reason. | The proof on another branch. Render deploys only main, so it would show nothing. |
| Render, Neon and Upstash are all in Singapore, and Neon gets Postgres 16 (1.1). | The service will ask both stores several times for one booking, so they should be close to it. The tests run on Postgres 16, but Neon takes 18 by itself. Render and Neon cannot change this later. | Mumbai for Upstash. It is closer to India, but Render has no region there, and the way from the service to Redis would be longer. |
| At every start the service also runs the seed script for the small hall (1.5, 1.8). | No task brought the evenings into the live database, and after six months they would have run out. Now every start adds the missing ones. | Running the script from the Mac. It would need the address of the live database there, and somebody would have to remember it. |
| No payment card may be linked to the Render account (1.1, part 12). | Render includes 5 GB of outgoing traffic a month for the whole account. With a card it bills for more. Without a card it sends no bill, but it stops all free services for the rest of the month, so Pune-AQI's API too. | Paying for more traffic. The budget is zero. |
| The settings of the password hash are chosen for the free server (2.1). | With the settings of FastAPI's own example, checking one password takes 64 MB. Eight at once take 512 MB, all the memory that the server has (calculated, not tried). | The settings of the example. |
| The setting `pool_pre_ping` is on (1.4). | Neon closes idle connections after 5 quiet minutes, and without the setting the next request fails. Postgres in Docker does not do this, so the usual tests would not show it. | A request every few minutes that keeps the database awake. It would use up the free hours. |
| Every call to Redis gets a short time limit, and the drill also lets Redis hang (4.6, 4.8). | Tried with the default settings of the Python package: one request waited 5 seconds for a stopped Redis. For one that hangs there was no answer after 12 seconds. | The default settings. |
| The runbook says what to do when Upstash has deleted the free Redis (5.8, part 12). | Upstash does so after about 30 days without requests. | A job that asks it regularly. It would be one more part to look after. |

**Nothing changes** about the show. It plays every evening, as decided in entry 2. This is confirmed
now, because Monday's tables are built on it.

**With a real payment** confirming would have to be different: no row may stay locked while a bank
answers. There the hold would first be made longer, so that it cannot end in that time. We do not
build that. Here the lock is allowed only because the payment is pretended and answers at once.

**One exception from a rule.** Main moves only when CI is green. For 5.6, on Saturday 2 January, one
commit with a failing test is pushed to main on purpose. It is taken back by a normal commit, not by
a force push. It is the only exception.

## 7. CI starts the live image (26 December 2026)

Entry 5 ends with a gap: CI built the live image, but did not start it. This gap is closed.

| Decided | Why | Not chosen |
|---|---|---|
| After the build, CI starts the live image and asks `/health`. The service has about 20 seconds to answer. If it does not, the run is red and shows the log of the container. | An image that can be built may still not start. Without this step, only a deploy would show it. | Starting it with `docker compose up --wait`. That is shorter, but Compose would build an image of its own. This step starts exactly the image from the step before. |

Shown in a copy without `uvicorn`: lint, the tests and the build were green, and the new step was
red. Its log said `uvicorn: not found`.

What the step does not see: `/health` asks neither Postgres nor Redis. And from task 1.8 on, the
service runs the Alembic steps when it starts. Then this step needs a database as well.

## 8. The design of the tables (26 December 2026)

For the tasks 1.3 and 3.3. It was tried on this day in a Postgres 16.16 that was thrown away, with
many buyers at the same moment, and checked against the tasks up to 3.9. No script in this
repository repeats it yet.

**Five rules**

| Rule | Why | Not chosen |
|---|---|---|
| a) One row decides. The seat's own row says whether the seat is free: `booked`, `hold_id`, `held_until`. The statement that decides reads and writes only this row. | Postgres locks rows. If all that decides lies in one row, one lock is enough. | A word like "held" in the row. A hold ends by the clock, and nobody would change the word. |
| b) One clock decides: the clock of Postgres. The service never compares a time with its own clock. | The service and the database run on two computers, and two clocks are never quite the same. | The clock of the service. |
| c) Every hold is a row of its own in `holds`, with owner, start and end. No hold overwrites another one. Letting a hold go only moves its end to now. | Confirming has to name one certain hold, and the checking script needs all of them, also the ended ones. | Deleting a hold that is let go. Nobody could check later what had happened. |
| d) The database guards with UNIQUE rules, whatever the code does. | Code can be wrong. A second booking of a seat has to be impossible also then. | A check in the code alone. |
| e) An evening is a day in India (Asia/Kolkata). It is for sale until it begins. | Render's clock runs on UTC. Between midnight and 5:30 in India it still shows the day before. | The date of the host. |

**Two additions to these rules.** The trial showed that both are needed. Without them the checking
script (3.9) reports two holds at the same moment that never were.

- To b: Postgres can tell the time in two ways. `now()` stands still during a transaction, also
  while it waits for a lock. So a statement that decides about a seat takes `clock_timestamp()`, the
  real time. Statements that only read take `now()`.
- To c: Only a hold that is still alive can be let go. For one that has ended, "now" is later than
  its end. It would become longer, and lie over the hold of the next buyer.

**The tables.** All times are stored with their time zone.

| Table | Columns | UNIQUE |
|---|---|---|
| `buyers` | id, name, password_hash, created_at | name |
| `shows` | id, hall, title, starts_at | hall with starts_at |
| `seats` | id, show_id, row_name, number, booked, hold_id, held_until | show_id with row_name and number |
| `holds` | id (a UUID that the service makes), seat_id, buyer_id, started_at, ends_at | |
| `bookings` | id, seat_id, hold_id, buyer_id, booked_at | seat_id, and also hold_id |
| `idempotency_keys` | buyer_id, key, hold_id, booking_id, status, created_at | buyer_id with key |

- `seats.hold_id` has no foreign key, a rule that says "this row must exist over there". `holds`
  already points to `seats`. Two tables that point to each other are harder to fill and to empty,
  and the checking script (3.9) looks at this pair anyway.
- `status` is the number of the answer, for example 201. Which answers are stored under a key is
  decided with 3.7. Until then `booking_id` may be empty, because a refusal has no booking.
- Every UNIQUE rule is also an index. More indexes come only if a measurement asks for them (4.5).

**Two additions to the plan**

- 3.6: a seat of an evening that has begun cannot be held. Otherwise a page that stayed open over
  night could still sell yesterday's seats. The start stands in `shows`, not in the seat's row. That
  does not break rule a, because the start of an evening never changes.
- 3.9: the checking script also reports a hold that began after the hold that was booked, and a seat
  whose row does not agree with `holds` and `bookings`. Tried: with the confirming of the first
  plan, the check for two holds at the same moment found nothing, because the first hold had already
  ended. The new checks found it.

## 9. How stage 1 is built (26 December 2026)

For the tasks 1.2 and 1.4 to 1.8. "Tried" means the same as in entry 6: in a container that was
thrown away, and not a number for the README.

| Decided | Why | Not chosen |
|---|---|---|
| `render.yaml` describes the live service. Only a commit on main with a green CI run is deployed, and only if it changes something that goes into the live image. | The settings of the host stand in the repository, where everybody can read them. | Setting it up by hand. Later nobody could see what was set. |
| Queries are written out with the tables of SQLAlchemy, without its classes for rows (the ORM). | In this project the statement itself decides who gets a seat. So one has to see what it says and when it is sent. | The ORM. It sends statements at moments that one does not see in the code. |
| The Alembic step is plain SQL. A test compares its tables with those in the code. | It shows exactly what the database gets. | Making the tables from the code. That cannot change a table later. |
| An Alembic step has no way back. | The way back from the first step would delete every booking. A wrong step is repaired by a new one. | A `downgrade` that nobody ever tries. |
| A request takes its database connection inside the function that answers, and gives it back there. | Tried with 100 requests at the same moment, 15 connections and 40 threads. This way all were answered. With `Depends`, 31 to 40 of 100 ended in an error, after waiting 8 seconds. There another thread has to give the connection back, and all threads were waiting for one. | `Depends`, the usual way in FastAPI. |
| The seed for the big hall compares the whole address of the database, before it connects. | The name of the host is not enough. An address can name another host behind a question mark, and that one wins. | Comparing only the host. |
| CI starts the image from the build step with `docker compose up --no-build`. | Compose brings the Postgres. In entry 7 it was not chosen, because it would build an image of its own. With `--no-build` it does not. | `docker run` in the network of Compose. The network has another name in every folder. |
| Every test run builds the tables from nothing. | So each run shows that the steps work on an empty database. | Keeping the tables of the last run. |

Not shown yet: a start on Render, and the Alembic step on Neon.

## 10. Four open questions and two additions (26 December 2026)

Stage 1 left four questions open. They are decided before stage 2 needs the answers. Two additions
protect the traffic at Render: both services of the account, this one and the API of Pune-AQI, share
5 GB a month.

| Decided | Why | Not chosen |
|---|---|---|
| 2.1: "Asha" and "asha" are one buyer. A name is stored in small letters and has 3 to 20 characters: a to z, digits, `-` and `_`. The page asks for a made-up name. | Otherwise somebody could take a name that looks like the name of another buyer. And whoever makes up a name gives us no real one to store. | Every character, and capital letters count. |
| Part 3: the moment when an account was made is stored too. | The table `buyers` has it since entry 8. Without it, the sentence "Nothing else" would be wrong. | Leaving the sentence as it was. |
| 3.9: the checking script also reports a booking whose seat or buyer is not the one of its hold. | The UNIQUE rules do not see it. They only see a seat or a hold that is booked twice. | Trusting the UNIQUE rules alone. |
| 3.7: a hold that was taken before the evening began may still be confirmed after the start. | The buyer was promised two minutes. Only new holds stop when the evening begins (3.6). | Ending every hold at the start of the evening. |
| 4.7: reading gets a limit per internet address too. | One seat map has 9.4 KB. About 530,000 of them use up the 5 GB (calculated). One client that asks without end could stop both services for the rest of the month. | Limits only on logging in, holding and confirming, as the plan said before. |
| 1.6: an answer is compressed when the client accepts it. This is built now. | A seat map then has about 1 KB. If it came later, it would change the speed between two load runs, and nobody could say which change had which effect. | Building it on Friday, with the limits. |
| The strength of the compression is 6, not 9, which the package takes by itself. | Tried with the map of the big hall: strength 9 took 15 to 17 ms, strength 6 about 2 ms, and its answer was less than 4% larger. | The strength that is set by itself. |

## 11. Accounts, and where reading is counted (27 December 2026)

For the tasks 2.1, 2.2 and 4.7. "Tried" means the same as in entry 6.

| Decided | Why | Not chosen |
|---|---|---|
| The password is hashed with Argon2id: 19 MiB of memory, 2 rounds, 1 lane. | A hash is slow on purpose, so that guessing is slow too. These are the smallest settings that OWASP names, and the free server is small. | The settings of FastAPI's example, with 64 MiB. |
| Only 4 hashes run at the same time. A request waits at most 2 seconds for its turn, then it gets 503. | Tried: 40 logins at once took 781 MB, and the server has 512 MB. | No limit. |
| While a login waits for its turn, it does not use a thread. | FastAPI answers from 40 threads. 40 waiting logins would take them all, and the seat map would have to wait too. | Waiting inside the thread. |
| An unknown name and a wrong password get the same answer, and both cost one hash. | Otherwise the login would tell which names exist, by its words or by its time. | An answer at once for an unknown name. |
| The UNIQUE rule decides about a name. The second of two sign-ups gets 409. | Looking first and writing then is the same mistake as the simple hold (2.4). | Looking first whether the name is free. |
| The token is signed with `TOKEN_KEY` by HS256, the only accepted method, and ends after one hour. It holds the id of the buyer and its end. | Whoever may choose the method could choose "none". The token can be read by anybody who has it, so nothing else goes into it. | A table of logins. It would cost a query for every request. |
| Without a `TOKEN_KEY` of at least 32 characters the service does not start. | A short key can be guessed. | A key in the code for the case that none is set. |
| A 422 answer says what is wrong and where, but never repeats what was sent. This holds for every address. | Tried: FastAPI repeats the input, also the password. | Hiding only the field `password`. Somebody may type it into the wrong field. |
| 4.7: reading is counted in the memory of the service. A restart forgets the counts, and that is fine. | Counting in Redis uses up Upstash's free commands: at 100 requests a second, 500,000 are gone in 83 minutes (calculated). | Counting everything in Redis. |

Until 4.7 is built, signing up has no limit per internet address. Somebody could make many accounts.

Signing up does tell whether a name is taken: that is what 409 means. Only the login keeps quiet.

## 12. The rule for the race with the simple hold (27 December 2026)

Written and committed before any race has run, and before its code exists. For the tasks 2.3 to 2.6.

**Correct** means: of the buyers who ask for one seat at the same moment, exactly one gets it, and
the tables show one hold.

**The race.** There are 100 races. In each one, 200 different buyers want one free seat of its own.
Every buyer has an open connection and an open transaction before the start signal. Postgres itself
is asked how many there are, right before the signal. For this, Postgres in Compose allows 250
connections instead of 100.

**The mistake is shown** if at least one race has more than one winner, and the checking script
(3.9) is red afterwards.

**What counts.** Every buyer has one answer: held, taken, or an error. A race with an error, without
a winner, or with fewer than 200 buyers inside is not correct either, and the file says so. No race
is repeated or left out, and every result is written down, also if no race goes wrong. The first
full run of the finished script is the one that is kept.

## 13. What building the accounts showed (27 December 2026)

"Tried" here means: the live image with 512 MiB of memory (537 MB), and waves of 40 logins at once.

| Decided | Why | Not chosen |
|---|---|---|
| The hashes run in 4 threads of their own. | Tried with 2 processors: with "4 at a time" in FastAPI's 40 threads, the service still grew to 533 MB, almost the whole server. A thread keeps the memory of its last hash, and in the end all 40 had some. With 4 threads of their own the highest was 153 MB. | Only counting to 4, in the threads of FastAPI. |
| An error of the database does not show the values of the query. | They would stand in the log, and one of them is the hash of a password. | The default of SQLAlchemy, which prints them. |

Tried with a tenth of a processor, as on the free server, two waves: 9 and 13 of 40 logins got in,
the others got 503. The seat map always answered, but the slowest answer in each wave took 4.3 and
5.5 seconds. The logins do not block it, but they share the same small processor with it.

## 14. The checking script, the simple hold and its race (27 December 2026)

For the tasks 3.9 and 2.4 to 2.6. The rule was entry 12.

**The result**, in `results/race_simple.txt`: in 100 of 100 races more than one buyer was told
"held", and the checking script is red. So the mistake is shown. In most races all 200 buyers won.
This is the worst case on purpose: all start at one signal. It does not say how often it happens to
a real service.

| Decided | Why | Not chosen |
|---|---|---|
| The simple hold and the race are in the folder `race`, which only the test image gets. | The live image cannot run what it does not have. | A switch in the service. A switch can be set wrongly. |
| The full race starts only if all code is committed. | The file names the commit. With other changes on the disk this would be false. | Naming the commit and hoping. |
| In the small race of the normal tests, no number of winners is asked for. The script has to be red exactly if a seat had more than one. Another test shows the mistake with two buyers in a fixed order. | A race depends on luck. A test that needs luck is red one day without a reason. | Asking for more than one winner in a race. |
| More seats sold than exist: counted for each evening, and a booking of a seat that is not there counts too. | Counted over all evenings, the free seats of one would hide the case in another. | One count for the whole table. |
| The seat's row does not agree: also if it names no hold while one is alive, and if its end is not the end of the hold. | The next buyer would then get a seat that somebody holds. | Comparing only the word `booked`. |

What the race does not show: "200 inside" means 200 open transactions right before the signal. The
200 threads share one Python process, so their first queries do not leave in the same instant.

## 15. Four hashes at a time stay (27 December 2026)

| Decided | Why | Not chosen |
|---|---|---|
| Still 4 hashes at the same time. The number is looked at again with the load runs on Friday, 1 January. | Tried with a tenth of a processor, 40 logins at once, two waves each. With 4, 9 and 13 logins got in, and the slowest seat map took 4.3 and 5.5 seconds. With 2, 6 and 6 got in, and it took 3.6 and 2.5 seconds. Two waves are too few to decide on. | 2 at a time, on the word of this small trial. |

## 16. No build filter: the live service follows main (27 December 2026)

Today main moved forward to `cbce712`, with green CI and with changes in `app/`. 15 minutes later the
old version was still live, and GitHub's list of deployments had nothing for this commit. `render.yaml`
had a filter: only changes in certain files, like those in `app/`, start a deploy. The last commit of
the push changed only this log. So Render probably looked at that commit alone and skipped the whole
push. This is likely, not proven.

| Decided | Why | Not chosen |
|---|---|---|
| The filter is gone. Every push to main starts a deploy after a green CI run. | The live service must always follow main. And in 5.6 a commit with a failing test goes to main on purpose. If it changes only a test, the filter would skip it, whatever CI says. The proof of claim 6 would then show nothing. | Keeping the filter and always ending a push with a commit that changes `app/`. Somebody forgets that one day. |

The price: commits with only documents are built too. This project and Pune-AQI share the free build
minutes of one account.

## 17. The rule for comparing the two fixes (27 December 2026)

Written and committed before the comparison runs, and before its code is in this repository. For
task 3.4. One thing has to be said: a small trial on another machine has already shown both fixes
correct, and B faster. So this rule was not written without any knowledge of the result.

**Fix A** locks the seat's row (`SELECT ... FOR UPDATE`), then decides, then writes. **Fix B** is
one `UPDATE` that changes the seat only if it is free, and says whether it did.

**The comparison.** 100 races for each fix, in turns: A, B, A, B. Every race is like the ones of
entry 12: 200 buyers, one new free seat, all 200 inside the database before the start signal. The
time of a race goes from the signal until the last buyer has an answer.

**A fix is correct** only if all of its 100 races are correct as entry 12 says, and the checking
script is green after all races.

**Which one wins**

1. If only one is correct, it wins. If none is correct, the work stops.
2. If both are correct, the one with the lower middle time wins. "Middle" is the median: half of the
   races are faster, half are slower.
3. If the slower middle time is less than 10 percent above the faster one, B wins, because it needs
   fewer steps.

No race is repeated or left out. The first full run of the finished script is the one that is kept.
Only the winner goes into `app/`. The other one stays in `race/`.

## 18. The rule for the big runs (27 December 2026)

Written and committed before they run. For task 3.10. They go through the real service over HTTP:
the live image in its own container, and the buyers in another one. Every buyer has a thread, a
connection and a token before the start signal. A request may take 30 seconds.

| Run | Buyers and seats | How often | A run is correct if |
|---|---|---|---|
| One seat | 200 buyers want the same seat. Who gets it confirms it. | 50 times | One buyer is told "held", 199 are told "taken", one booking. |
| Full hall | 1,000 buyers, 200 seats. Buyer number n wants seat n modulo 200, so 5 buyers want each seat. Who gets one confirms it. | 10 times | 200 are told "held", 800 are told "taken", 200 bookings, no seat twice. |

In both, every "held" is followed by one "booked", no request has an error or runs out of time, the
answers fit the rows in the tables, and the checking script is green after each run. Every failed
request is counted and written down. No run is repeated or left out.

## 19. Holding and confirming (27 December 2026)

For the tasks 3.4, 3.6 and 3.7.

**The comparison**, in `results/race_fixes.txt`: both fixes were correct in all of their 100 races,
and the checking script is green. Fix A needed 121.8 ms for a middle race, fix B 124.4 ms. Here A
was the faster one, unlike in the small trial. The two are less than 10 percent apart, so by entry
17 fix B wins, because it needs fewer steps. Not because it is faster. The buyers are Python threads
on the same machine, so a good part of this time is theirs and not the database's.

**Answers of `POST /seats/{id}/hold`**

| Answer | When |
|---|---|
| 201 | Held, with the id of the hold and its end. |
| 409 | The seat is held or booked. Also if the buyer who asks holds it already. |
| 410 | The evening has begun. Another number than 409, because no other moment will help. |
| 404 | There is no such seat. |
| 401 | No good token. |

**Answers of `POST /holds/{id}/confirm`**

| Answer | When | Kept under the key |
|---|---|---|
| 201 | Booked. The same key gets the same answer again. | yes |
| 402 | The payment was refused. The hold stays as it is, and a new key may try again. | yes |
| 400 | The key is missing, empty or longer than 100 characters. | no |
| 404 | There is no such hold, or it belongs to somebody else. | no |
| 409 | This hold is already booked, and the key is new. | no |
| 410 | The hold has ended. | no |
| 422 | The key was used for another hold. | no |

| Decided | Why | Not chosen |
|---|---|---|
| A new key for a booked hold gets 409, also when the time of the hold is over. | A new key means "pay once more". 201 would look like a second payment, and 410 like "you have no seat". | 201 with the same booking. |
| Only answers after a payment are kept. | Before it nothing has happened, so nothing can happen twice. | Keeping every answer. |
| The key is reserved after the lock and before the payment. | The lock belongs to one seat. The same key for two holds at the same moment would lock two seats and pay twice. The first version did: a test showed it. | Writing the key at the end, with the booking. |
| The clock is read after the last waiting, in a statement of its own. | Postgres reads the clock before it waits for a lock. A hold that ended during the waiting would count as alive. | The clock in the locking statement. |
| The hold must be alive when the payment starts. If it ends while the payment runs, the booking counts. | The lock keeps everybody else out until the end. | Checking again after the payment. Then somebody has paid and has no seat. |

**Not good enough for a real payment.** The payment runs inside the transaction. Meanwhile the
seat's row stays locked and one of 15 database connections is taken, so 15 slow payments would stop
the whole service. And if the service dies after the payment and before the end of the transaction,
the money is gone, the booking is not there, and the key is forgotten. With a real payment there
would be one short transaction that stores the key and marks the hold as being paid, then the
payment outside of any transaction and with the same key, then a second short transaction for the
booking. That needs somebody who cleans up payments that stopped halfway. It is not built.

**A small weakness of fix B.** If the hold of a seat ends while its payment runs, the next buyer
waits for the lock. If that payment is refused, the next buyer gets the seat, but the two minutes
count from before the waiting. Postgres worked out the new end before it waited, and checks again
only if the row has changed. The hold is then too short by the time of the payment. The pretend
payment does not wait, so here this is nothing.

## 20. What three readers found (27 December 2026)

Three readers tried to sell one seat twice, or to confirm an ended hold, by reading the code. None
found a way. What they did find was checked with a test before anything was changed.

**A mistake, and a correction to entry 19.** Its last part says that the weakness of fix B only makes
a hold too short. That is not all. If the evening began while the next buyer waited for a payment that
was then refused, this buyer still got the seat. A test showed it: 201 instead of 410. The reason:
after waiting for a lock, Postgres checks the conditions of an `UPDATE` again only if the row was
written, and a refused payment only locked it. Now a refused payment writes the seat's row once more,
with the same values. The waiting `UPDATE` is then checked again and reads the clock again. `hold_seat`
is still exactly what entry 17 has compared.

What stays: if the payment breaks with an error instead of being refused, the row is not written, and
the weakness is there as before. It needs a payment that takes long and then breaks. The pretend one
does neither.

| Changed | Why |
|---|---|
| Three more rules in the checking script: a booking made before or after the time of its hold, a hold that began after its evening had begun, a stored answer that does not fit its booking. | The script could not see an ended hold that was confirmed, and it did not look at the keys at all. |
| `booked_at` is the moment right before the payment. | Then the hold has to be alive, so the script can compare the two. After the payment the hold may have ended, and that is allowed. |
| The seat's row does not agree: also if another hold began after the end of the one that the row names. | The row would call a held seat free. |
| The tests have a second, later evening, use a key again after another one has booked, and check that a waiting began in time. | With only one evening, a mistake that looks at any evening stayed unseen. |
| The big runs compare every single answer with the tables. | Before, they compared only the sums. Two buyers for one seat and none for another give the same sums. |

**Not changed.** Between reading the clock and starting the payment lies the way from Postgres to the
service. A hold can end in this moment. The lock still keeps everybody else out. And if the connection
to Postgres breaks during a payment, it is like the death of the service in entry 19: the lock and
the key are gone, and the same key would pay again.

## 21. A buyer gets their own hold back (27 December 2026)

This changes one answer of entry 19. There a buyer who asks for a seat that they hold already got 409.

| Decided | Why | Not chosen |
|---|---|---|
| Such a buyer gets 200 with the same hold, as long as it is alive. | The first answer may have been lost on the way. With 409 the seat would be taken for two minutes for the very buyer who holds it. | 201. Nothing new was made. |
| The end never moves. | Otherwise somebody could keep a seat for ever by asking again and again. | Two new minutes at every request. |
| `hold_seat` stays exactly as entry 17 has compared it. Only when it says "not held", a second query looks for the buyer's own hold. It only reads. | The decision about the seat stays in one statement. | One larger statement for both. |
| This comes before the answer "the evening has begun". | A hold from before the start can still be confirmed (3.7). | 410. The buyer would give up a hold that is still good. |
| A seat that the buyer has booked stays 409. | There is no hold any more that could be confirmed. | |

**The big runs are repeated.** Entry 18 says that the first full run is kept. But the code of holding
has changed since then, and a result file has to belong to the code that goes live. So they run once
more on the new commit, and the new file is kept, whatever it says. The old one stays in the history
of the repository, in commit `f642c53`.

**The weakness that stays in entry 20 has a second way.** A confirm has the lock on its seat and waits
for its key, because the same key is being used for another hold. Then it ends with 422 or 410, and no
row was written. So the next buyer who waited for this seat is not checked again. Both were tried in
the review: 201 for a hold, although the evening had begun. This also needs a slow payment, and the
pretend one is not slow. So nothing is repaired now.

## 22. Holding and confirming are live (27 December 2026)

Commit `2dcf939` went live 36 seconds after its green CI run. Then two new accounts tried it with
single requests, on two seats of the last evening in the list. Every answer was as the entries 19
and 21 say.

| Tried on the live service | Answer |
|---|---|
| Hold a free seat, and ask again | 201, then 200 with the same hold and the same end |
| Another buyer asks for this seat, and tries to confirm this hold | 409, 404 |
| Confirm without a key, with a key, with the same key again, with a new key | 400, 201, 201 with the same booking, 409 |
| Two buyers ask for one seat at the same moment | One 201 and one 409 |
| After the two minutes: the seat map, and confirming this hold | free, 410 |

One seat of 10 January 2027 stays booked, because nobody can give a seat back.

This was one pair of buyers, not a race, and no load. The checking script has not yet run against
the live tables (3.11).

**An odd thing.** On this day the first request after a quiet time got the error 502 from Render
twice, at once and not after a minute. The next requests were answered. The likely reason is that
the service was asleep, but this is not proven. The page must not take such an answer for "broken"
(stage 6).

## 23. Stage 3 is finished (28 December 2026)

On 27 December, a little before 22:05 in India, Vaibhav ran `./check-live.sh` against the live tables
(3.11). All ten rules showed 0 cases, and the last line was "GREEN: no rule is broken."

This says little so far. The live tables hold almost nothing: mainly the few holds and the one booking
that our own live check of entry 22 wrote. The script gets a real task only when strangers use the
service.

## 24. The method of the load runs, and the rule for the connections (28 December 2026)

This is written and committed before any run that counts (4.1 to 4.5).

**The question.** The service keeps some database connections open and lends them out. As built (A)
it keeps 5. If they are all lent out, it opens up to 10 extra ones and throws each away after use.
With B it keeps 15 and opens no extra ones. The most at one time is 15 in both. The two numbers are
settings now, `DB_CONNECTIONS_KEPT` and `DB_CONNECTIONS_EXTRA`, with 5 and 10 as the default. So one
image runs both versions, and nothing else is different.

**What we know already.** Vaibhav tried this before on another machine. One rush as built opened
about 800 new connections, and with 15 kept ones none. The rush was a little faster with B. In the
sale and in browsing there was no difference. 5 or 40 kept connections were not better than 15. So B
is not a blind guess, and the result of the rush will hardly be a surprise.

While the scripts were built, small trials ran here too, on battery and with short pauses: one rush
of each version, and a rehearsal of all 21 runs with a tenth of the work or less. As built, one rush
of 60 seats opened 635 new connections. With B, one of 70 seats opened none. No script showed a clear
difference in speed.

Later the rush was tried three more times with each version, on battery and with Low Power Mode on.
A had 532, 351 and 406 requests per second, and B had 350, 365 and 344. The pairs do not agree.
After the last run a program of macOS that analyses photos was using more than one processor. So
these trials say nothing about speed. They show how much this Mac varies, and why the runs that
count need the charger and a quiet Mac.

**The tool.** k6 2.4.0 in Docker, in the same network as the service, with its usage report off. No
load goes to the live service.

**The four scripts and their work.** The numbers are in `load/work.json`. They were chosen with
small trials of A, so that a run takes about 30 seconds, and they do not change any more.

| Script | Work | Known before |
|---|---|---|
| Rush | 200 buyers ask for the same seat at the same moment, and the winner confirms. Then comes the next one of 70 seats | 14,070 requests, 70 bookings |
| Sale | 50 buyers, 18 rounds. Each one loads the map of the big hall, holds a seat and confirms it. In a round they want 40 different seats, so 10 buyers come to a seat that somebody else wants too | 2,520 requests, 720 bookings |
| Browsing | 50 visitors load the map of the big hall for 30 seconds, again and again | no booking |
| Logging in | 50 buyers log in for 30 seconds, again and again | no booking |

In the first version of the rush every buyer was a k6 user of its own. A trial showed that they
drift apart: at one moment they asked for 3 or 4 different seats. Now one k6 user sends the 200
requests together, and the next seat comes only when all answers are there and the winner has
confirmed.

**Before each run.** The tables of the test database are set back, the service is started anew, a
warm-up of 5 seconds loads the map and does not count, and then there is a pause of 60 seconds,
because this Mac has no fan. The charger is in, and nothing else runs. The script refuses to start
without the charger or in Low Power Mode, and the result file says which mode it was.

**The order.** Three runs of each script and version, in turns: A, B, A, B, A, B. In Vaibhav's trial
the same version was 13 percent slower a few minutes later, so all of A first would be unfair.
Logging in is measured only as built. Together these are 21 runs.

**What is counted.** Only the measured requests, not the logins before them. Requests per second are
these requests, divided by the time from the first request to the last answer. 200, 201 and 409 are
right answers where they belong. Everything else is an error, also a request without an answer, and
a map that is not compressed. Every kind of error is counted and shown.

**What the waiting time means.** In the sale, in browsing and in logging in, every buyer asks again
as soon as the answer is there. In the rush, 200 requests arrive together. In both cases most of the
time is waiting in line, so it grows with the number of buyers. It is not the time that one request
needs alone.

**A run is valid** only if there was no error, the number of bookings (and of requests, where the
work is fixed) is the one from the table, and the checking script is green. A run that is not valid
is kept and shown, and everything stops there. No run is repeated.

**A guard for the rush.** `http.batch()` in k6 does not send 200 requests together by itself:
without two options it sends only 6 at once to one server. Then the rush is no rush. Vaibhav saw in
a trial that B then even looked slower than A. Our scripts set both options to the number of buyers.
To prove it in every run, the time of the slowest hold of a wave is divided by the time of the whole
wave. If all are together, the last one waits as long as the wave takes. The middle of these numbers
must be at least 50 percent, or the run is not valid. In Vaibhav's trials it was about 12 percent
with 6 at once and about 100 percent with 200. Here a rush with the default options had 6 percent
and was refused, and the six trials with both options had between 99 and 100 percent.

**The middle run** is the one with the middle number of requests per second. All its other numbers
come from the same run.

**The rule.** B is faster than A in a script only if B has more requests per second in all three
pairs of a round, and the middle run of B has at least 110 percent of the middle run of A. Slower is
the same the other way round. Everything else is "no clear difference".

- If B is clearly slower in any script, A stays.
- Otherwise we take B. If it is not clearly faster, the reason is that it opens fewer connections,
  and not speed.

**What this will not show.** How fast the live service is: it has a tenth of a processor, and its
database is in another machine. How the service behaves when buyers come at their own pace: here
nobody thinks between two requests.

## 25. A quiet Mac for the load runs, and a fair order (28 December 2026)

No run has counted before this entry. It adds three points to entry 24. The rule for A and B stays
as it is, and no run is repeated.

**The other programs are measured.** During every run `load/mac.sh` measures how much processor time
all other programs of the Mac use, without Docker. The result file and the report get only the
number. The names of the busiest ones are shown on the screen and written nowhere, because this
repository is public. If the number of a run is higher than 0.5, the report says so. The run still
counts.

**A run waits for a quiet Mac.** In the small trials of entry 24 the same version had 532, 351 and
406 requests per second. That is far more than the 10 percent that we look for. So after the pause,
before the load starts, the script looks at the Mac for 10 seconds. If the other programs use more
than 0.5 processors, it waits 20 seconds and looks again, as often as needed. The report says how
often it had to wait.

The limit comes from two looks of a minute each. The Mac was not idle: a browser was open and
working. Together the other programs used 0.71 to 1.70 processors. Without the browser it was 0.45
to 0.69 most of the time, and up to 1.04, and a part of that was the drawing of the windows. So a
Mac with closed programs should stay below 0.5, and a Mac in use does not. A really idle Mac was not
measured.

**The order is fair now.** In entry 24 A always came first, so B always got the warmer Mac. Now
round 1 is A, B, round 2 is B, A, and round 3 is A, B. The pairs are still the two runs of one
round.

**A correction: the runs are shorter than entry 24 says.** The work there was chosen so that a run
takes about 30 seconds. Later trials showed that Low Power Mode was on, and it was probably on at
that time too. With it off, the same work as built took 17 seconds in the rush and 16 seconds in the
sale, one trial each. The work stays as it is: it was fixed before, and it was reviewed like this.
So only browsing and logging in take 30 seconds.

**What this does not catch.** A program that begins only after the look. Then the number of the run
shows it, but the run counts. Very short programs that begin and end between two looks are not seen
at all. And the heat of the Mac is not measured.

## 26. The service keeps 15 database connections (29 December 2026)

All 21 runs of entry 24 were valid, with no error, and none was repeated. The report is
`results/load_connections.txt`. These are the middle runs, in requests per second:

| Script | A: 5 kept, 10 extra | B: 15 kept | Difference | Pairs in which B was faster | The rule says about B |
|---|---|---|---|---|---|
| Rush | 824.7 | 836.6 | +1.4 percent | 2 of 3 | no clear difference |
| Sale | 168.7 | 161.3 | -4.3 percent | 2 of 3 | no clear difference |
| Browsing | 69.4 | 64.0 | -7.8 percent | 0 of 3 | no clear difference |

So by the rule B is the default now. **Not because of speed:** it was not faster anywhere by the
rule. The reason is that it opens fewer connections. In the rush A opened 786 to 878 new ones in
each run, in the sale 80 to 110, in browsing 11 to 37, and B opened none.

**What speaks against B.** In browsing B was slower in all three pairs. The middle runs are less
than 10 percent apart, so the rule does not count it. But it is the one script where all pairs say
the same, and it may be real. We do not know a reason. The rule was made before the runs, so it
stays.

**Who is at the limit: the service.** In the rush it used 1.3 processors, in the sale and in
browsing 1.1 to 1.2, although Docker has 10. Postgres used at most 0.32 and k6 0.11. The service is
one Python process, and Python runs its own code on one processor at a time. So more connections
cannot help much. Logging in is different: there the service used 4.2 processors, because 4 hashes
are made at the same time and hashing does not hold up the rest of Python.

**How quiet the Mac was.** The script had to wait before 6 of the 21 runs, 20 times in all. In one
run, rush A in round 1, the other programs used 0.58 processors, which is more than 0.5. In all
others it was 0.28 or less.

**What this does not show.** Whether it matters on the live service. There every new connection goes
to a database on another machine and is encrypted, so opening one should cost more than here. That
was not measured.

## 27. EXPLAIN ANALYZE: no index is missing (29 December 2026)

`load/explain.py` lets Postgres explain the statements that the service really sends. The big hall
is there, 40 buyers hold 720 seats, and all rows are already in the memory. The whole output is in
`results/explain.txt`.

| Statement | How Postgres finds the rows | Time in Postgres |
|---|---|---|
| The map of the big hall, 5,000 seats | index of the seats (show, row, number), already in the right order, so nothing is sorted | 0.452 ms |
| The hold of a free seat | the seat by its primary key, and all 184 shows are read | 0.032 ms, and 0.017 ms for the row in `holds` |
| The hold of a taken seat | the same | 0.005 ms |
| Refused buyer, question 1: own hold? | seat and hold by their primary keys | 0.004 ms |
| Refused buyer, question 2: why not? | the seat by its primary key, and all 184 shows are read | 0.018 ms |
| `/shows`, 14 evenings | index of the shows (hall, start), then the same index of the seats for each evening | 0.294 ms |

**What we see.** Every seat and every hold is found by an index. Only the table of shows is read
whole, because it has 184 rows on 2 pages, and for so little that is the cheapest way. So no index
is missing, and none is changed.

**Where the time of the map goes.** In the middle run of browsing with B the service used 1.14
processors for 64.0 maps in a second. That is about 18 ms of processor time for one map, and
Postgres needs less than half a millisecond to find the seats. Most of the work is in Python: 5,000
rows become objects, then JSON, then gzip. So a copy in Redis (4.6) helps only if it saves this work
too, and not only the question to Postgres.

**A mistake on the way.** In my first try all holds belonged to one buyer. Then Postgres read the
whole table of holds for question 1, and it looked like a missing index. With 40 buyers, as in the
sale, it uses the primary key.

**What this does not show.** Times under load, when statements wait for each other, and times when
the rows are not in the memory. On the live service the way to the database and back is longer than
all these times.

## 28. A copy of the seat map: three versions, and the rule that chooses (29 December 2026)

This is written and committed before any run that counts (4.6).

**Since today the first half of stage 4 is live**, with 15 kept database connections (entry 26).
`/health`, `/shows` and one seat map answered once each.

**The three versions.** The setting `SEAT_MAP_COPY` chooses, so one image runs all three.

| Version | Setting | The seat map |
|---|---|---|
| A | empty | is made anew for every request, as before |
| R | `redis` | a copy in Redis |
| M | `memory` | a copy in the memory of the service |

**What R and M have in common.** The copy is the finished answer, JSON and compressed, because
almost all the time goes into making it (entry 27). For a client that does not accept gzip it is
unpacked. It lives for one second after it was made. Only one request makes a new map at a time, and
the others wait and take the same one. An unknown show answers 404, and nothing is kept. The header
`X-Seat-Map` says `copy` or `new`.

**A change of the plan.** SPEC.md said that the copy is thrown away when a seat changes. It is not.
In a trial of Vaibhav on another machine the sale had about 150 requests per second when every hold
and booking threw the copy away, and about 250 when it simply lived for one second. A map that is a
second old sells nothing twice, because Postgres decides. The buyer of a seat that is already taken
gets 409.

**When Redis is in trouble.** redis-py 8.2.1 can try again and again by itself. In Vaibhav's trials
one question took 4.3 seconds when Redis was stopped, and 7.5 seconds when it hung, even with a time
limit of 0.3 seconds. A trial here showed that this depends on how the client is made:
`Redis(host=...)` tries again, and `Redis.from_url(...)`, which we use, does not. We switch it off
anyway, so that a new version of the package cannot change it. So every question to Redis has a time
limit, is asked only once, and after any error nobody asks for 5 seconds. One line in the log says
when such a pause begins. A refused command counts as an error too, for example when the free limit
is used up. The two time limits are settings, `REDIS_CONNECT_SECONDS` and `REDIS_ANSWER_SECONDS`,
0.3 seconds each, because the live server may need longer ones. The limits of 4.7 will use the same
part, `app/redis_client.py`.

**What is measured.** The sale and browsing, three runs of each version, 18 runs in all. Each
version goes first once: A, R, M in round 1, then R, M, A, then M, A, R. A is measured again, so
nothing is compared with the runs of entry 26. The method of the entries 24 and 25 stays. The
results get a folder of their own, `results/seat_map/`.

**The work.** Browsing stays: 50 visitors for 30 seconds. The sale was chosen again, because it
would be too short with a copy. The fastest version needs at least 10 seconds, and at most half of
the big hall is sold. Now it is 50 buyers, 100 rounds and 25 different seats in every round: 12,500
requests and 2,500 bookings. So every seat is wanted by two buyers. With 40 different seats, as
before, half of the hall is sold after 62 rounds. In trials with Low Power Mode on that took 16
seconds with M. Without this mode the Mac was almost twice as fast in entry 25, so it would have
been less than 10.

**A run is also not valid** if A had a copy, if R or M had none, or if Redis failed during the run.

**The rule.** "Clearly faster" means the same as in entry 24: more requests per second in all three
pairs of a round, and at least 110 percent in the middle runs.

- If neither R nor M is clearly faster than A in browsing, A stays.
- Otherwise M is taken, unless R is clearly faster than M in the sale or in browsing. The reason: M
  has fewer parts. It needs no network, no time limit and no command of the free Redis, and nothing
  happens to the map when Redis is down.

After the runs the other versions are taken out of `app/`. The history keeps them. If M is taken,
Redis stays in the project for the limits.

**What we know already.** Vaibhav's trial on another machine already pointed to M. Browsing had 26
requests per second with A, 1,083 with R and 2,026 with M. The sale had 61, 247 and 237. One trial
of each version here, on battery and in Low Power Mode, pointed the same way in browsing: 34, 1,951
and 2,835. In the sale R had 509 and M 532. A rehearsal of all 18 runs with tiny work, also in Low
Power Mode, would have chosen M.

**What this will not show.** Many shows at the same time: every visitor asks for the same map, and
that is the best case for a copy. Two copies of the service: then M would have two maps, but only
one copy of the service is planned. And the live service, where Redis is on another machine.

## 29. The copy of the seat map lies in the memory of the service (29 December 2026)

All 18 runs of entry 28 were valid, with no error, and none was repeated. The report is
`results/seat_map.txt`. These are the requests per second:

| Script | Version | Round 1 | Round 2 | Round 3 | Middle time of the map, middle run | Maps made anew, middle run |
|---|---|---|---|---|---|---|
| Sale | A, no copy | 149.2 | 138.7 | 137.7 | 379.4 ms | 5,000 of 5,000 |
| Sale | R, in Redis | 1,107.2 | 1,089.0 | 1,086.0 | 22.8 ms | 12 of 5,000 |
| Sale | M, in memory | 1,159.9 | 1,140.9 | 1,130.8 | 19.5 ms | 11 of 5,000 |
| Browsing | A, no copy | 68.3 | 67.6 | 64.2 | 721.3 ms | 2,070 of 2,070 |
| Browsing | R, in Redis | 3,609.8 | 3,609.5 | 3,593.3 | 13.0 ms | 30 of 108,371 |
| Browsing | M, in memory | 5,253.4 | 5,263.9 | 5,315.3 | 8.7 ms | 30 of 157,943 |

**What the rule says.** Both copies are clearly faster than A. R is not clearly faster than M
anywhere: in browsing it is clearly slower, and in the sale there is no clear difference (4.5
percent). So M is taken. The setting `SEAT_MAP_COPY` and the versions A and R left `app/`. Commit
`3243f96` still has them. `app/redis_client.py` stays for the limits of 4.7. Until then nothing in
the service asks Redis.

**What speaks against this choice.**

- The map can be a second old. A buyer who has just taken a seat may still see it as free for a
  moment, and somebody else may click on a seat that is gone and get 409. That would be the same
  with Redis. The page (stage 6) has to show the buyer's own hold from the answer to the hold, and
  not from the map.
- `/shows` counts the free seats anew every time. So for a second its number may not fit the map.
- With two copies of the service each one would make its own map, and two visitors could see
  different ones. With Redis they would share it. Only one copy of the service is planned.
- After a restart there is no copy. The first visitor waits for a new one, as before.

**Who is at the limit now: still the service.** It used 1.3 processors in the sale and 1.06 in
browsing. Postgres used at most 0.25, Redis 0.06 and k6 0.39.

**How quiet the Mac was.** The script never had to wait. During the runs the other programs used
0.03 to 0.29 processors.

**What this does not show.** These numbers are the best case: all visitors want the same map, and it
is a big one with 5,000 seats. An evening on the live service has 200 seats, so a new map costs less
there and the copy saves less. When visitors look at many evenings, there are more new maps. And the
live service was not measured.

## 30. The limits, and what happens without Redis (29 December 2026)

This is tasks 4.7 and 4.8, and `/ready` from 5.2. The copy of the seat map (entry 29) is live since
today. Asked twice within a second, the live service said `new` and then `copy`.

**The numbers**

| What | For one buyer or one name | For one internet address | Window |
|---|---|---|---|
| Signing up | | 20 | 10 minutes |
| Logging in | 10 for a name | 30 | 1 minute |
| Holding | 20 for a buyer | 120 | 1 minute |
| Confirming | 20 for a buyer | 120 | 1 minute |
| Reading: `/shows`, everything below it, and `/me` | | 120 | 1 minute |

- A person who chooses seats needs a few holds a minute, not 20. A program needs hundreds.
- The numbers for an address are higher, because a whole hostel or a mobile network can be behind
  one address.
- 20 new accounts in 10 minutes are enough for a group of friends. A new account means one hash,
  and a hash is the most expensive thing that the service does.
- `/me` is counted as reading, because it asks Postgres too.

**How it counts.** In fixed windows: every minute begins at zero. The number of the window is part
of the counter's name, and every counter ends with its window. All counters of one request go to
Redis together, in one transaction, so no counter can stay without an end. Reading is counted only
in the memory of the service: there it costs almost nothing, and Redis has a monthly limit. **The
weak side:** around the edge of two windows twice as many can get through, 20 in the last second of
one minute and 20 in the first second of the next. A sliding window would not allow that, but it
needs more commands and is harder to explain. Here the exact number is not important.

**A refusal** is 429 with a sentence and `Retry-After`, the seconds until the window ends. The check
comes before the hash and before Postgres.

**A refused client waits one second before it gets its 429.** Vaibhav measured why. One client with
50 connections that never waits asked beside 20 normal buyers. The middle time of a normal hold was
6 ms without the greedy client, about 130 ms with it and without limits, about 80 ms when it was
refused at once, and 6 ms when the refusal came after one second. Refused at once, it only asked
more often: about 1,000 times per second instead of 380. With the wait it was 53. The wait takes no
thread. At most 200 clients wait at the same time, and the others are refused at once.

**Who is over a limit is remembered** in the memory of the service until the window ends, and Redis
is not asked again. In Vaibhav's trial the greedy client caused about 100,000 commands in 25 seconds
without this, and about 1,000 with it. The free Redis gives 500,000 a month. It remembers exactly
who was over: for a buyer the token as it was sent, and not the address. When the address was
remembered, all 138 holds of the normal buyers behind the same address were refused.

**The address of a visitor.** The setting `CLIENT_ADDRESS_HEADER` names the header that has it.
Without the setting it is the address of the connection. On Render it is `CF-Connecting-IP`. Others
have measured that Cloudflare sets it and refuses a forged one. Render does not document this, so it
is tested live before we rely on it. `X-Forwarded-For` is never read, because anybody can write into
it, and uvicorn is told not to read it either. If the setting is there and the header is missing,
nothing is counted per address, and the log says so once. Otherwise all visitors would share one
counter. With IPv6 one visitor has very many addresses, so the first 64 bits count as one.

**No address in the log.** uvicorn writes a line for every request, and it began with the address of
the connection. That part is gone. An address is kept at most until its window ends, so for at most
ten minutes. In the memory of the service a timer removes it, also when nobody asks.

**When Redis is down the limits do not open.** This changes the plan (4.8 in SPEC.md said "the
limits are open"). The service counts in its own memory until Redis answers again. That code is
needed for reading anyway. When Redis goes away or comes back, the counting begins again at zero, so
in that minute twice as many can get through. Redis has eight threads of its own: if it hangs, the
threads that make the seat map stay free.

**`/ready`** came earlier than planned, because otherwise nobody would notice that Redis is down. It
says for Postgres and for Redis if they answer: 200 if both do, 503 if one does not. The answer is
kept for 10 seconds. The host still asks `/health`: a restart does not repair Redis.

**On the live server** a question to Redis may take longer, because it has a tenth of a processor: 2
seconds for connecting and 1 second for an answer, in `render.yaml`. It is not live yet.

**What speaks against this**

- **Somebody can lock another person out.** Who sends ten wrong passwords a minute for a name uses
  up the limit of that name, and its owner cannot log in during that minute. Without the limit,
  somebody could try many passwords. A token that is already there goes on working.
- Who uses many addresses is not stopped. That needs protection in front of the service.
- Many buyers behind one address can use it up together. Then all of them wait for the next minute.
- Requests that are refused before any real work are not counted: a hold without a good token, a
  login with a wrong form, an unknown address of the service. `/health` and `/ready` have no limit.
- Every counted request costs about six commands. So the free Redis is enough for about 80,000
  logins, holds and confirmations a month. After that Redis refuses, and the service counts in its
  memory. `/ready` costs at most one command in 10 seconds.
- The memory of the service is lost at a restart, and with it who was over a limit.

## 31. The method: the greedy client, the price of the limits, and the drill (29 December 2026)

This is written and committed before any run that counts. The method of the entries 24 and 25 stays:
a fresh service and the same rows before every run, a warm-up, a pause, a quiet Mac with the charger
in and Low Power Mode off. No run is repeated. A run that is not valid is kept, and everything
stops. The results go to `results/limits/`, and the report to `results/limits.txt`. There are 17
runs.

**1. Do the limits do their work?** Nine runs of `load/greedy.js`.

| Version | Greedy client | Limits |
|---|---|---|
| G0 | no | yes |
| G1 | yes | no |
| G2 | yes | yes |

- The greedy client is one buyer with 50 connections. For 32 seconds they ask to hold seats, one
  after the other, and never wait. It goes round and round through 1,000 seats that nobody else
  wants.
- Beside it 20 normal buyers buy 8 seats each: they load the map, wait 1 second, hold, wait 1
  second, confirm, and wait 1.5 seconds. So there are 160 normal holds and 160 bookings in every
  run.
- Three of the normal buyers are behind the same internet address as the greedy client. The others
  have an address of their own.
- Order: G0, G1, G2, then G1, G2, G0, then G2, G0, G1. Each version goes first once.
- **The rule:** the limits do their work if in G2 no normal buyer is refused, and the middle time of
  a normal hold is at most twice the one of G0. For each version the run with the middle one of the
  three times counts. If not, we stop, and Vaibhav decides.
- A 429 for a normal buyer is a wrong answer, so such a run is also not valid.

**2. What do the limits cost?** Six runs of the rush: O without limits, and H with limits so high
that nobody is refused. In H every hold and every confirmation is counted in Redis. Order: O, H,
then H, O, then O, H. There is no rule. The limits stay, and we write down the price.

**3. The drill.** Two runs of the sale, with limits like in H. As soon as half of the 2,500 bookings
are there, Redis goes away and does not come back during the run. In S it is stopped. In P it is
paused: its connections stay open, but it never answers. Each is done once, because this is not
about speed. The run is valid if every answer is right, all 2,500 bookings are there, the checking
script is green, and the log of the service says that Redis failed. We write down the slowest
request and what the service logged.

**A run is also not valid** if it did not measure its version: a greedy client in G0 or none in G1
and G2, a refusal in G1 or none in G2, questions to Redis in O, fewer commands than requests in H,
or a Redis that went away too late in S and P.

**The setting `LIMITS`** is only for these runs: `off`, or `high` for a million times higher. The
live service does not have it. In the other load runs and in the big runs every buyer has an address
of their own, and the limits are `high`, because those buyers ask far more often than a person.

**What we know already.** Vaibhav's trial is in entry 30. Here each version ran once as a trial, on
battery and in Low Power Mode, so slower than the runs will be:

- The middle time of a normal hold was 7.5 ms in G0, 106 ms in G1 and 10.0 ms in G2. No normal buyer
  was refused. By the rule the limits would do their work.
- The greedy client asked about 505 times per second in G1 and 51 in G2.
- The rush had 473 requests per second in O and 421 in H. The first trial of O was spoiled, because
  the Mac went to sleep in the middle, and it was done again.
- The drill was right both times: 2,500 bookings, no error, the check green. The slowest request
  took 266 ms with Redis stopped and 513 ms with Redis paused. The log had three lines "Redis
  failed" each time.

**What this will not show.** The live service, where Redis is on another machine and the time limits
are longer. A greedy client with many addresses or many accounts. A Redis that comes back during a
run. And real people, who do not think for exactly one second.

## 32. The limits do their work, and what they cost (29 December 2026)

All 17 runs of entry 31 were valid, with no wrong answer, and none was repeated. They ran on commit
`5068809`. The report is `results/limits.txt`.

**The greedy client.** The middle time of a normal hold, in milliseconds:

| Version | Round 1 | Round 2 | Round 3 | Middle | Greedy client, requests per second | Redis commands |
|---|---|---|---|---|---|---|
| G0, without it | 8.4 | 8.3 | 7.6 | 8.3 | 0 | 2,079 to 2,080 |
| G1, with it, no limits | 55.9 | 54.2 | 55.4 | 55.4 | 927.4 to 932.6 | 18 to 19 |
| G2, with it and with limits | 8.2 | 8.2 | 8.5 | 8.2 | 49.8 to 50.7 | 2,396 to 2,559 |

**What the rule says.** No normal buyer was refused, and G2 has 0.99 times the time of G0. Twice was
allowed. So the limits do their work. That G2 is a little faster than G0 means nothing: the runs of
one version differ by more than that.

**The price.** The rush without limits had 858.1, 853.3 and 855.3 requests per second, and with every
request counted in Redis 765.2, 765.2 and 758.6. In the middle runs that is 10.5 percent fewer. The
rounds 1 and 2 with limits look the same, but they are two different runs (765.21 and 765.17).

**The drill.** Redis went away in the middle of the sale and did not come back during the run.

| Redis | Gone after | Bookings | Errors | Checking script | Slowest request | Log of the service |
|---|---|---|---|---|---|---|
| stopped | 1,338 bookings | 2,500 of 2,500 | 0 | green | 142.3 ms | 2 times "Redis failed (ConnectionError)" |
| paused | 1,277 bookings | 2,500 of 2,500 | 0 | green | 413.3 ms | 2 times "Redis failed (TimeoutError)" |

When Redis hangs, a few requests wait for its time limit of 0.3 seconds. Then nobody asks it for five
seconds.

**How quiet the Mac was.** The script had to wait once, before round 2 of G0, because a program of
macOS was busy. During the runs the other programs used 0.04 to 0.40 processors.

**What speaks against the limits**

- They cost about a tenth of the speed when many people hold at the same time, and every hold and
  confirmation now needs a second server. On the live service Redis is further away, so there it may
  cost more.
- The greedy client still got what the limit allows: 20 holds in every minute. It is slowed, not
  shut out.
- The slowest 5 percent of the normal holds began at 14.7 to 26.3 ms in G2, and at 12.1 to 14.4 ms
  in G0. So a few buyers may notice a little.
- What entry 30 says stays true: somebody can block the login of another name, many addresses are
  not stopped, and around the edge of two windows twice as many get through.

**What this does not show.** Everything ran on one laptop. The live service has a tenth of a
processor and longer time limits for Redis. The drill was done once each, so its slowest times are
examples and not limits. Nobody tested a greedy client with many addresses, or a Redis that comes
back during a run. Whether the header with the address can be trusted on Render is tested later.

## 33. The limits are live (30 December 2026)

Commit `3ee7eaf` is live since this morning, with the limits, `/ready`, the header for the address and
the longer time limits for Redis (entry 30). `/ready` answered 200: Postgres and Redis both answer.
`/health`, `/shows` and two seat maps answered 200 too, and the second map was a copy.

**What this does not show.** No limit was reached on the live service. It is also not tested yet
that Render really gives the visitor's address in `CF-Connecting-IP`, and that nobody can forge it.
Until then we do not claim that the limits for an address work there.

## 34. The limit for an address works on the live service (30 December 2026)

Entry 30 left open if Render really gives the address of the visitor in `CF-Connecting-IP`, and if
somebody can forge it. Today it was tested with one laptop and one phone, on `/shows/1`. No address
was written down.

| Who asked | What happened |
|---|---|
| The laptop, 125 requests in 18 seconds | 120 got the show. Number 121 was the first that was refused, with 429. |
| The laptop over the limit, with a false `X-Forwarded-For`, `X-Real-IP`, `True-Client-IP` or `Forwarded` | 429 each time. The false headers did not help. |
| The same laptop with a false `CF-Connecting-IP` | 403 with "error code: 1000". That is no answer of our service, so the request was stopped in front of it. |
| A phone with mobile data, while the laptop was refused | Got the show every time. |
| The same phone in the WiFi of the laptop | Was refused too: one network is one address. |

The phone was looked at between 09:53:30 and 09:55:33. In this time the laptop got 429 again and
again, except in the first seconds of every minute, when the limit begins anew. A first try with the
phone came too late, after the requests of the laptop had ended, and was repeated.

So the live service tells visitors apart, and they do not share one counter.

**What this does not show.** Only one laptop, one phone and one network of a phone company were
tried, and the laptop only over IPv4. The other limits were not reached on the live service. Render
does not document the header, so it can change without a word. If it goes missing, the log says so
once, and nothing is counted per address (entry 30).

## 35. A small check of the live service, and four hashes stay (30 December 2026)

**The check (4.10).** Ten new accounts, `live-check-01` to `live-check-10`, used the live service
for a little more than a minute. It is the only exception from the rule that no load goes there, and
Vaibhav allowed it. The script is `load/live_check.py`, and it was committed before it ran. The file
is `results/live_check.txt`.

- 80 of 80 seats were booked, each once, with no error.
- The middle times: 107.2 ms for the map, 121.7 ms for a hold and 122.8 ms for a confirmation. The
  slowest took 501.0, 451.9 and 414.4 ms.
- `/health`, which does no work, took 117.9 ms before and 87.7 ms after. So most of these times is
  the way to the server and back.
- All ten logged in at the same moment. All got in at the first try, and nobody got 503. The slowest
  one waited 2.74 seconds.
- The seats are in the last evening on sale, 30 June 2027. The accounts and the bookings stay in the
  live tables, because nobody can delete an account or give a seat back.

**Four hashes at a time stay.** Entry 15 promised another look.

- Ten logins at the same moment all got in on the live server. With 2 turns instead of 4, more of
  them would have to wait in line, and who waits longer than 2 seconds for a turn gets 503. In the
  trial of entry 15 fewer got in with 2: 6 and 6 of 40, and not 9 and 13.
- Since entry 30 one address may log in only 30 times a minute. So a crowd of logins from one place
  is rarer.

**What speaks against it**

- In entry 15 the slowest seat map was faster with 2 hashes: 3.6 and 2.5 seconds, and not 4.3 and
  5.5. This check did not load a seat map during the logins, so it says nothing about that.
- A login took up to 2.74 seconds with only ten people. With more at once, some will get 503.
- Many logins from many addresses are not stopped by the limits.
- This is one wave of ten, and 2 was not tried on the live server.

**What the check does not show.** How many requests per second the live service can answer, and how
it behaves with more than ten people. The checking script was not run on the live tables afterwards.
The answers and the seat map fit together, and that is what the script compared.

## 36. The table in the README comes from a script (30 December 2026)

`load/table.py` makes it from the files in `results/load`, `results/seat_map` and `results/limits`
and writes it between two marks. A test makes it again and compares it letter by letter (4.9). The
words follow the rule of entry 24, so "no clear difference" stays, also where the middle runs are up
to 7.8 percent apart. "Times as many" is rounded down. The live check stands apart from the table,
because it was measured on another machine and with other work.

With this, stage 4 is done.

## 37. Letting a hold go (30 December 2026)

Task 3.5, `DELETE /holds/{id}`. Like confirming it is one transaction: it locks the seat's row, and
only then reads the clock of Postgres. Then the end of the hold moves to now, in `holds` and in the
seat's row (entry 8, c).

| Answer | When |
|---|---|
| 204 | The hold is let go. Also if it had already ended, and then nothing changes. |
| 404 | There is no such hold, or it belongs to somebody else. |
| 409 | It is booked, and a booking is final. |

- The same request twice does no harm, and an old one never touches the hold of the next buyer.
- The limits are those of holding, 20 a minute for a buyer and 120 for an address, with counters of
  their own.
- If letting go and confirming come at the same moment, exactly one works. A test tries it 40 times.

**A new rule for the checking script:** a hold that is longer than two minutes, or that ends before
it begins. In a trial of the review an ended hold was let go by mistake and became too long, and the
script stayed green. Some old tests had pretend holds of 2 minutes and 59 seconds. The service never
makes such holds, so they are shorter now.

**What it changes for others.** A buyer can let a seat go and hold it again at once, and so get two
new minutes. Entry 21 says that the end never moves. That is still true for one hold, but not for
the seat. In between somebody else can get it.

## 38. My bookings, and no new table step (30 December 2026)

Task 3.8, `GET /me/bookings`: the newest first, at most 200, and `more` says if there are others. It
counts as reading.

**There is no index for it.** In a trial of the review with all 36,600 seats sold, the query took
2.4 ms without one. And a new table step would block the way back. When the tables were one step
newer than the code, the service did not start: "Can't locate revision identified by '0002'". So
after a step, an older version cannot simply be started again. The runbook needs this (5.8).

## 39. One shape for errors, time limits, and settings (30 December 2026)

**Every error** has `detail`, a sentence for people, `code`, a fixed word for the page, and
`request`, the number of the request. All code words stand in `app/errors.py`. A 422 also has
`fields`: where the mistake is and what kind it is. The message of pydantic is left out, because for
a wrong id it names a character of what was sent. `/ready` keeps its own answer.

**When Postgres is slow or away** a buyer gets 503 with `Retry-After: 5`. Before, it was 500 as
plain text, with about 190 lines in the log for each request (trial of the review).

| Limit | Seconds | Setting |
|---|---|---|
| One statement | 5 | `DB_STATEMENT_SECONDS` |
| Waiting for a free connection | 5 | `DB_WAIT_SECONDS` |
| A cut way is noticed | about 10 | none |

- They are only for requests. The table steps, the evenings at the start and the checking script may
  take longer.
- The limit for statements is set with `SET LOCAL` in every transaction. Our address at Neon may go
  through a pool, and a pool does not take such a setting for a whole connection. The price is one
  more question to Postgres in every transaction: about 8 percent in the rush, in a trial of the
  review.
- It is for one statement, not for a whole request. A request with several slow ones can take
  longer.
- **After a 503 at "confirm" the buyer does not know if the seat is booked.** The answer may have
  been lost after the booking was stored. The same request with the same key gives the right answer.

**`/health`** needs no thread any more. In a trial of the review Postgres hung, 60 requests came,
and `/health` did not answer. The host would have restarted the service, although `render.yaml` said
that this cannot happen. Now it also names the commit that runs.

**A mistake that was found on the way.** The error "Please log in" was one object, made once and
raised for every request without a good token. Python hangs the places of every raise onto the
object: after 1,000 raises there were 2,000. So the memory grew with every such request, and nothing
gave it back until a restart. The same was true for the error about a key of another hold. Both are
live since stage 3 and stage 2. Now each request gets a new object, and a test looks for errors that
are made once for all.

## 40. The log (30 December 2026)

Task 5.1. One line of JSON for each request: time, number, method, pattern of the address, status
and milliseconds. The line of uvicorn is gone, because it showed the whole address, for example
`/me?token=...`.

- The pattern is written, like `/shows/{show_id}`, and never the address. If nothing fits, it says
  `unknown`. The page `/docs` of FastAPI has no pattern either, so it is `unknown` too.
- The method is written only if it is a usual one. A visitor can send any word there.
- The number is made by the service and is in the answer as `X-Request-ID`. A number that a visitor
  sends is not taken.
- A good answer of `/health` writes no line, because the host asks all the time.
- An unexpected error adds its kind and the places in our code, but not its text. In a trial of the
  review the text of a database error showed a whole row with the hash of the password, although
  `hide_parameters` is on. If Postgres does not answer, only the kind is added.
- It is a plain ASGI class around everything. In a trial of the review it was at least as fast as
  the line of uvicorn. With `@app.middleware("http")` browsing lost about a quarter of its speed.

The warnings about Redis and about a missing header stay plain text.

## 41. `/metrics` (30 December 2026)

Task 5.3. For each method, pattern and status: how many requests, and all their seconds together,
since the service started. It is small, so it stays. It counts as reading, and everybody can read
it, because it names nobody.

- Holds won are 201 at `/seats/{seat_id}/hold`, and lost ones 409. 429 is a refusal by the limits.
- **Bookings can only be read roughly.** The same confirm with the same key answers 201 again, and
  that counts again. The exact number is in the tables.
- The seconds of a 429 contain the wait of one second. After a restart all numbers begin at zero.

## 42. The drill with Postgres, and two trials (30 December 2026)

In Docker, on battery. 60 requests came at the same moment, 30 for `/shows` and 30 to hold a seat,
while Postgres was away for about 30 seconds. `/health` was asked all the time. The scripts of this
drill are not in the repository, so these numbers are a trial.

| Postgres | What the 60 got | After | In the log |
|---|---|---|---|
| Stopped | 60 times 503 | at most 0.09 s | `OperationalError` |
| Paused | 45 times 503 | 5.0 to 10.0 s | `TimeoutError`: no free connection |
| | 15 times the right answer | 28.7 s, when Postgres was back | |
| Taken out of the network of Docker | 60 times 503 | at most 0.06 s | `OperationalError` |
| Its network card switched off before the requests | 60 times 503 | 5.0 to 15.5 s | `TimeoutError` or `ConnectionTimeout` |
| The card switched off while 15 requests waited for an answer | 34 times 503 | 5.0 to 10.4 s | `TimeoutError` or `OperationalError` |
| | 26 times the right answer | at most 0.08 s, before the card was off | |

`/health` always answered, in 0.01 seconds at most. Each 503 was one line in the log. When Postgres
was back, the first request got a good answer at once, and the next 60 too. The checking script was
green after every part.

**The weakness that stays.** If Postgres hangs but its computer still answers, the requests that
already have a connection wait until it is back. Here that were 15, one for each connection. The
time limit for statements does not help, because Postgres itself has to keep it. The keepalives do
not help either, because Linux on the other side still answers. The other requests get 503. We do
not build around it.

**Taking Postgres out of the network was not enough as a test.** Docker reports at once that nobody
is there. Only with the network card off the packets vanish without a word, and only then the
settings for a cut way have something to do.

**Two trials with load**, one each, on battery and in Low Power Mode, so they say nothing about the
speed: the rush had 14,070 requests and 70 bookings, the sale 12,500 and 2,500. No answer was wrong,
so the time limits refused no normal buyer.

**What this does not show.** The live service, with Neon and its pool. What the log lines and the
time limits cost was not measured by the method of entry 24.

**Not live yet.** All of the entries 37 to 42 is on the branch `stage-5` and waits for a review.

## 43. A wrong statement in entry 39, and the price of stage 5 (30 December 2026)

**Wrong was:** "the memory grew with every such request, and nothing gave it back until a restart."
The live service never had this problem. Python does hang the places of every raise onto an error
object. But Starlette 1.11.2 empties the object after every answer: `exc.__traceback__ = None` in
`starlette/_exception_handler.py`. The 2,000 places after 1,000 raises came from a trial without the
web framework.

The review found this. With 60,000 requests without a token to the code of `7ac2c8a`, its memory
stayed at 108 MB. The same check here: 82 MB after the first request and 82 MB after 60,000, and no
place was left on the object. The message of the commit `68370c4` has the same wrong statement, and
it stays, because pushed commits are not rewritten.

Each request still gets a new object. So we do not depend on what the framework does.

**What stage 5 costs, as a trial of the review.** Against `7ac2c8a` it was slower: about 7 percent
in the rush, about 2 percent in browsing, and between 3 and 18 percent in the sale. That computer
was not quiet, so these numbers do not count. The real price is measured once before v1.0: the final
code against `7ac2c8a`, by the method of entry 24 (task 7.5).

## 44. The rule for the broken commit (30 December 2026)

This is written and committed before the test (5.6).

**The question.** Does a commit with a failing test stay away from the live service? Render waits
for CI by its setting "After CI Checks Pass". Until now nobody has seen it refuse something.

**The test.** One commit with one test that fails on purpose, and nothing else, is pushed to main.
Lint stays green, so it is really the test that stops it. This is the only exception from the rule
that main moves only when CI is green. After the time below, a normal commit takes it back.

**It is proven if all three are true:**

- CI is red because of exactly one failing test.
- `/health` does not name this commit for at least 20 minutes after CI turned red.
- The commit that takes it back goes live by itself.

If the broken commit goes live, it is taken back at once, and claim 6 of the plan is wrong.

**How we see it.** `./watch-deploys.sh` asks `/health` every 30 seconds, from before the push until
the rollback of 5.5 is over. If it gets no answer in the 20 minutes, that is written too. Its report
is `results/deploys.txt`.

## 45. The first half of stage 5 is live (30 December 2026)

After the review, commit `32f6d9d` went live 50 seconds after its green CI run, and with it all of
the entries 37 to 41. A small test followed, with two new accounts and one seat of the last evening.

| Tried on the live service | Answer |
|---|---|
| The first buyer holds the seat and lets it go, twice | 201, 204, 204 |
| The second buyer holds the same seat | 201 |
| The old request of the first buyer comes again | 204 |
| The second buyer books, so the old request did not touch their hold | 201 |
| The old request once more | 204, and the booking stays |
| `/me/bookings` of both | none, and this one booking |
| A wrong address, a wrong input | 404 `unknown_address`, 422 `wrong_input` with the two wrong fields and nothing that was sent |
| `/metrics` | It showed these requests. |

These were 22 requests. Three of them were a first try that stopped early: the script had guessed
the id of the last evening, and the ids have a gap. One seat of 30 June 2027 stays booked.

**What this does not show.** Nothing about many buyers at the same moment, and nothing about a slow
Neon.

## 46. The broken commit stayed away, and one rollback (30 December 2026)

Tasks 5.6 and 5.5. The rule is entry 44, and the times are in `results/deploys.txt`.

| The rule | What happened |
|---|---|
| CI is red because of exactly one failing test | 1 failed, 366 passed |
| `/health` does not name the commit for at least 20 minutes | It was asked 43 times in 21.0 minutes, and it always named the version before. |
| The commit that takes it back goes live by itself | `7e805ea` did. |

So claim 6 of the plan is proven, for one commit on one day.

**The rollback.** Vaibhav rolled back to `32f6d9d` in Render. `/health` named the old commit after
less than a minute and answered all the time. Then automatic deploys were switched on again, and the
checking script was green on the live tables. Render did not deploy the newer commit again by
itself.

**Three things to know**

- **A deploy can take long.** The one of `7e805ea` took 13 minutes, and the one before took 45
  seconds. We do not know why. The old version answered during that time. So "not live after 5
  minutes" does not mean "refused", and it is good that the rule had 20 minutes.
- **GitHub names the wrong commit after a rollback.** Its list of deployments says `7e805ea` for the
  rollback. Only `/health` tells what really runs.
- **Asking every 30 seconds kept the free server awake** for about an hour. That uses up free hours,
  so the script runs only for such a test.

## 47. The runbook, the safety list, and the end of stage 5 (30 December 2026)

Tasks 5.7 and 5.8: `docs/runbook.md` and `docs/safety.md`. The runbook says for each case what a
drill showed, or "not tried". In the safety list each row names its test or its file. One test is
new for it: no page of another address may read our answers.

The documentation of Render showed two traps that were not in the plan:

- A rollback also brings back the settings of the old deploy. After a leaked secret was changed, a
  rollback would bring the leaked one back.
- An old build of a free service is kept for only 7 days. After that a rollback is not possible.

With this, stage 5 is done. The price of its log lines and time limits is still open (task 7.5).

## 48. How big the page may be (30 December 2026)

This is written and committed before the first build of the page (6.1).

- At most **100 KB of JavaScript**, compressed with gzip.
- At most **250 KB for the whole first visit**: the HTML, the styles and the JavaScript compressed
  with gzip, the typefaces and pictures as they are. The answers of the service are not in it.
- 1 KB is 1,000 bytes, so the limit is the stricter one of the two usual ways to count.

CI measures the files that it built, and is red if one of the two is too big. In a trial of the
review an almost empty page had 68 KB of JavaScript and 67 KB of typefaces. So the limit leaves room
for the page, but not for one more big library.

## 49. Which page may read the answers (30 December 2026)

The page will be at GitHub and the service is at Render. A browser shows a page only answers from
its own address, except if the other side allows it (CORS). The setting `PAGES` names who may: live
it is `https://vaibhavpanchal9.github.io`, and in Docker the page on this computer.

- **It covers all pages of this account at GitHub**, and not only this one, because such a
  permission has no path.
- Allowed are `GET`, `POST` and `DELETE`, and the headers `Authorization`, `Content-Type` and
  `Idempotency-Key`. The page may read `Retry-After` and `X-Request-ID`. There are no cookies.
- **It stands around the whole app**, right under the class that gives every request its number. In
  a trial of the review it was added with `add_middleware`, and then the page could not read an
  answer 500, because FastAPI makes that one further outside. The browser reports a broken network
  then, and the page would say "the service is waking up" although it is our own mistake. A broken
  copy shows the same here: only the test for 500 turns red.
- A wrong setting, like `*` or an address with a path, stops the start.
- Every answer has `Origin` in its header `Vary` now, because it depends on the page that asks. So no
  cache gives one page the answer for another one. An old test compared this header and expects both
  words now.

**What it is not.** It protects no data by itself, because a program that is no browser does not
ask. A booking is protected by the token.

**One answer has another shape.** Before some requests a browser asks if they are allowed. If not,
the answer is 400 with a short plain text and not the JSON of entry 39. Only the browser reads it,
and no page.

## 50. The look of the page (30 December 2026)

Vaibhav chose it from three pictures: the bright counter. It has a light blue page, a white field
with the hall, and a column for your seat on the right. The colours stand at the top of
`web/src/style.css`, and the typeface is Barlow (open licence), in our own files.

- **Colour is never the only sign.** A free seat is filled, a held one is only a ring, a booked one
  is pale, and yours has a check mark.
- **Every text has a contrast of 4.5 or more**, and a test computes it from the colours. The pale
  booked seats have less than 3 to the white field. That is on purpose, because nobody has to find
  them.
- **On a phone** everything stands below each other, also the two halves of the hall. No seat is
  smaller than 28 px, down to a width of 320 px. This was measured in Chrome.
- **The keyboard.** One Tab reaches the evenings, the next one the map, and the arrow keys move
  inside. The evenings look like buttons and are radio buttons, because the browser then does all of
  this by itself.
- The numbers above the seats and the name of the evening in the field are additions. Without them
  nobody would know which seat is C 12.

What does not work yet is not on the screen. The column for your seat only says how it will work.

## 51. When the page asks, and what it says (30 December 2026)

All rules are in `web/src/board.ts`. Once a second it looks at the clock and decides. There is never
more than one request on its way.

| What | Rule |
|---|---|
| The map of the chosen evening | every 5 seconds, so 12 requests a minute |
| The list of the evenings | once a minute, and when an evening begins |
| The page is not in front | nothing is asked |
| 429, or a 503 of ours | wait as long as `Retry-After` says, at least 5 seconds. Another evening has to wait too, because the limit counts the address. |
| No answer after 3 seconds, or a 502 | "The service is waking up", and it asks again |
| No answer for 3 minutes | "Something is wrong", and a button |
| 10 minutes without a touch or a key | it stops, and a button goes on. Otherwise a forgotten page would use up the hours of the free server. |

- **13 or 14 requests a minute, not 12.** Without the list the numbers of the other evenings would
  get old. The limit of an address is 120, so about eight people behind one address can look at the
  same time.
- **All times are times in India**, wherever the visitor is.
- **An evening closes at its time.** The clock of the visitor can be wrong, so the service is asked
  right after that. If it still sells the evening, it opens again. The service decides in any case.
- **"Sold out"** stands at an evening without free seats. If some of them are only held, this can
  change again after two minutes.
- **An error** shows our sentence from `detail`. If an answer has another shape, the page has a
  sentence of its own.
- A browser does not tell a page why there was no answer. A visitor without a network also reads
  "waking up" for three minutes.

The tests found one mistake: after a request that hung for 30 seconds the page waited up to 30 more
seconds.

## 52. The packages of the page (30 December 2026)

| Package | What for |
|---|---|
| react, react-dom | the screen |
| @fontsource/barlow | the typeface, only latin, in 400, 500 and 600 |
| typescript, @types/react, @types/react-dom | the type check |
| vite | the build |
| vitest, jsdom | the tests, and a pretended browser for them |
| oxlint | the linter |

- Only the first three are in the finished page. The lock file pins all versions with their hashes,
  and install scripts are off (`web/.npmrc`). npm runs only in Docker.
- **oxlint and not ESLint**, because the ESLint rules for TypeScript do not work with TypeScript 7
  yet, and oxlint is one package without others.
- There is no package for React in Vite. It only makes the page reload faster while somebody writes
  it.
- **The first build** has 70.5 KB of JavaScript and 139.5 KB for the whole first visit. The limits
  are 100 and 250 (entry 48).
- **The page loads nothing from any other address.** A Content-Security-Policy allows only its own
  files and the service. It stands in the HTML, because GitHub Pages sends no headers of ours. So it
  cannot forbid that another page shows ours in a frame.

## 53. The page goes live by CI, and holds the service back if it fails (30 December 2026)

CI has a second job for the page and a third one that brings it to GitHub Pages. The third one runs
only on main and only if the other two are green. Only it may write to Pages, and it runs no code of
ours and none from npm.

**Render waits for all checks of a commit.** So a failed deploy of the page also holds the service
back. We keep that:

- The page and the service come from one commit and have to fit together. If one of them cannot go
  live, it is better that both stay as they were.
- The other ways hide something. A job that may fail would be green although the page is old.
- The price: if GitHub Pages has an outage, the service has to wait too. Then the failed job is
  started again on GitHub. If it is urgent, "Manual Deploy" in Render does not wait.

**The page is live first, and the service a minute or more later.** One deploy took 13 minutes
(entry 46). So a new page has to work with the old service for that time. A change that needs both
goes in two steps: first the service, then the page.

**Before main moves, GitHub Pages must be switched on**, with "GitHub Actions" as its source.
Otherwise the third job fails, and Render deploys nothing.

Nothing of the entries 48 to 53 is live yet. It is on the branch `stage-6`.

## 54. Three changes after the review, and the page goes live (30 December 2026)

- **Coming back to the page counts as a touch.** In a trial of the review somebody was in another
  tab for 11 minutes, and the page said that nobody had touched it. Now it asks at once, also if it
  was resting or had given up. This changes entry 51.
- **"None free" and not "sold out".** If the last seats are only held, they can be free again, so
  "sold out" would not always be true. This changes entry 51 too.
- **The column says that one can only look for now.** In the review somebody clicked on the seats,
  and nothing happened.

With this the first screen goes live, and with it the entries 48 to 53. GitHub Pages is switched on,
with GitHub Actions as its source.

**Two tests depended on the time of day.** Before the push one test failed in the fresh clone. It
sends 121 requests and wants the last one refused. The limit counts in whole minutes, a minute ended
in the middle, and the count began again. The service was right. This test and one in
`test_pages.py` now set the clock, as `test_limits.py` always did. With a minute that ends in the
middle the old ones fail every time. The new ones still turn red if the limit is missing or higher.

## 55. The first screen is live, and a new setting does not wait for CI (30 December 2026)

Since commit `5400611` the page is live at https://vaibhavpanchal9.github.io/seat-rush/. All three
jobs of CI were green. Chrome without a window saw 14 evenings and 200 seats, no error in the
console, and requests only to the page and the service. A request with another Origin got no
permission.

**A correction to entry 53.** It says that Render waits for all checks of a commit. That is not
always so. Render deployed this commit twice:

| Commit | First deploy | CI ended | Second deploy |
|---|---|---|---|
| `3ee7eaf` | 03:57:36 | 03:59:11 | 03:59:14 |
| `5400611` | 17:11:40 | 17:13:25 | 17:13:30 |

The times are from GitHub's lists of deployments and runs, in UTC. The first deploy began seconds
after the push. Both commits brought a new setting in `render.yaml`. Other changes of this file
waited. So it looks as if Render brings a new setting to the service with a deploy of its own, which
does not wait for CI. This is a conclusion from two cases, and not from Render's documents.

It did no harm, because main only moves to a commit that was already green on its branch. This habit
is now the only protection for such a commit.

## 56. The hold on the page: seconds, one key, and first the new seat (30 December 2026)

- **The answer of a hold also says `seconds_left`**, by the clock of Postgres. The page counts down
  from it and begins with the moment when it sent the request. So the countdown never ends later
  than the hold, and a wrong clock of the visitor does not matter. If the service is still an old
  one without the seconds, the page uses `ends_at`.
- **One `Idempotency-Key` for each hold.** If "Confirm" gets no answer, or a 429 or 5xx, the page
  asks again by itself with the same key, for up to two minutes. Then it looks into `/me/bookings`.
  If that does not answer either, it says that it is not clear yet, and one can ask again. Only a
  refused payment gets a new key, because the old key always says "refused" from then on.
- **After a reload** the login, the hold and the key are still there. If "Confirm" was on its way,
  the page asks again with the same key.
- **Another seat:** first hold the new one, and only if that worked let the old one go. For a moment
  one buyer has two seats. The other order could leave somebody without any.
- **The map** marks the own seats by itself. After something happened to a seat, the page asks for
  the map at once and again about two seconds later, because the first answer can be a copy that is
  one second old (entry 29).
- **One action at a time.** While one is running, other clicks are ignored.
- If the old seat cannot be let go, the page says nothing. That hold ends by itself within two
  minutes.

**What it does not cover:** if the clock of the visitor jumps during a hold, the countdown jumps
too. The service still decides.

## 57. Who is buying (30 December 2026)

- **The page asks only when a seat was clicked.** After the answer it holds this seat.
- **A guest is a normal account** that the page makes: a name like `guest-7f3k9q` and 40 random
  characters as the password. Nobody sees the password, and it is kept nowhere. So the bookings of a
  guest can be seen only in this tab and for one hour, as long as the token is good. The account
  stays in the database, like every other one.
- **20 accounts in ten minutes for one address** is the limit since entry 30, and guests count too.
  If more people behind one address want to be a guest, the page shows the sentence of the service.
- **The token lies in `sessionStorage`.** It survives a reload and ends with the tab. A cookie would
  be safer against foreign code in our page. But the page and the service have different addresses,
  and many browsers refuse such cookies. What can read `sessionStorage` is in
  [safety.md](safety.md).
- **After a 401** the token is removed, and the page says that the login has ended.
- **"Log out"** lets a living hold go first. It tries only once, because somebody who leaves should
  not have to wait. If there is no answer, the seat is free within two minutes.
- If the answer to a sign up gets lost, the second try says "taken", although it is the own account.
  Then the page tries to log in with the same password.

## 58. The bar on a phone, the keyboard and a screen reader (30 December 2026)

- **On a narrow screen** the seat, the time and the buttons stay at the bottom, at most a quarter of
  the height. The place of this bar is below the map, so the last row can always be reached. The
  ticket is higher and does not stay. The page scrolls to it.
- **The height was measured in Chrome:** 17 to 18 percent on 390 x 844, 19 to 22 on 375 x 667 and 22
  to 25 on 320 x 568. On the smallest one the text can be a few pixels too long, and then the bar
  scrolls inside.
- **Enter and Space** do the same as a click, and the next Tab after the map reaches the buttons. If
  the button with the focus is gone, the focus goes to the heading of the column.
- **A screen reader** hears each result once, and the time at the beginning, at 30 seconds and at
  the end. The countdown on the screen is not read aloud by itself.

Nobody has tried it with a real screen reader or a real phone yet.

Nothing of the entries 56 to 58 is live yet. It is on the branch `stage-6`.

## 59. The white page, and booking goes live (31 December 2026)

**What happened.** A review in a real browser found that the whole page turned white after "Sign
up", "Log in" and "Back". It never was live.

**The cause.** When the form opens, it is scrolled into view, and the effect of React gave back what
`scrollIntoView` gave back. Since Chrome 150 that is a promise. React keeps what an effect gives
back and calls it when the form goes away. A promise cannot be called, so React stopped and took the
whole page away.

**Why nothing saw it.** jsdom, the pretended browser of the tests, has no `scrollIntoView`, so the
tests stepped over this line. TypeScript says that it gives back nothing. And the walk through the
page only had guests, who see no form.

**What sees it from now on:**

- The pretended browser scrolls like Chrome. With it 5 of the 79 tests were red before the repair.
- The walk in Chrome now goes through sign up, log in with a wrong and the right password, log out
  and "Back", at 1280 and 390 px. It will become a part of CI (6.8).
- **If drawing fails for any other reason**, the visitor reads one sentence and gets the button
  "Load the page again". The login and the hold come back from `sessionStorage`. A broken hold in
  there is ignored, because otherwise the page would fail again after each reload.

**Two more changes after the review:**

- The time that is left was the faintest text. Now it is as dark as the name of the seat, bigger,
  and all digits are equally wide.
- A screen reader also hears an error at a field if the focus is in this field already. Before, the
  focus also jumped to the name when a form without mistakes was sent.

**More about entry 55.** Render's own page (https://render.com/docs/infrastructure-as-code, read
today) says that by default it updates the affected resources every time somebody pushes a change of
the Blueprint file, and it does not mention CI. So this is how it is meant, and no longer only a
conclusion from two cases.

With this commit the entries 56 to 59 go live: one can book a seat on the page.

## 60. The rule for the rush, before it is built (31 December 2026)

The rush is one button on the page: 50 pretend buyers want the same seat at the same moment, inside
the live service. The live server has a tenth of a processor, so this can be too much for it. The
rule stands here before the trial.

**The trial:** the live image in Docker with a tenth of a processor, Postgres without a limit, 20
rushes one after the other. During every rush one visitor asks for maps, one after the other, each
time for another evening, so that no answer is a copy. The script is `load/rush_trial.py`, and it
writes `results/rush.txt`.

**Good is only if all of this is true:**

| What | Rule |
|---|---|
| Winners | exactly one in each of the 20 rushes |
| Buyers without an answer | none |
| A whole rush, from the request to the answer | at most 6 seconds, each |
| A map that was asked for during a rush | at most 3 seconds, each |

**If it is not good,** the rush gets 40 buyers, then 30, then 20, and the whole trial is done again.
The rule stays. All trials are kept.

**The checking script:** every rush leaves one old hold at the same seat. With 20,000 old holds of
one seat the whole script must take less than 5 seconds, and it must still find every broken row
that it finds now. A test holds it to that.

## 61. The rush in the service: 30 buyers, because 50 and 40 broke the rule (31 December 2026)

**What it is.** `POST /rush` lets pretend buyers want one seat at the same moment. `hold_seat`
decides, the same function as for a real hold. Each buyer has a thread and a transaction of its own,
and a connection from the same pool of 15. The threads are made for one rush and are not the 40 for
visitors. A barrier, a gate that opens when all have come, lets them start together. The winner lets
the seat go with the same code as "Let go".

**The trials,** by the rule of entry 60:

| Buyers | Slowest rush | Slowest map | Rule | File |
|---|---|---|---|---|
| 50 | 6.09 s | 5.48 s | broken | `results/rush_50.txt` |
| 40 | 5.99 s | 4.10 s | broken | `results/rush_40.txt` |
| 30 | 3.20 s | 2.90 s | kept | `results/rush_30.txt` |

In all 60 rushes exactly one buyer won, and nobody was without an answer. So the rush has 30 buyers.

**What this does not show.** 2.90 is close to 3. Most rounds were much faster, and a few took two or
three times as long. In the slowest round with 40 buyers the service used more processor time (0.68
s, about 0.4 in the others), so it was work and not a disturbance. Which work it was, I do not know.
The trial ran on a laptop with a limit, and not on the live server. Postgres was next door, and in
the live service it is another computer.

**Decisions**

- **The seat is in a hall "rush"**, with one show in 2030. The seeds make it at the start. No new
  table step, because that would block a rollback.
- **For real buyers this seat does not exist.** Holding it, its show and its map all answer 404. A
  booking is final, so one booking would break the button for good.
- **The names of the pretend buyers have spaces.** A name with a space cannot sign up or log in. And
  where their hash would be, there is a text that is no hash.
- **One rush at a time, then 10 seconds of pause.** The memory of the process knows this, because
  the service is one process. If two run for a moment during a deploy, two rushes could meet. Then
  still at most one buyer has the seat.
- **3 a minute for one address.** A click that comes too early is refused before the counting, so it
  costs nothing.
- **Nothing waits forever.** 5 seconds until all are at the start, 8 seconds for the answers, 12 for
  looking before and for letting go. Who has no answer then is shown as "no answer". A buyer who
  wins after that lets the seat go at once.
- **If the service stops in the middle,** the hold ends after two minutes. Until then the answer is
  `rush_seat_is_held`, with the seconds.

**The checking script.** Two of its rules compared every hold of a seat with every other one. Now
each hold is compared with the next one, and the holds of a seat are collected once. With 20,000 old
holds of one seat the whole script took 73.8 seconds before and 0.05 after, measured once by hand.
On 300 random broken tables the old and the new rules found the same rows. A test with 20,000 holds
keeps it under 5 seconds.

**Shown by:** `tests/test_rush.py` and `tests/test_check.py`. 20 broken copies were all noticed, one
of them because it hung.

## 62. The rush on the page (31 December 2026)

- **A dark section below the map,** the only dark part of the page. This is what people should
  remember.
- **One sentence with the real numbers:** who had the seat and when, how many were told no, and when
  the last answer came. Milliseconds are always rounded up, so nothing looks faster than it was.
- **The picture:** one bar for each buyer, sorted by the answers. All begin together, and each one
  grows for as long as its buyer really waited, once. The winner is green and thicker, so the colour
  is not the only difference. Who has no answer is a dashed outline. Nothing moves for a visitor who
  wants less motion.
- **All times as text** are below the picture, also for a screen reader.
- **The page says what it is:** the buyers are pretended and start inside the service, so the way
  through the internet is not in these times.
- On this Mac a rush is over after about 50 milliseconds, so there the growing cannot be seen. On
  the slow live server it should take one or two seconds.

It is plain HTML and CSS, without a package for charts. 12 tests are in `web/src/rush.test.tsx`.

## 63. Offline, and an evening without a free seat (31 December 2026)

- **Offline** is shown if there is no answer and the browser says that this device has no
  connection. The page still asks every 5 seconds, because a browser can be wrong about that. When
  the connection comes back, it asks at once. The three minutes until "Something is wrong" do not
  run while offline.
- **No free seat:** the sentence stands at the map. If somebody else only holds a seat, it says that
  one can come back within two minutes. The own hold does not count for that.
- `web/src/states.test.tsx` goes through nine states and checks that each one shows its own sentence
  and no other.

## 64. A walk in a real browser, in CI (31 December 2026)

The white page of entry 59 had 79 green tests. jsdom draws nothing and is not a browser. So a new
job of CI walks through the finished page in a real Chrome, with the real service from Compose:

- a guest with a reload, a second buyer who is too late, sign up, log out, log in, "Back";
- a seat with the keyboard alone, the rush, and phones with 390 and 320 px: nothing scrolls
  sideways, the bar takes at most 25 percent, and the last seat can be reached;
- no mistake in the console, and nobody is asked except the page and the service. At the end the
  checking script must be green.

**Decisions**

- **One new package, `playwright-core` 1.66.1,** in a folder of its own, `walk/`. It brings no other
  package and downloads no browser: the walk uses the Chrome on GitHub's computer. So a new version
  of Chrome can turn it red without a change of ours. That is wanted, because our visitors get the
  new version too.
- **It takes the third evening of the list,** never the one of today. So it works at every time of
  the day.
- **The page waits for this job, and so does Render,** because Render waits for all of them (entry
  55 names the exception).
- On this Mac `./walk/run.sh` does the same. npm runs in Docker, and only Chrome runs outside.

**Shown by:** with the old `Column.tsx` from before the repair, the walk turned red at "Back", with
"is not a function" in the console.

**Not shown:** other browsers. Safari and Firefox are not in it, and a phone is only pretended.

## 65. The trial of the rush had a mistake, and it is repeated (31 December 2026)

**What was wrong.** Vaibhav found it in the review. The health check in `docker-compose.yml` starts
a whole Python program inside the container of the service, every 10 seconds. In the trial that
program was paid from the same tenth of a processor. Render asks `/health` from outside and starts
nothing inside. So the trial measured something that the live service never does. This is also the
extra processor time of entry 61, for which I had no reason.

**The proof,** on this Mac with 50 buyers, 12 rounds with the check inside and 12 with it outside.
Docker writes when each check begins and ends:

| Rounds | How many | Whole rush |
|---|---|---|
| A check ran for 1.8 seconds or longer beside the rush | 5 | 2.49 to 4.11 s |
| A check ran for a moment, 0.6 seconds or less | 2 | 1.60 and 2.29 s |
| No check beside it | 5 | 1.80 to 2.30 s |
| All rounds with the check outside | 12 | 1.80 to 2.31 s |

One check took 1.5 to 3.4 seconds with a tenth of a processor.

**Why the trial may be repeated.** Not because its result was bad, but because it measured the wrong
thing, and the cause is shown. The rule of entry 60 stays exactly as it is: 20 rushes, one winner
each, nobody without an answer, each rush within 6 seconds, each map within 3. It begins again with
50 buyers. If 50 break the rule, then 40, then 30, then 20. The largest number that keeps it goes
live. This trial is not repeated again.

**What is different now:** no health check runs inside the container (`load/rush_trial.yml`). The
race container asks `/health` from outside every 5 seconds, as Render does. The script also keeps
all single times of the round that is in the middle by its duration. The page will show that one as
a recorded rush. Of 20 rounds it is the slower one of the two in the middle, so nothing is chosen
because it looks good.

The three old files stay. The new ones have `outside` in their name.

## 66. 50 buyers keep the rule, and the rush comes first on the page (31 December 2026)

**The new trial** (`results/rush_50_outside.txt`, commit `705c6b5`): 50 buyers, 20 rushes, exactly
one winner each, nobody without an answer. The slowest rush took 3.10 seconds, the slowest map 2.18.
The rule of entry 60 is kept, so 50 buyers go live, and 40 and 30 were not tried again.

**The page is for interviewers,** often on a phone and for a minute. They should have seen the rush
before they leave. On a phone it began one and a half screens down. So:

- **The rush stands directly below the title and the message.** Before the first click it is small,
  and the whole button is on the first screen, also on 320 x 568 and below the message of a sleeping
  service.
- **The winner always stands first in the picture.** Sometimes somebody is told no a little before
  the winner hears yes. Then one sentence explains it: the database had already decided, and the
  answer to the winner was still on its way.
- **A click is remembered while the service does not answer.** Before, the request of the rush went
  to a sleeping server, gave up after 45 seconds, and nothing started. Now the page waits until the
  service has answered something, and only then asks for the rush. The same without a connection.
  After three minutes without an answer it says so and promises nothing any more.
- **After ten quiet minutes** the page does not believe the old answer, because the server may sleep
  again. It asks first.
- **A recorded rush while the service wakes up.** It is the middle round of the trial, so a slow one
  of Docker and not a pretty one. It says "recorded", the date and where. It comes only if the
  service has not answered since the page was opened, and after about three seconds, so nobody sees
  it when the service is awake. Then it stays until a real rush takes its place, because otherwise
  the page would jump.
- **A service without `/rush`,** during a deploy or after a rollback: "The rush is not possible
  right now."

**Shown by:** 10 new tests of the page, 16 broken copies that were all noticed, and the walk in CI.
The walk checks the button on both phone sizes, and a service that does not answer, a click, and a
rush that starts by itself. `tests/test_readme.py` holds the recorded rush to the file of the trial.

## 67. The rush goes live, and three rushes there: the rule (31 December 2026)

With this commit the entries 60 to 66 go live. After the deploy `walk/live.mjs` opens the live page
in Chrome, clicks three times with the pause in between, and asks for at most three maps during each
rush. It holds and books nothing, and it runs once.

**Right is only if in each of the three rushes** exactly one buyer won, nobody was without an
answer, and the whole rush took at most 6 seconds, measured from the click to the answer in the
browser. If not, nothing is changed on the live service. It is written down, and Vaibhav decides.

The first rush after a start of the service will probably be slower than the next ones, because the
service has to open its connections to Postgres first.

## 68. The rush is live, and what three rushes there showed (31 December 2026)

The commit `cae8d31` went live after green CI. The rule of entry 67 is kept
(`results/rush_live.txt`): three rushes, exactly one winner each, nobody without an answer, and at
most 3.07 seconds from the click to the answer.

- **The first rush after a start took 3.07 seconds,** the next ones 1.34 and 1.26. That fits the
  reason that was expected: the service has to open its connections to Postgres first. This was not
  measured on its own.
- **A map during a rush** took 2.49 seconds in the first one, and 1.22 and 1.11 later, with the way
  through the internet.
- Nothing was held or booked by hand, and eight maps were asked for. The script asked for `/health`,
  `/metrics` and `/shows` once each.

**What this does not show:** a bad day of the free server, two visitors who click at the same time
there, and a server that really slept. Each of the three was only tried in tests or in Docker.

## 69. A correction of entry 68: seven maps, and those of the page (31 December 2026)

Entry 68 says that eight maps were asked for. That is wrong. `results/rush_live.txt` shows 3, 2 and
2, so the script asked for seven. And the entry left something out: the script had the live page
open, and the page asks for its own map every 5 seconds. These maps are not counted in the file. So
during the first rush there may have been four maps and not three, which is one more than was
planned. The times and the winners are not touched by this.

## 70. The price of what came after stage 4: the rule (31 December 2026)

This is written and committed before any run that counts (7.5).

**The question.** After stage 4 the service got more to do for each request: one shape for errors,
time limits for Postgres, a line in the log, `/metrics`, letting go, my bookings, the header for the
page, and the rush. What does all of this cost in speed?

**The two versions.** A is the service of `7ac2c8a`, the end of stage 4. B is the service of
`c72efca`, which is live now. In the files they are called `old` and `new`, because `A` already
means "without a copy of the seat map" in the collecting script. Each image is built from the files
of its commit and not from the folder. The settings are the same, with `LIMITS=high`, so every hold
and every confirmation is counted in Redis, and nobody is refused.

**The method** is the one of entry 24 with the corrections of the entries 25, 28 and 31: a fresh
service, the same rows, a warm-up, 60 seconds of pause, a quiet Mac, the charger in, Low Power Mode
off. The scripts are the rush, the sale with its 12,500 requests, and browsing. Three rounds of
each, 18 runs: old, new in round 1, new, old in round 2, old, new in round 3. No run is repeated. A
run that is not valid is kept, and everything stops. The files go to `results/stages/`, and the
report to `results/stages.txt`.

**One new check.** A run is also not valid if Redis got fewer commands than there were holds and
confirmations.

**The rule.** There is a clear difference only if one version has more requests per second in all
three rounds, and its middle run has at least 110 percent of the other middle run. That is the rule
of entry 24. Less is "no clear difference". A clear difference is the price, and the README says it,
also if it is bad.

- Nothing in the service changes because of the result.
- Only if the new service has more than 25 percent fewer requests per second in all three rounds of
  a script, we look for the reason, and Vaibhav hears of it before the README is written.

**From now on `app/` is frozen.** Version 1.0 gets exactly the `app/` of `c72efca`.

**What we know already.** The trial of the review in entry 43: about 7 percent slower in the rush,
about 2 percent in browsing, 3 to 18 percent in the sale, on a computer that was not quiet. Here one
short trial of the script ran before this entry, only to see that both versions start and that a run
is valid.

**What this will not show.** Which part costs how much. The live service with its tenth of a
processor. And the health check of Docker runs inside the container in both versions, as in all
series before. With ten processors it hardly matters, but it is there.

## 71. The price of what came after stage 4 (31 December 2026)

All 18 runs of entry 70 were valid, with no wrong answer, and none was repeated. They ran on commit
`871838d`. The report is `results/stages.txt`. Requests per second:

| Script | Version | Round 1 | Round 2 | Round 3 | Middle run | Difference | The rule says about the new one |
|---|---|---|---|---|---|---|---|
| Rush | old | 744.0 | 616.1 | 758.3 | 744.0 | | |
| Rush | new | 667.0 | 606.3 | 668.8 | 667.0 | -10.4 percent | slower |
| Sale | old | 1,018.7 | 1,016.3 | 1,022.5 | 1,018.7 | | |
| Sale | new | 947.4 | 921.6 | 929.5 | 929.5 | -8.8 percent | no clear difference |
| Browsing | old | 4,848.9 | 4,817.8 | 4,878.3 | 4,848.9 | | |
| Browsing | new | 4,708.2 | 4,727.3 | 4,708.4 | 4,708.4 | -2.9 percent | no clear difference |

**So the price is 10.4 percent in the rush.** In the sale and in browsing the difference is smaller
than the rule asks for. But the new service was slower in all nine pairs, so it is probably slower
there too. No script is near 25 percent, so nothing is looked into, and nothing in the service
changes.

**How quiet the Mac was.** Not always. In round 2 of the rush a program called Python and in the
sale some services of macOS were busy. During four runs the other programs used more than 0.5
processors: the new rush of round 2 with 1.12, and in the sale old round 1 with 0.90, new round 2
with 1.48, and old round 2 with 0.80. By entry 25 such runs count. Both versions were slower in
round 2 of the rush, and there they are only 1.6 percent apart. In the two other rounds they are
10.3 and 11.8 percent apart.

**What this does not show.** Which part costs how much. A guess is the line in the log for every
request, but nobody measured it. And the live service with its tenth of a processor.

## 72. Six changes on the page after the critique, and one picture (31 December 2026)

A critique of the page gave nine points. Vaibhav and I had the same opinion on all of them: six are
changed, three stay.

- **The sentence with the winner belongs to the picture.** The line below the button only says what
  happens now. Before, a second click in the pause took the winner's sentence away. A screen reader
  hears the sentence once, when the rush is over. For that its place is there from the beginning,
  because a screen reader only says what changes inside something that it already knows.
- **"Why only one?"** One sentence below the picture gives the reason, and a link beside it goes to
  the part of the README about one seat and one winner. A test holds the heading there.
- **The line at the title** says that this is a ticket service that sells each seat only once.
- **"All 50 times as text" and the links are at least 44 px high** for a finger.
- **The word "minutes."** does not stand alone on a line any more.
- **What stays:** the message and the line of the rush both say that the service is waking up, the
  ticket has its thick edge, and the row of the evenings keeps its 4 px for the ring of the focus.

**The walk uses the last evening of the list now.** Before, it took the third one. After about 20
walks on one day a whole row was booked there, and the part with the keyboard found no free seat. In
CI that cannot happen, because every run begins with empty tables.

**After the deploy** `walk/picture.mjs` opens the live page once, starts one rush, takes the picture
for the README, and clicks again in the pause. It books nothing.

## 73. A new README, and where the rest went (31 December 2026)

An interviewer gives the README five minutes. It had about 3,000 words. Now it has at most 1,300
without its tables, and a test counts them. It begins with the picture of a rush on the live page
and with the six claims of the plan, each with its number and its proof.

**The live deploy before it.** The commit `96f2a9d` went live by itself, two seconds after its CI
was green. Then `walk/picture.mjs` opened the live page once, started one rush, took the picture,
and clicked again in the pause. The winner's sentence stayed. In this rush the winner had the seat
after 851 ms, and the last answer came after 1,743 ms.

**What moved,** so that nothing is lost:

- `docs/api.md`: all addresses, holding and booking, every error, the limits.
- `docs/load.md`: the method, the machine, the scripts, the series with their files, the trials of
  the rush, and the small check of the live service.
- `docs/testing.md`: what is tested how, the races, what is broken on purpose, and what the tests
  cannot see.

The tests hold the numbers in these files too. Three are new: the list of the errors and the table
of the limits are compared with the code, and the numbers of the claims with the result files.

**What went away:** the part "What this will be", because it is built.

**What the README says openly:** a change of `render.yaml` goes live without waiting for CI. The
runbook has the steps for a Render without Auto Sync.

## 74. The final checks, without the tag (31 December 2026)

- **A fresh copy** of `58207f9` from GitHub in an empty folder, with only what the README says:
  `docker compose up`, the page and `/docs` answered, 433 tests of the service, 127 of the page and
  the walk were green, and the checking script too.
- **The links** in the README and in `docs/`: all 81 links to files and headings are right. Of the 9
  web addresses 7 answered 200. The bare address of the service answers 404, because it has no page
  there. It is no link any more in `docs/api.md`. The other one is
  `https://vaibhavpanchal9.github.io` in an old entry, the name of a permission and not a link.
- **`app/`** is the same as in `c72efca`, the new version of entry 70.
- **Part 11 of the plan** has five ticks with their proof. Three boxes stay open: the booking from a
  phone, the tag, and "CI is the only way onto the live service". The last one is not true as long
  as a change of `render.yaml` does not wait for CI.

**What this does not show.** The fresh copy ran on the same Mac, where Docker had most layers of the
images already. And the checking script did not run on the live tables: only Vaibhav runs it.

## 75. Auto Sync is off, and the README after the review (31 December 2026)

**A change of `render.yaml` does not go live by itself any more.** Vaibhav switched off Auto Sync in
Render today at about 13:00 Indian time (Blueprint, Settings). The deploy of `96f2a9d` at 14:03 came
by itself after green CI. So normal deploys do not need Auto Sync. Entry 73 says that a change of
this file goes live without waiting for CI. That was true until today. From now on such a change
needs green CI and then a click on "Manual sync".

**So the box "CI is green, and it is the only way onto the live service"** in part 11 of the plan
has its tick. Two clicks by hand do not wait for CI: "Manual Deploy" and "Manual sync". A rollback
is a click too, but it only brings back a version that was live before.

**What this does not show.** Nobody has changed `render.yaml` since then. So it was not tried if
Render really leaves such a change alone, or what "Manual sync" does.

**The README** names its tools at the top. The table of the speed begins with the biggest effect.
"Everything that came after stage 4" said nothing to a stranger and is now "The log, the time limits
and all later parts". `docs/load.md` says what stage 4 was. The plan is no longer called "the plan
from the first day", because it changed on the way.

## 76. Two tests by hand (31 December 2026)

Vaibhav did both by hand, once, and told the results. No file shows them.

- **A phone.** On an Android phone Vaibhav booked a seat on the live page and saw the ticket.
- **The live tables.** `./check-live.sh` was GREEN: all 11 rules are 0.

**What this does not show.** It was one booking on one phone, by the person who knows the page best.
Stage 6 of the plan speaks of a stranger, and no stranger was watched. No iPhone and no real screen
reader was tried.

## 77. Version 1.0 (31 December 2026)

The commit with this entry gets the tag v1.0. Its `app/` is the same as in `c72efca`, the version
whose speed was measured.

**What it proves:** the six claims in the table at the top of the README, each with its file or
test. The first two matter most: no seat was sold twice, and when many want one seat at the same
moment, exactly one gets it.

**What stays open:**

- How many requests the live server can answer. No load goes there.
- A real screen reader, an iPhone, two copies of the service, and an attack from outside. Nobody
  tried them.
- A change of `render.yaml` since Auto Sync is off, and the click on "Manual sync".
- Five accounts can keep all seats of an evening held without paying. The README has this and the
  other weak points in "What does not work, and where it loses".

**After this** a change starts on a new branch, as before. The tag never moves. A later version gets
a tag of its own.

## 78. The rules for the page of version 1.1 (31 December 2026)

Vaibhav saw three faults on the live page: the map does not show which seat was clicked, the check
mark of "Yours" is not in the middle, and on a phone the margins are wrong. This entry was committed
before any code of the page changed. `app/` stays as it is.

**The causes, measured in v1.0 with a real Chrome:**

- **The clicked seat.** The page knows it (`buying.wanted` in `App.tsx`), but never gives it to the
  map. The seat stays blue, and a screen reader still hears "free".
- **The check mark** is a turned box. Its sizes are percent, but its borders are always 3 px. So its
  middle is 9.2 percent too far to the right and 9.8 percent too low in the legend at 360 px.
- **The margins.** At 360 px the texts begin 4, 9 and 18 px from the edge, and 30 px in the picture
  of a rush. The seats have 18 px on the left and 5 px on the right, because the letters of the rows
  stand only on the left.
- **The bar** at the bottom comes up after a tap and nothing moves the seat. A seat that was tapped
  low on the screen is 82 to 144 px below the upper edge of the bar, at all six sizes below.
- **A phone held sideways.** The bar may take a quarter of the height, and its words fill that. At
  740 x 360 all three buttons are cut, by up to 26 px, and at 844 x 390 by up to 19 px. With a hold
  it is more: 30 and 23 px. With a sentence above the hold 52 and 45 px.
- **The rush box** is 790 px high after a rush at 1470 px, because everything in it stands below
  each other.

**The rules.** "On a phone" means 320 to 430 px wide. They are checked at 320 x 568, 360 x 740, 390
x 844, 412 x 850, and sideways at 740 x 360 and 844 x 390.

- **a.** A clicked seat is marked on the map at once: dark blue like the chosen evening, with a
  white point in the middle, so that colour is not the only sign. The legend gets a fifth word,
  "Chosen". A screen reader hears "chosen, not held yet". When the seat is held, it turns green with
  the check mark. If somebody else was faster, the map shows that and no longer the choice.
- **b.** The middle of the check mark is at most 2 percent away from the middle of its box.
- **c.** On a phone every heading and every paragraph begins 16 px from the edge. Only the words
  that stand in the middle, "Stage" and the names of the halves, do not. The seats have the same
  space on the left and on the right, at most 1 px different. No seat is smaller than 28 px.
- **d.** On a phone the row of evenings runs to the edge of the screen, and the last card that one
  sees is cut, so that one sees that the row goes on. Cut means: at least 8 px of it are there, and
  at least 8 px are not.
- **e.** After a tap the whole chosen seat is above the bar.
- **f.** The bar takes at most 25 percent of the height, and none of its buttons is cut.
- **g.** At 1470 px the rush box is at most 620 px high after a rush, and "Start the rush" does not
  move when the picture comes.
- **h.** The size limits of entry 48 and the contrast rules of entry 50 stay.

The look stays too: its colours, Barlow, the words and the order of the page. A seat cannot be 44 px
high for a finger, because ten seats stand in a row on a phone.

## 79. The page of version 1.1, measured (31 December 2026)

**What changed.** A clicked seat is marked on the map. The letters of the rows stand at both ends,
so the seats are in the middle. On a phone every text begins 16 px from the edge, and the dark box
and the white fields run from edge to edge. The chosen seat moves above the bar. On a phone held
sideways the buttons stand beside the words. On a laptop the words of a rush stand beside its
picture. The first step was the patch of a reviewer, read line by line and applied unchanged
(`3833a21`). `app/` did not change.

**The numbers,** measured by `walk/look.mjs` in Chrome 159 with the service in Docker. All rules are
kept:

| Screen | Smallest seat | Space beside the seats, left and right | Last card, seen of its width | Seat above the bar after a tap | The bar after a tap | The bar at its fullest |
|---|---|---|---|---|---|---|
| 320 x 568 | 28.1 px | 15.0 and 15.0 px | 26 of 62 px | 16 px | 25.0 percent | 25.0 percent |
| 360 x 740 | 28.3 px | 25.0 and 25.0 px | 36 of 71 px | 55 px | 19.8 percent | 23.3 percent |
| 390 x 844 | 31.3 px | 25.0 and 25.0 px | 39 of 78 px | 81 px | 17.3 percent | 20.4 percent |
| 412 x 850 | 33.5 px | 25.0 and 25.0 px | 41 of 83 px | 83 px | 17.2 percent | 17.9 percent |
| 740 x 360 | 40.0 px | 156.5 and 156.5 px | 66 of 88 px | 22 px | 23.4 percent | 25.0 percent |
| 844 x 390 | 40.0 px | 208.5 and 208.5 px | 76 of 88 px | 49 px | 16.4 percent | 23.2 percent |

No button is cut at any size. The middle of the check mark is 0.0 percent away in the legend at all
six sizes, and 0.4 percent on a seat at 1470 px. The rush box is 592 px high at 1470 x 830, with the
longest sentences and a buyer without an answer, and "Start the rush" moves by 0 px. The page has
78.9 KB of JavaScript and 149.6 KB for the first visit.

**The skill impeccable** was used with its playbooks adapt, layout and polish, in this order. Its
scanner is a program that it would download first. It was not downloaded, so the checks were made by
hand. Done:

- Messages, news, the errors of the form and the ticket did not begin at 16 px. The patch had left
  them.
- With the longest sentence above a hold, the buttons were cut by 21 px at 320 px. Now they stay at
  the end of the bar. At this width the date goes away beside a sentence, so that the seat and the
  countdown stay in sight.
- The check mark of the patch was up to 2.5 percent off. Chrome draws a box at whole pixels, but not
  what `clip-path` cuts out of it. Now each mark is a layer of its own.
- "Log out" was 42 px high. Every button has at least 44 px now.
- No word stands alone on the last line of a heading or a paragraph, if the browser knows
  `text-wrap`.
- With a mouse, a free seat and an evening get a dark border below the pointer.
- The bar for scrolling the evenings is hidden only for a finger. The patch had hidden it for a
  mouse in a narrow window too.
- At 320 px the three buttons were 3 px too wide for the margin.

Not done:

- Seats of 44 px. Ten seats stand in a row on a phone.
- Another sign than the blue line beside a message. The skill advises against such lines on round
  boxes. Ours are square, and they belong to the look.
- Colours for selected text and for the cursor, and a border for buttons below the pointer:
  decoration.
- Space for the notch of a phone. Without `viewport-fit` the browser keeps it free by itself.
- A bar that follows the address line of the browser. Its quarter is a quarter of the whole screen,
  so while the address line is there, it can be a bit more of what one sees. A smaller bar would cut
  the buttons again.

**The tests.** Seven new tests for rule a are in `web/src/chosen.test.tsx`, and no old test changed.
The walk measures the other rules. On the page of v1.0, 79 of the checks were red, at least one for
each rule from a to g. What v1.0 had kept was broken on purpose: seats of 26 px, a page of 900 px, a
last card that is not cut, too long words, a bar of 40 percent, a button that moves, and a covered
countdown. All were red. Seven broken copies of the map were red too. One new check was green on the
page of 900 px at first, because Chrome zooms out there and `innerWidth` grows too. It now compares
with the width of the phone.

**What is still open.** Chrome only pretends to be a phone here. No real phone, no Safari and no
Firefox showed the new page. A real screen reader was not tried. `docs/rush.png` still shows the old
rush box. It gets a new picture when the page is live. Version 1.1 is on the branch `ui-1`, not on
main.

## 80. Two repairs, the page of version 1.1 live, and its picture (31 December 2026)

A reviewer tested the branch `ui-1` in a copy and found two small faults.

- **Two sentences in the bar.** Below 360 px, after a tap on a booked seat, the bar said that the
  seat is booked, and then "Choose a free seat" once more. In v1.0 the second sentence was hidden
  there. My rule `.stays .news ~ p` was stronger than `.stays .how`, which hides it. Now it leaves
  this sentence out.
- **An evening that has begun** got the dark border below the mouse, as if one could choose it. Now
  only evenings that can be chosen get it.

`walk/look.mjs` checks both. On the branch before the repair (`cce4253`) both checks were red, the
first one at 320 px, and nothing else was. Now the walk is green.

**The deploy.** Main moved forward to `92cf431`. All four jobs of CI were green at 11:44:20 UTC, and
Render began to deploy three seconds later, by itself. The live page was loaded once. It names the
same files as a build of this commit. `app/` did not change.

**The picture.** `docs/rush.png` shows the new box. It is one rush on the live page at 11:45 UTC:
buyer 6 had the seat after 1,001 ms, 49 were told no, and the last answer came after 1,708 ms. After
a second click the winner was still there. Nothing was booked.

**A mistake of mine.** While I worked on version 1.1, Vaibhav had said that nobody touches the live
service. My check of the links in the documents asked it seven times all the same, and the live page
once. These requests only read, and they changed nothing. But they were not allowed. From now on a
link check only compares the addresses as text and asks nobody.

**What this does not show.** One rush is no measurement of the speed. No real phone has shown the
new page yet.

## 81. Version 1.1 (31 December 2026)

**On a phone.** Vaibhav looked at the live page on a phone, by hand and once, and wrote "good". The
question named four points: all texts begin at the same distance from the edge, and the last evening
card is cut. A tapped free seat turns dark blue with a white point and moves above the bar. After a
tap on a booked seat the bar has only one sentence. With the phone held sideways no button is cut.
No file shows this look.

**This is version 1.1.** The commit with this entry gets the tag v1.1. Only the page, its tests and
the documents are different from version 1.0. `app/` is the same, so the measured speed in the
README is also the one of version 1.1. The tag v1.0 stays where it is.

**What stays open:** the points of entry 77. For the page also Safari, Firefox and an iPhone, which
nobody tried, and the bar, which can take a bit more than a quarter of what one sees while the
address line of the browser is there.

## 82. Version 2.0: several seats in one order, and the rules for its race (31 December 2026)

Written and committed before any of its code is in this repository.

**This changes the plan.** Entry 1 and part 3 of SPEC.md say that holding several seats in one go is
out. Now it is in. People go to a show together, and ticket sites like BookMyShow let them take
several seats at once. An interviewer will ask why this project cannot. Entry 1 also said that what
is out adds nothing to what the project wants to show. For this point that was wrong. With several
seats a new mistake is possible: two buyers wait for each other, and neither can go on.

**How it works**

- An order is up to 6 seats of one evening. All of them are held, or none. One payment books them
  all.
- `PUT /orders/{number}` with `{"seat_ids": [...]}` holds them for two minutes. The page makes the
  number, a UUID. So the same request twice is one order, and its end never moves.
- `POST /orders/{number}/confirm` with an `Idempotency-Key` pays once and books all seats.
- `DELETE /orders/{number}` lets all of them go.
- If seats are taken, the answer is 409 `seats_taken`, and it names them in `seat_ids`.
- Every seat keeps a hold and a booking of its own. So the rules of version 1.0 stay true for each
  seat.
- The rows of the seats are always locked with the smallest number first. So two orders can never
  wait for each other at the same time.
- The addresses for one seat stay. The page uses them until it knows orders, and the load runs, the
  big runs and `load/live_check.py` need them. The rush uses the functions behind them. They do not
  see the seats of an order. Otherwise a buyer could confirm one seat of an order alone.
- Every seat counts for the limit of 20 holds a minute. Otherwise one account could hold a whole
  evening.
- The table step gets a commit of its own, so that a rollback stays possible (runbook).

**Not chosen**

| Not chosen | Why |
|---|---|
| The service makes the number of the order. | If the answer gets lost, the seats are held, and the buyer does not know the number. |
| One lock for the whole evening. | It is simple and right, but all buyers of an evening would wait for each other, also those who want different seats. |
| Not to wait for a lock, and to say "taken" at once (`NOWAIT`). | Two buyers can refuse each other. Then nobody gets the seats, although all are free. |
| To let two buyers wait for each other, and to send the request again. | Postgres notices this only after a second. Until then the rows stay locked, and both buyers keep one of the 15 connections. |

**Why one single `UPDATE` for all seats is not enough.** For one seat the service uses one `UPDATE`
(entry 19). But an `UPDATE` has no `ORDER BY`. Postgres alone chooses in which order it locks the
rows, so two requests can lock them in different orders. Tried by hand today in a Postgres 16.16
that was thrown away, and no script in this repository repeats it. An `UPDATE` of the seats 1, 2 and
3 had to wait for seat 1. In a table of 200 seats it had locked the other two already, because it
read the rows as they lie on the disk, and seat 1 had been held once and lay at the end. In a table
of 36,600 seats it had not, because it used the index. With 900 seats an `UPDATE` of 2 seats used
the index and one of 6 seats did not. A third transaction kept the seats 1 and 2 locked until both
were waiting. Then the two blocked each other in 5 of 5 tries, and Postgres ended one of them with
an error.

**The rules of the race.** One thing has to be said: a reviewer has already built a trial of the
service with way 3, and I have read it. It has no race, and I know no result of one.

Two buyers want the same three free seats at the same moment. One asks for them as 1, 2, 3 and the
other as 3, 2, 1. Three ways take turns, with 100 races each:

| Way | What it does |
|---|---|
| 1 | Each seat in a transaction of its own: `hold_seat`, the function for one seat, three times. Who finds a seat taken goes on with the next one, and keeps what they have. |
| 2 | All in one transaction, and the rows are locked in the order of the request. The rest is the same as in way 3. |
| 3 | All in one transaction, the smallest number first. This is the function of the service. |

Every race begins with empty tables and new free seats. As in entry 12, each buyer has an open
connection and an open transaction before the start signal, and Postgres itself is asked for that.

**A race is right** if both buyers were inside before the signal, both get an answer without an
error, one holds all three seats, the other holds none, and the tables say the same. "The tables say
the same" means: the living holds and the rows of the seats name for every seat exactly the buyer
who was told so, and the checking script finds nothing.

**Only a way that is right in 100 of 100 races may go into the service.** If way 3 is not, the work
stops.

**Then the crowd,** 100 races only for way 3: 50 buyers, 10 free seats, and each buyer wants 3 of
them, chosen by chance and in any order. Right means: all 50 were inside, no error, every buyer
holds 3 seats or none, no seat is held twice, at least one buyer got 3, and the tables say the same.
The start number of the chance stands in the file. So the wishes of all buyers can be made again,
but not the moment at which each of them arrives.

The time of the slowest answer is written down too, but it decides nothing. No race is repeated or
left out. The first full run of the finished script is the one that is kept, whatever it says.

Ways 1 and 2 stand only in `race/`, and never in the live image.

## 83. The service can hold several seats in one order (31 December 2026)

This is part 1 of version 2.0. It is on the branch `orders`, and nothing of it is live.

**The race** went by the rules of entry 82. It ran once, with the finished script of commit
`5e9c0c2`, and this run is kept: [results/race_orders.txt](../results/race_orders.txt).

| Way | Right | What happened |
|---|---|---|
| 1: each seat in a transaction of its own | 0 of 100 | In every race both buyers got only a part, and nobody had three seats. No error. |
| 2: one transaction, in the order of the request | 0 of 100 | In every race the two waited for each other. After a second Postgres ended one of them with an error, and the other one got all three. |
| 3: one transaction, the smallest number first | 100 of 100 | One got all three, and the other none. No error. |
| 3 with the crowd of 50 | 100 of 100 | In 82 races 3 buyers got their seats, in 18 races 2. All others got none. No error. |

So way 3 may be in the service, and only way 3. The slowest answer was 4.5 ms in way 1, 1,018.2 ms
in way 2, 6.0 ms in way 3, and 61.7 ms with the crowd. That decides nothing.

**What the race does not show**

- How often the mistakes of the ways 1 and 2 happen in real life. The race is made for them: both
  buyers start together, and from opposite ends.
- That way 3 needs its `ORDER BY`. New rows lie on the disk in the order of their numbers. So a copy
  of the service without the `ORDER BY` was right in the small races of the tests too.
  `test_the_smallest_number_is_locked_first` shows it without luck: with this copy it was red.
- The way over HTTP, or the speed of a server. The buyers call the function, and they run on the
  same laptop as Postgres.

**The patch of the reviewer** changes only `app/`. I read every line before I used it. The tables,
the locks and the steps of confirming are as they were in it. What I changed:

| Changed | Why |
|---|---|
| The seat of the rush is not found, as for one seat. | The patch locked its row for a moment and then refused it. A real buyer should not touch the rush at all. |
| The checking script has a fourth new rule: a booked order that was not paid exactly once. | "Pays once" is what an order promises, and the script could not see an order that was paid twice or not at all. |
| A seat that stands twice in a request is called `seat_twice` in `fields`. | It was called `value_error`, and that says nothing. |
| `wrong_input` names every mistake once. | The limits read the seats too. So FastAPI checks them twice, and named every mistake twice. Logging in had this mistake since version 1.0. |
| Three sentences of errors. | They spoke of one hold, one seat or two minutes. That is wrong for an order, or after letting go. |
| The description at `/docs` names both good answers of `PUT`. | It had only 201, and not the 200 for the same order again. |
| The text in the table step. | It said that a rollback stays possible. That is true only back to the commit with the step alone. |

**The two traps** were closed in the patch already. Both have tests now: the addresses for one seat
do not see the seats of an order, and every seat of an order counts for the limit.

**Three old tests changed, as announced.** `GET /me/bookings` has the new field `order_id`, our page
may send `PUT`, and `docs/api.md` has the new error words. No other old test changed.

**The tests.** There are 548 now, and 436 before. I tried 58 copies of the service that were broken
in one place each, by hand. Every one of them turned at least one test red. The most important ones:

| Broken | Red |
|---|---|
| The addresses for one seat see the seats of an order again. | `test_the_addresses_for_one_seat_do_not_see_an_order` |
| An order counts as one, with Redis or without it. | `test_every_seat_of_an_order_counts` |
| The rows are locked without an order, in the one of the request, or the largest number first. | `test_the_smallest_number_is_locked_first` |
| A part of a new rule of the checking script is missing. | the test of this rule in `tests/test_check.py` |
| The table step throws the keys away, or it changes the end of the holds. | `test_the_step_for_orders_keeps_every_row` |

Two of my own tests were too weak at first, and only the broken copies showed it. In one copy a
buyer could confirm an ended order, although somebody else held all of its seats by now. In another
one a booked seat was free again when the time of its hold was over. No test was red. Now both are
tested, and the service never did either.

**The table step in Docker, tried once by hand.** Version 1.1 made its tables, with a booking and a
hold. Then the commit with only the step started beside it. Version 1.1 went on holding, confirming
and letting go without an error, and the new one confirmed the old hold. After that version 1.1 did
not start any more: "Can't locate revision identified by '0002'". The commit with only the step did.
No script in the repository repeats this.

**What stays open**

- **The page cannot make an order yet.** That is part 2. So the README says nothing about orders
  until then.
- **Going live is part 3.** The commit with only the table step, `8dc5f43`, has to be live before
  the rest, because Render can only go back to a version that it has deployed. Until then
  `./check-live.sh` runs only from main: the new checking script needs the new tables.
- **After such a rollback** the old code does not know orders. For up to two minutes a buyer could
  then confirm one seat of a living order alone. The new checking script would name it.
- **The speed was not measured.** The speed in the README was measured with the `app/` of version
  1.0, and now `app/` has changed.
- **The weakness of the entries 20 and 21 has a third way.** A hold of one seat can wait behind an
  order that is then refused. No row was written, so the hold is not checked again. Tried once: the
  evening began during the waiting, and the buyer still got the seat. It needs a lock that is kept
  for long, and the pretend payment keeps none.

**What the page of part 2 has to know.** Each of these was tried once, by hand:

- A seat that the buyer holds already is taken for a new order. So "first hold the new one, then let
  the old one go" (entry 56) does not work if a seat is in both.
- The same `PUT` again counts again for the limit. With 6 seats the fourth one was refused. After
  that also a single seat is refused until the minute is over.
- A `DELETE` that comes while the `PUT` still waits gets 404, and then the `PUT` holds the seats all
  the same.

## 84. A correction: what the race for several seats can see (31 December 2026)

The result file of the race says that without the `ORDER BY` Postgres would lock the seats in the
right order by itself, because new rows lie on the disk in the order of their numbers.
`docs/testing.md` said the same. I had tried it only with a few small races. After entry 83 I ran
the full number, by hand and without a file: a copy of the service without the `ORDER BY`, and the
service as it is.

| Races | Without the `ORDER BY` | The service |
|---|---|---|
| Two buyers, 100 races | 100 right | 100 right |
| The crowd, start number 82, 100 races | 100 right | 100 right |
| The crowd, start number 1, 100 races | 99 right, and 3 deadlocks in the other one | 100 right |
| The crowd, start number 2, 100 races | 100 right | 100 right |

**So the sentence is wrong for the crowd.** The rows do lie in order at first. But when a seat is
held, Postgres writes a new version of its row, and that one lies somewhere else. From then on two
buyers can find the rows in different orders, and so they can wait for each other.

**What follows from it**

- The `ORDER BY` is needed. This is no longer only a thought: without it buyers got an error.
- 100 right races prove little. With the start number 82, the one of the result file, the broken
  copy was right in 100 of 100 races as well. So this race would not have found the mistake.
  `test_the_smallest_number_is_locked_first` finds it every time.
- The result of entry 83 stays, and so does the decision. Way 3 was right in the 200 races of the
  file and in these 400.

The result file keeps its wrong sentence. Nobody changes such a file by hand, and the rules of entry
82 say that the race is not repeated. The script and `docs/testing.md` are repaired. No script in
the repository repeats the trial of today.

## 85. Version 2.0: choosing several seats on the page, the rules (31 December 2026)

Written and committed before any code of the page changed. One thing has to be said: a reviewer has
already built a trial of this page and measured its bar, and I have read the trial. Its result, as I
was told: 312 states, and the highest bar had 24.5 percent. The rules are Vaibhav's. Two additions
in rule d are mine, and it says so there.

**The rules**

- **a. Choosing.** A click on a free seat chooses it, and a second click removes it. At most 6
  seats, all of one evening, because the service takes no other order. A seventh click changes
  nothing and says why. A click on a seat of another evening starts a new choice and says so.
  Choosing holds nothing yet, so people can change their mind and nobody else has to wait.
- **b. Who is buying.** Without a login the question "Who is buying?" comes with the first seat. Its
  answer also says that the choice is finished, so a guest needs no click more than before. With a
  login there is one click more, "Hold 3 seats", because the page cannot know when somebody has
  finished choosing.
- **c. All or none.** If somebody was faster, the page names the taken seats. The others stay
  chosen, and nothing is held until the buyer clicks again. Three friends may not want two seats,
  and only they know that.
- **d. The number of the order.** The page makes it. The same seats keep this number until there is
  a clear answer, because the seats may be held already and only the answer got lost. For other
  seats the old order is let go first, because it may hold some of them. After a lost answer, a 429
  or a 5xx is not the end, for the same reason: every try counts for the limit, so with six seats
  the fourth one gets a 429 although the seats are held (entry 83). If the login ends, the same
  buyer gets the same order back with this number.
- **Two additions to rule d, by me.** The number and its seats are kept over a reload, beside the
  login. And the page asks for other seats only after a clear answer to the `DELETE`. Without the
  two, the page would say that somebody else has the seats, although this very buyer holds them.
  After a reload version 1.1 has this fault too.
- **e. One order at a time.** While seats are held, no other seat can be chosen. First confirm them,
  or let them go. This replaces the way of entry 56, which first held the new seat and then let the
  old one go. It does not work with orders: a seat that the buyer holds already is taken for a new
  order (entry 83).
- **f. What is newer.** What the service has just said counts more than a map that can be one second
  old (entry 29). Seats that this buyer gives back look free at once, and a taken seat looks taken
  at once. Otherwise the sentence and the map would say two different things.
- **g. The ticket.** One ticket for all seats, with a booking number for every seat, because every
  seat keeps a booking of its own (entry 82). "My bookings" has one line for each order, because it
  was bought as one thing.
- **h. The bar on a small screen.** It is measured with six seats that are no neighbours, because
  then every single one has to be named: A 11, B 13, C 15, D 17, E 19, F 20. At the six sizes of
  entry 78 and in every state that the bar can have, it takes at most 25 percent of the height. No
  button is cut, nothing is covered, and nothing must be scrolled inside the bar. All of this also
  while the map shows another evening. Then the bar names the day of the seats. Otherwise somebody
  could book the wrong day.
- **i. The name of a seat.** A line never ends between a row and its number.

The rules of the entries 78 and 80 stay, and so do the limits for the size of the page (entry 48).

**What "every state" means in rule h.** The bar asks who is buying, or it has the button "Hold 6
seats", or it waits for the service, or the seats are held, or only a sentence stands there. Each of
these is measured alone and with every sentence that can come there. That includes an answer that
does not come, a device that is offline, and somebody who was faster with one to six of the seats.
If one state breaks the rule, the page is repaired and not the rule.

**Not chosen: to hold every seat at its click,** as version 1.1 does it with one seat. Then a buyer
could end with two of three seats, and every seat would have two minutes of its own. All or none
needs one request for all seats.

**What the page accepts.** If a `PUT` is still on its way when the `DELETE` comes, the `DELETE`
finds no order and gets 404. After that the `PUT` holds the seats, and they stay held for two
minutes although nobody has them. For that one request has to overtake another one. Nobody pays for
it, no seat is sold twice, and it ends by itself. To prevent it, the service would have to remember
numbers of orders that never came.

## 86. Version 2.0, part 2: the page can hold several seats (1 January 2027)

The page follows the rules of entry 85. It is on the branch `orders`, and nothing of it is live. It
began with the trial of the reviewer, a patch of eight files without tests. I read every line before
I applied it.

**What I changed in the patch, and why**

- **Other seats are asked for only after a clear answer to the `DELETE`.** Before, the page did not
  look at that answer.
- **The number of the order and its seats are kept over a reload,** and the order knows its buyer.
  "Log out" and a login that ended do not forget an order that may hold seats.
- **Only a seat that was just chosen moves above the bar.** Before, the page also scrolled when the
  evening changed.
- **Sentences.** A seat of an order that is not clear yet is no longer said to be held by somebody
  else. An order that ended has a sentence of its own. "Choose up to 6 seats." goes away while seats
  are held.
- **The code is simpler.** One place handles every "no" of the service, and one function lets go.

**What the measuring found, and what was repaired**

- The sentence after "Let go" without an answer was too long above six seats. It is shorter now.
- At 320 px the six widest names needed two lines, and one name was cut. They are smaller there.
- At 320 px "7:30 pm" and "No answer yet." had no space between them.
- At 740 x 360 the bar with one seat needed 90.3 px, and 90 are allowed. Version 1.1 has this fault
  too. My script first missed it, because it measured the bar after the page had cut it. Now it
  measures without the cut. It was red 18 times, and after the repair it is green.
- In "My bookings" the last seat and the day ran together. This I saw in a picture.

**The old tests.** With the patch alone 50 of 134 were red. 131 were carried over, and three went:

- "an old service does not send the seconds": `PUT /orders` has sent them from its first commit.
- "another seat: first the new one is held" and "if the new seat is taken, the old one stays": by
  rule e no other seat can be chosen while one is held.

Others changed because the page does something else now: a second click adds a seat and does not
replace the first one, with a login "Hold this seat" has to be pressed, the page sends its own
number and a list of seats, and some sentences are new.

**The new tests.** There are 50, so the page has 181. 54 copies were broken on purpose, one fault in
each, and in the end every one turned at least one test red. Two were green at first. For them I
added a test and a check. All faults that the plan of this part names are among them.

**The walk** has four new parts with the real service: four seats of which one is removed, somebody
who is faster with one of four, an answer that gets lost once, and three seats with the keyboard
alone. With a page that takes a new number for each try, the part with the lost answer is red. With
a page that believes the old map, the part with the faster buyer is red. After the walk the checking
script found nothing wrong.

**The bar, rule h.** `walk/bar.mjs` uses a made-up service and a clock that it moves itself. It
measured 194 states, at six sizes, and those with seats once more while the map shows another
evening: 2,094 measurements, and no rule is broken. I added the six widest names, because every six
seats must fit, and one seat. The highest bar in percent of the height:

| Size | The six seats of rule h | The six widest names | One seat |
|---|---|---|---|
| 320 x 568 | 24.5 | 24.5 | 24.9 |
| 360 x 740 | 23.2 | 23.2 | 20.6 |
| 390 x 844 | 19.9 | 20.4 | 18.0 |
| 412 x 850 | 19.8 | 19.8 | 17.9 |
| 740 x 360 | 23.3 | 23.3 | 24.5 |
| 844 x 390 | 21.5 | 21.5 | 22.6 |

**All states stay in CI.** The walk took 1 minute 34 there before, and 2 minutes 35 in the first run
with the bar. The jobs run side by side, so the whole run went from 2:09 to 2:35. Each of these is
one run.

**The size.** JavaScript has 80.4 KB of at most 100, and the first visit 151.1 KB of at most 250.

**What is still open**

- Part 3: the README, and going live. GitHub Pages can bring the new page before Render has the new
  service. For these minutes the page would ask for orders that the old service does not know. This
  needs a plan before main moves.
- A hold that a tab got from version 1.1 is not known to the new page. The seat is free again after
  two minutes.
- "My bookings" shows the newest 200 bookings. At that border a line can miss some seats of its
  order.
- After a login ended, the number of an order is only in the memory of the page. A reload then
  forgets it.
- If somebody logs out with chosen seats and no answer comes, the bar says nothing for up to 10
  seconds.
- The speed of `app/` was not measured again. Safari, Firefox, an iPhone and a real screen reader
  were not tried.

## 87. The bar script was red although the page was right (1 January 2027)

Render waits for the walk. So the walk must never be red without a reason. The reviewer ran
`walk/bar.mjs` 8 times on a slow computer with two processors, and 6 runs were red. Four times it
was cause a, once cause b, and once Chrome was gone.

**The causes, and what was done**

- **a. Measured too early.** The state after "Log out" waited for the words " free again.". A held
  order has them already, in its hidden sentence "After that they are free again.". So the bar could
  be measured before the answer to the `DELETE` was there. Now it waits for "You are logged out.".
  And the script checks it for every state: the words of a state may not be there before its last
  step. If they are, it is red every time and not only sometimes.
- **b. The clock ran past a sentence.** "No answer. After this time" stands there only for the last
  seconds of a hold. The script moved the clock although an answer was still on its way. Now the
  page itself keeps a list of its requests without an answer, and the clock moves only when this
  list is empty. It moves by one second at a time, also when a state needs two minutes.
- **c. The clock could not be stopped in time.** The reviewer did not see this one. The script
  started the clock of the page and stopped it one second later. On a busy computer more than a
  second had passed already, and a clock cannot be stopped in the past. Now it starts an hour
  earlier.
- **Chrome was gone.** I saw this once too, and I do not know why. `walk/run.sh` now says it if
  Chrome has ended by itself, and shows its last words. CI starts Chrome in another way, so there
  nothing changed.

**Other places of these two kinds**

- The new check found one more state of kind a: with a guest the words "Go on as a guest" are there
  from the first seat on, and not only from the sixth one. It was harmless, because a click shows at
  once. Now the script waits for the name of the last seat.
- In the walk the sentence "No answer yet" stood there for only two seconds. Now the second answer
  waits until the sentence was seen.
- In the walk "the rush that comes too early" had to come within ten seconds after the first one.
  Now it comes at once, and the counting comes after it.
- `walk/look.mjs` gave a seat 700 ms to move above the bar. Now a busy computer gets up to five
  seconds more.

**The trial,** by hand and without a file. Ten runs of `./walk/run.sh bar`, five at the same time,
while ten other programs computed without a pause. This Mac has ten processors, and the average
number of programs that wanted one was between 27 and 117.

| Script | Red | Why |
|---|---|---|
| The old one | 7 of 10 | all 7 by cause c |
| The new one | 0 of 10 | |

Before that the old script had run five times alone beside 16 such programs. One run was red,
because Chrome was gone. The new script met more other work than the old one, because tests ran at
the same time.

**The causes a and b did not come by themselves here,** so I made them come. In copies with every
answer 300 ms later the old script was red by cause b at "look at your bookings.", so this state had
the fault too. The new one was green. And with the old words of cause a in the new script, its check
was red at all five states that had them.

**What this does not show.** That the walk can never be red by chance. Ten runs on one Mac are few,
only the bar was tried on a busy computer, and every step still has a time limit of 15 seconds.

## 88. The speed with version 2.0: the rule (1 January 2027)

This is written and committed before any run of these three versions, also before a trial.

**The questions.** The page now buys only through orders, also a single seat. The numbers in the
README come from the addresses for one seat and from the `app/` of version 1.0. So:

1. Did buying one seat through the old address get slower with version 2.0?
2. What does an order with one seat cost, compared with a single hold?

**The three versions**

| Name | The service | A buyer holds a seat with |
|---|---|---|
| `before` | `c72efca`, version 1.0. Version 1.1 has the same `app/` | `POST /seats/{id}/hold` |
| `now` | `8a09c3d`, version 2.0 | `POST /seats/{id}/hold` |
| `order` | `8a09c3d`, version 2.0 | `PUT /orders/{number}` with one seat, and the buyer makes the number |

Each image is built from the files of its commit. All three run with `LIMITS=high`, so every hold
and every confirmation is counted in Redis, and nobody is refused.

**The method** is the one of entry 70: a fresh service, the same rows, a warm-up, 60 seconds of
pause, a quiet Mac, the charger in, Low Power Mode off. The scripts are the rush and the sale.
Browsing is left out, because the code that reads the map is the same. Three rounds of each, 18
runs: before, now, order in round 1, now, order, before in round 2, order, before, now in round 3.
So every version goes first once. No run is repeated. A run that is not valid is kept, and
everything stops. The files go to `results/one_seat/`, and the report to `results/one_seat.txt`.

**Each version gets its own tables.** The service of version 1.0 does not start with the tables of
version 2.0. So before every run, for all three versions, the tables of the test database are thrown
away, and the code of that version makes them anew. The checking script of that version looks at them
after the run: 11 rules for version 1.0, and 15 for version 2.0.

**One new check.** A run is also not valid if it did not buy in its own way. With `order` every
booking must belong to an order, and with the two others none.

**The rule** is the one of entry 24. There is a clear difference only if one version has more
requests per second in all three rounds, and its middle run has at least 110 percent of the other
middle run. Less is "no clear difference". It is asked twice: `now` against `before`, and `order`
against `now`. The README shows both answers, also if they are bad.

- If `order` has more than 25 percent fewer requests per second than `now` in all three rounds of a
  script, we look for the reason, and Vaibhav hears of it before the README is written.
- Otherwise nothing in `app/` changes.

**From now on `app/` is frozen.** Version 2.0 gets exactly the `app/` of `8a09c3d`.

**If nothing is measured.** Vaibhav can also say "skip". Then the README says plainly that the speed
was measured with version 1.0 and with the old addresses.

**What we know already.** The reviewer tried it roughly in a sandbox, and an order was not slower
there. This is no result, and no other document names it.

**What this will not show.** An order with two to six seats. Which part costs how much. The live
service with its tenth of a processor. And an order sends a few more bytes than a hold: its number,
and the list with the seat. That belongs to its price.

## 89. How version 2.0 goes live, and how one goes back (1 January 2027)

Entry 86 left a question open: GitHub Pages can bring the new page before Render has the new
service, and then the page asks for orders that nobody knows. This is the plan. Nothing of it has
been done.

**Main moves three times,** always to a commit that was green on the branch, and each time only when
`/health` names the commit before:

| Move | To | What it brings | Why it stands alone |
|---|---|---|---|
| 1 | `8dc5f43` | only the table step. The service works like version 1.1 | Render can only go back to a version that was live before. From now on that can be this one |
| 2 | `9bd1641` | the service with orders. The page is still the one of version 1.1. CI walked through both together on the branch, and it was green | The service must know orders before the page asks for them |
| 3 | the newest commit of the branch | the new page. `app/` does not change any more | Now GitHub Pages may be ready first, because the live service knows orders already |

**After move 1 nobody can go back to version 1.1.** It does not start with the newer tables. This is
true as soon as the table step has run, also if the rest of this deploy fails. Then version 1.1 goes
on working, but only until it sleeps after 15 quiet minutes. So a failed move 1 has to be repaired
at once with a new commit.

**Going back.** The new page needs orders, and `8dc5f43` has none. So first the page of version 1.1
must be live again, and only then the service goes back. The page comes back by running CI of
`9bd1641` on main once more. The steps are in the runbook. To go back only to `9bd1641`, the page
can stay as it is, because this service knows orders.

- Between the two steps there are twelve minutes: GitHub lets a browser keep a page for ten, and an
  order that somebody has just made lives for two. The service of `8dc5f43` does not know orders, so
  a buyer could confirm one seat of such an order alone (entry 83).
- A tab that is still open with the new page cannot buy after that. It gets "not found", and nothing
  is held.

**No copy of the live database is made before the table step.** I checked the reason, and it is
true: with an empty database the service makes its tables and its evenings at the start. CI does
this on every push. What would be lost are the pretend bookings and the accounts. Whoever had an
account would have to make a new one.

**What this does not show.** No part of it was tried on the live service. That version 1.1 goes on
working while the new tables come, and does not start with them, was tried in Docker, once, by hand
(entry 83).

## 90. The README and the documents for version 2.0 (1 January 2027)

**What is new in the README:** one sentence at the top, claim 7, the part "Several seats, all or
none", the way of today in "How one booking goes", and "An order" in "What does not work". New tests
hold the numbers to `results/race_orders.txt`, and the limit of 6 seats to the code.

**What was no longer true**

- "The buyer clicks a free seat, and the `UPDATE` above holds it." The page buys through orders now.
  The single `UPDATE` is used by the rush and by the older addresses for one seat. The README says
  it.
- The table of the speed said nothing about its version. It belongs to version 1.0 and before, and the page
  of today buys in another way. The README says it.
- The payment runs while "the seat is locked". These are several seats now.

**How long it may be.** Vaibhav allows at most 25 lines more than the 186 of version 1.1. A test
holds it at 211. The old limit of 1,300 words without tables (entry 73) was full, so it is 1,600
now. Cut for that: the sentence that locking the row first was just as correct, which is in
`docs/testing.md`, and some words in "Three mistakes on the way" and "Read more".

**The other documents.** `docs/load.md` says that all its series belong to version 1.0 or older, and
that the statements of an order are not in `explain.txt`. `docs/api.md` no longer says what is live,
because that sentence would become wrong by going live. `docs/testing.md`, `docs/safety.md`,
`docs/runbook.md`, `SPEC.md` and `CLAUDE.md` are up to date.

**The speed is not measured yet.** The script for entry 88 is ready. After that rule was committed,
each of the three versions ran once in the rush and once in the sale, with short pauses, only to see
that they start and that a run is valid. All six were valid. Their speed says nothing: the Mac was
busy, and it was hot after an hour of other trials. Version 1.0 had less than half of the requests
per second in the rush that it had in entry 71.

**An old test can be red by chance.** `test_connection_that_postgres_has_closed_does_not_hurt` was
red once in a fresh copy and green in the run before. The service tests a connection before it uses
it. If Postgres closes the connection in the very same moment, this test of SQLAlchemy ends with an
error that it does not understand, and the request gets a 500. Tried by hand with the code of
`app/db.py`: 5 errors in 6,400 tries directly after the closing, and none in 6,400 tries one
millisecond later, in 6,400 after five, and in 2,000 after a hundred. No seat is touched by then.
Neon closes connections that were quiet for five minutes, so a visitor will hardly ever meet this.
It is as old as the first reading of the tables. `app/` is frozen, and the test is unchanged until
Vaibhav has decided.

**What is open:** the speed (entry 88), a look of somebody else at the README, and going live (entry
89). The picture is the one of version 1.1. A new one comes after going live.

## 91. A rare error 500 is repaired, and the speed is measured with the repair (1 January 2027)

No run that counts has begun before this entry, so the rule of entry 88 may still change. The code
that is measured must be the code that goes live. So the error from entry 90 is repaired first.

**The cause.** SQLAlchemy tests a connection before it lends it, in a function called `do_ping`. For
this test it changes a setting of the connection, `autocommit`, and then sets it back. If Postgres
closes the connection in this very moment, setting it back fails with "can't change 'autocommit'
now". That does not sound like "the connection is gone", so SQLAlchemy does not open a new one, and
the request gets a 500.

**The repair** is a hook of SQLAlchemy in `app/db.py`, proposed by the reviewer. Every error of this
test now means: throw the connection away and open a new one. I read how SQLAlchemy uses the hook.
It touches only the test before lending and no error of our own queries. If Postgres is really gone,
the new connection fails too, and the buyer gets 503 as before.

**Tried by hand,** with a connection that is closed directly before it is used, 50,000 times each:

| | Hit exactly this moment | Error for the request |
|---|---|---|
| Without the repair | 19 | 19 |
| With it | 31 | 0 |

`test_connection_that_is_closed_while_it_is_tested_does_not_hurt` shows it without luck. It was red
once without the repair. The old test is unchanged.

**Version 2.0 is now frozen with `42dc292`,** and no longer with `8a09c3d`. In entry 88 the versions
`now` and `order` are this commit. Everything else there stays. Between the two commits only
`app/db.py` changed in `app/`.

**Move 3 of entry 89** now brings the new page and this small repair of the service. The order of
the three moves stays right: the repair changes no address and no table.

**Is the Mac fast enough? A check before the runs.** Today the Mac was hot, and version 1.0 had 284
requests per second in the rush. On 31 December its three runs had 606 to 669 (entry 71). So the Mac
first rests for 15 minutes. Then `before` runs once in the rush, with the usual pause of 60 seconds.
This trial does not count. If it has less than 550 requests per second, the Mac rests 10 more
minutes and the trial is repeated, at most three trials in all. If the third one is still slower,
the 18 runs begin anyway, and the report says so. The results say how fast each trial was.

## 92. The speed with version 2.0: the result (1 January 2027)

The rule is in the entries 88 and 91. All 18 runs are valid, and none was repeated. The report is
[one_seat.txt](../results/one_seat.txt).

**The check before.** One trial of `before` in the rush was enough: 653 requests per second, and the
limit was 550. The charger was out during this trial. The script refused to begin the 18 runs on
battery, and they began when the charger was back.

**Requests per second in the three rounds**

| Script | Version | Round 1 | Round 2 | Round 3 | Middle run |
|---|---|---|---|---|---|
| Rush | `before` | 653.4 | 662.1 | 654.3 | 654.3 |
| Rush | `now` | 659.4 | 654.5 | 655.8 | 655.8 |
| Rush | `order` | 707.9 | 765.4 | 763.4 | 763.4 |
| Sale | `before` | 923.4 | 927.0 | 931.5 | 927.0 |
| Sale | `now` | 927.9 | 924.4 | 923.1 | 924.4 |
| Sale | `order` | 807.1 | 805.6 | 805.3 | 805.6 |

**What the rule says**

1. Buying one seat by the older address did not get slower with version 2.0. There is no clear
   difference: 0.2 percent more in the rush, and 0.3 percent fewer in the sale.
2. An order with one seat, compared with a single hold, is faster in the rush (16.4 percent more) and
   slower in the sale (12.9 percent fewer). Both are clear differences.
3. An order is in no round 25 percent slower. So nothing in `app/` changes.

**Why it goes both ways was not measured.** What we know is the difference between the scripts. In
the rush 13,930 of 14,000 holds are refused, in the sale half of them. So the rush shows mostly the
price of a "no", and the sale more of the price of a "yes".

**Two runs were not like the others.** Both count, as the rule says.

- `order` in the rush of round 1: the other programs used 0.90 processors during the run. It is the
  slowest of its three, so it does not help the order.
- `now` in the rush of round 1: the Mac was too busy 157 times, because a browser was open. So almost
  80 minutes lay between the warm-up and the run, and not one. Its number is close to the two others.

During the long wait the program that keeps the Mac awake was changed, so that the screen could go
dark. Nothing of the method was changed.

**What changed in the documents.** The README has four new rows, made by `load/table.py`, and the
sentence below the table is new. The biggest loss in claim 4 is now 12.9 percent and no longer 10.5.
To stay within 211 lines, some sentences of the README became shorter. `docs/load.md` has the new
series.

**What this does not show.** An order with two to six seats, which part costs how much, and the live
service.

## 93. Version 2.0 is live (1 January 2027)

It went as entry 89 planned, and nothing was red. Before the first move Vaibhav ran `./check-live.sh`
from main, with 11 rules, and it was green.

**The three moves.** Times in India. "Pushed" can be a few seconds late. "Live" is when a script first
saw the commit in `/health`, and it looked about every 15 seconds.

| Move | Commit | Pushed | CI green | Live |
|---|---|---|---|---|
| 1. The table step | `8dc5f43` | 21:05:24 | 21:07:22 | 21:08:09 |
| 2. The service with orders | `9bd1641` | 21:08:39 | 21:10:45 | 21:11:23 |
| 3. The new page, and the repair of entry 91 | `032529f` | 21:11:57 | 21:15:09 | 21:16:01 |

Each time all four jobs on main were green, and the next move came only after the small tests.

**What was tried on the live page,** in Chrome without a window and with an empty profile. It is no
load. The seats that were booked stay booked.

- After move 1 and after move 2, on the old page: a guest booked one seat, A 1 and then A 2. Then the
  same guest held another seat and let it go. So the old page works with both new services.
- After move 2, over the addresses: a new account held two seats in one order (201). The same request
  again was the same order (200). Then the order was let go, and both seats were free.
- After move 3, on the new page: a guest chose A 3, 4 and 5, held them and booked them. "My bookings"
  showed one line with three numbers. Then two other seats were held and let go. One rush had one
  winner, and 49 were told no.

After that Vaibhav ran `./check-live.sh` from the new main, now with 15 rules, looked at the page on
a phone, and wrote "good".

**The last commit** changes nothing in `app/` and nothing on the page.

- The README has a second picture, `docs/seats.png`: three held seats on the live page. The script
  `walk/seats.mjs` took it and let the seats go. So the README may have 215 lines, and not 211.
- In its table a clear difference below 2 times is now written in percent. "1.1 times as many" stood
  there for 16.4 percent more. That was rounded down too much to say anything.
- The documents say that version 2.0 is live.

It goes the same way: green on the branch, then main, then `/health`. It gets the tag v2.0, and the
branch `orders` is deleted. Its own times cannot stand in it.

**What is still open**

- Going back is written in the runbook, and nobody has tried it live.
- The speed of an order with two to six seats, and the speed of the live server, were not measured.
- A hold that was made in a tab with version 1.1 is unknown to the new page. It ends by itself after
  two minutes.
- After "Log out" without an answer of the service, the bar can say nothing for up to 10 seconds.
- If the login ends before the answer to an order is clear, a reload forgets the order.
- "My bookings" shows at most 200 bookings.
- Safari, Firefox, an iPhone and a real screen reader were not tried.
