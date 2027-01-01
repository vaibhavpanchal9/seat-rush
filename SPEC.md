# Seat booking under load: the plan

Repository: `seat-rush`.
Agreed on Saturday 26 December 2026, before the first line of code. When the plan changes, the change and its reason go into `docs/decisions.md`, and this file is brought up to date. The first changes came on the evening of the same day, after a review: entry 6 of the log. The biggest one came on 31 December 2026, after version 1.1: version 2.0, in which a buyer can hold several seats together (entry 82, and the end of part 6).

---

## 1. What this project is

A small ticket service for one show. The show plays every evening, and every evening has 200 seats of its own. Many buyers want the same seat at the same moment, and exactly one of them may get it.

The project shows two things, with tests and with measurements:

- the service never sells a seat twice;
- how fast it stays when many buyers come at once, and what each change did to its speed.

Most of the work is in the backend, the database, and everything needed to run a service: Docker, CI, a deploy, logs. The budget is zero, so it uses free tiers only.

---

## 2. What the finished project must prove

Every claim in the README comes from this table. A claim without its proof is not written.

| # | Claim | How it is proven |
|---|---|---|
| 1 | A seat is never sold twice. | A rule inside the database makes a second booking of the same seat impossible. A checking script reads the tables after every test and every load run. It also reports two holds of one seat at the same moment, because with the rule on, the number of double bookings is always zero. |
| 2 | When many buyers want one seat at the same moment, exactly one gets it. | A test sends 200 buyers at one seat at the same moment, many times over. Its result file also says how many of them were inside the database at the same time. |
| 3 | A request that is sent twice books once. | Tests repeat the same "confirm" with the same key. |
| 4 | The effect of each change on the speed is measured and shown, also when it is small or bad. | Load runs before and after, saved as files. The README's table is built from those files by a script. |
| 5 | The service stays correct when Redis is down. | A drill: Redis is stopped in the middle of a load run. |
| 6 | A commit with a failing test never reaches the live service. | Shown once on purpose, and written down. |
| 7 | Version 2.0: of up to six seats a buyer gets all or none, and two orders never wait for each other at the same time. | Two buyers want the same three seats from two sides. Three ways to hold them are raced 100 times each, and only a way that is right in every race may go into the service. Then 100 races with 50 buyers. |

Numbers are never estimated and never rounded in our favour. Before a test decides something, its rule goes into `docs/decisions.md` and is committed.

---

## 3. What is in and what is out

### What a buyer can do

| # | Feature | Stage |
|---|---|---|
| F1 | See the coming evenings, and the seat map of one evening: free, held, booked. | 1 |
| F2 | Make an account and log in. An account is a name and a password. No e-mail address is asked for. | 2 |
| F3 | Hold a free seat. A hold lasts 2 minutes. | 3 |
| F4 | Confirm the hold with a pretend payment. The seat is then booked. | 3 |
| F5 | Let a hold go, or let it run out. The seat is free again, by the clock. | 3, 5 |
| F6 | See my bookings. | 5 |
| F7 | Get a clear answer when something does not work: seat taken, hold ended, no seat free, slow down. | 3, 4, 6 |
| F8 | On the page: watch "the rush". 50 pretend buyers go for one seat at the same moment, and one wins. | 6 |
| F9 | Hold up to 6 seats of one evening together, all or none, and pay once. | 2.0 |

### What works behind the scenes

| # | Part | Stage |
|---|---|---|
| B1 | The guard in the database (claim 1). | 1 |
| B2 | The fix for the race between two buyers (claim 2). | 3 |
| B3 | Keys that make a repeated request harmless (claim 3). | 3 |
| B4 | A copy of the finished seat map for one second, in the memory of the service, so that reading it is cheap. | 4 |
| B5 | Limits on how often one buyer, or one internet address, may ask. | 4 |
| B6 | Health, readiness, metrics and logs. | 5 |
| B7 | Load tests with k6, with their result files. | 4 |
| B8 | Docker Compose, CI, and a deploy that waits for green tests. | 0, 1, 5 |

### What is stored about a buyer

The name they choose, a hash of the password, the moment when the account was made, their holds and their bookings, and since version 2.0 their orders. For the limits, their internet address is kept for a short time, in Redis or in the memory of the service, and then forgotten. Nothing else. The README says this too, and it names the orders when version 2.0 goes live.

### What is out

The README will say each of these plainly.

- Real payments, card numbers, refunds. The page never asks for card details.
- Giving a booked seat back. A booking is final.
- A cap on how many seats one buyer may book. An order has at most 6 seats, but a buyer can make several orders.
- Changing an order. A buyer lets it go and makes a new one.
- E-mail, password reset.
- A screen to create shows. Shows come from a seed script.
- A waiting list, or a queue in front of the sale.
- Live updates by WebSocket. The page asks again every few seconds.
- A background worker, several copies of the service, several regions.
- A dashboard for the metrics.

---

## 4. How it is built

| Part | Tool | Why this one |
|---|---|---|
| The service | Python 3.12, FastAPI | Requests are typed, and the API describes itself. |
| The database | PostgreSQL 16, SQLAlchemy 2, Alembic | The truth about every seat lives here. Alembic keeps each change to the tables as a numbered step. |
| Fast memory | Redis | The counters for the limits. The copy of the seat map lies in the memory of the service (entry 29 of the log). |
| Tests | pytest, against a real Postgres and a real Redis | A race cannot be tested against a fake database. |
| Load tests | k6 | Free, runs on the Mac, scripts are short. |
| The page | React, TypeScript, Vite | Typed, and quick to build and to test. |
| One environment | Docker, Docker Compose | Lint and tests run inside the image, by the same command on the Mac and in CI. Which Python the Mac has does not matter. |
| CI and deploy | GitHub Actions | Tests on every push. Nothing goes live with a failing test. |
| Hosting | Render (service), Neon (Postgres), Upstash (Redis), GitHub Pages (page) | All free. Their limits are in part 12. |

### How one booking goes

1. The page asks for the seat map of one evening. The service has a copy in its own memory for one second. If there is none, it makes a new one from Postgres.
2. The buyer clicks a free seat. The service tries to hold it in Postgres. Of all buyers who try at that moment, one gets "held" and the others get "taken".
3. The page shows a countdown of 2 minutes.
4. The buyer confirms. In one transaction the service locks the seat's row, checks that the hold belongs to this buyer and is still alive, takes the pretend payment, writes the booking, and writes "booked" into the seat's row.
5. If the buyer does nothing, the hold runs out by the clock and the seat counts as free again.

Step 4 needs both, the lock and the "booked" in the seat's row. A hold can end while its payment runs. Without both, another buyer is then told "held", and the first one is still told "booked".

With a real payment, step 4 would have to be different: no row may stay locked while a bank answers. There the hold would first be made longer. This is not built.

### How an order of several seats goes (version 2.0)

1. The page makes a number for the order and sends it together with the seats. If the answer gets lost, it sends the same request again, and that is still one order.
2. In one transaction the service locks the rows of all these seats, the smallest number first, and then looks at them. If all are free, every seat gets a hold of its own, and all of these end at the same moment. If one is taken, nothing is held, and the answer names the taken seats.
3. The buyer confirms once. In one transaction the service locks the same rows in the same order, checks all holds, takes one pretend payment, and writes a booking and "booked" for every seat.

Why the smallest number first: one order has locked seat 1 and wants seat 3, and another one has locked seat 3 and wants seat 1. Then both wait for each other, and neither can go on. This is called a deadlock. If everybody begins with the smallest number, it cannot happen.

Every seat keeps a hold and a booking of its own. So the rules of version 1.0 stay true for each seat.

### Five choices that are fixed from the start

1. **Postgres decides who gets a seat. Redis never does.** The seat map may be a second old. The hold itself is always decided in Postgres.
2. **No background worker.** The free tier has none. A hold carries its end time, and an ended hold counts as free.
3. **The plain, blocking way of handling requests** (no async database code). It is easier to explain line by line. If the load numbers show a limit, the limit is written down, not hidden.
4. **One copy of the service.** Nothing that decides about a seat lives inside the process, but several copies are not built or tested.
5. **The big load tests run on a laptop**, against Docker Compose. The free servers are too small for real numbers. The README says so next to every number.

---

## 5. The calendar

Sundays are off: 27 December and 3 January.

| Stage | Date | What | Done when |
|---|---|---|---|
| 0 | Sat 26 Dec, evening | The plan is agreed. Repository, skeleton, CI. | CI is green on the first push. |
| 1 | Mon 28 Dec | Accounts at the hosts. Tables with the guard against a second booking, seed, reading. | The live service returns the seat map of the next evening: 200 free seats. |
| 2 | Tue 29 Dec | Accounts for buyers. The checking script. The simple hold, and the bug it has. | A result file shows two winners for one seat. |
| 3 | Wed 30 Dec | One seat, one winner. Holding and confirming. | Every check holds over repeated runs, and it is live. |
| 4 | Thu 31 Dec, Fri 1 Jan | Load: measure, then connections, cache, limits. | Four measured rows from files, zero double bookings. |
| 5 | Sat 2 Jan | Letting a hold go, my bookings. Running it: logs, health, deploy gate, runbook, metrics. | A failing test on main does not deploy. |
| 6 | Mon 4 Jan, Tue 5 Jan until noon | The page. | A stranger books a seat from a phone. |
| 7 | Tue 5 Jan, afternoon | Write-up and the tag v1.0. | Every number in the README traces to a file. |

There is no spare day. Part 9 says what is cut first when a stage runs over.

All stages were done by 31 December 2026. Version 2.0 is not in this table. Its three parts are at the end of part 6.

---

## 6. The stages in full

A task that moves to another day keeps its number. So 3.3 is done on Monday, 3.9 on Tuesday, 3.5 and 3.8 on Saturday. The rows of a table stand in the order of the work.

### Stage 0. Agree and set up (Sat 26 Dec, evening)

**Goal:** an empty project that already tests itself.

| No. | Task |
|---|---|
| 0.1 | The plan is read and agreed. |
| 0.2 | The plan is checked for what is unclear, missing or not realistic, and corrected (part 7). |
| 0.3 | The git repository, with `SPEC.md` (this plan), `CLAUDE.md` (the rules for this project), `docs/decisions.md` with its first entries (why this project, the stack, what is out, what was corrected), and a README that claims nothing yet. |
| 0.4 | The skeleton: one package with a FastAPI service and `GET /health`, the first tests, pinned dependencies, lint. |
| 0.5 | `Dockerfile` and `docker-compose.yml` with three parts: the service, Postgres, Redis. |
| 0.6 | CI: lint, tests with Postgres and Redis beside them, the build of the live image, and one start of it, which must answer `/health`. A run with a skipped test fails. |
| 0.7 | The public repository on GitHub. First push. |

**Done when:** CI is green on the first push, and `docker compose up` answers `/health` on the Mac.

---

### Stage 1. Tables and reading (Mon 28 Dec)

**Goal:** the seat map of a real show, read from a real database, live.

| No. | Task | When |
|---|---|---|
| 1.1 | Accounts and wiring: a Neon project, an Upstash database, a Render web service. Before that, a look into Render's settings: no payment card may be linked to the account (part 12). All three are made in Singapore, and Neon gets Postgres 16, not the 18 that it takes by itself. Render and Neon cannot change this later. Secrets go into `.env` and into Render's settings, nowhere else. | morning |
| 1.2 | The skeleton is live: `/health` answers at Render's address. Render's setting "After CI Checks Pass" is on from this first deploy. | morning |
| 1.3 | The table design, written in the log first: which tables, which rules inside the database, where the state of a seat lives, and why. Two things are already fixed. A table `holds` gives every hold an id, an owner and an end, because 3.5, 3.7 and 3.9 need them. And the seat's own row can say "booked", because confirming writes it there (3.7). | morning |
| 1.4 | The tables as code, and the first Alembic step: buyers, shows (one row for each evening), seats, holds, bookings, keys. The setting `pool_pre_ping` is on from the start: it tests a connection before it is used. Neon closes idle connections after 5 quiet minutes, and without the setting the next request fails. | afternoon |
| 3.3 | The last guard, always on: a UNIQUE rule, so that a second booking of a seat cannot be stored, whatever the code does. | afternoon, with 1.4 |
| 1.5 | A seed script. For the page: a small hall of 200 seats, for every evening of the next six months, counted from the day on which the script runs. For load tests: a big hall of 5,000 seats. Started again, the script adds only what is missing. | afternoon |
| 1.6 | Reading: `GET /shows` (the coming evenings, with the number of free seats), `GET /shows/{id}`, `GET /shows/{id}/seats`. A seat whose hold has ended counts as free. An answer is compressed when the client accepts it. | afternoon |
| 1.7 | Tests against a real Postgres. Each test starts from clean tables. | afternoon |
| 1.8 | When the service starts, it runs the Alembic steps and then the seed script for the small hall. So the live database gets its evenings, and every later start adds the missing ones. Deploy. | evening |

**Done when:** the live address returns 200 seats for the next evening, all free, and CI is green.

---

### Stage 2. Buyers, the first hold, and the bug (Tue 29 Dec)

**Goal:** see the mistake with our own eyes before fixing it.

| No. | Task | When |
|---|---|---|
| 2.1 | Sign up and log in: `POST /auth/signup`, `POST /auth/login`, `GET /me`. A name has 3 to 20 characters: a to z, digits, `-` and `_`. It is stored in small letters, so "Asha" and "asha" are one buyer. The page asks for a made-up name, not a real one. A password has 8 to 128 characters and is stored only as a hash. The settings of the hash are chosen for the free server and written into the log: with those of FastAPI's own example, about eight logins at once would fill its memory. Logging in gives a signed token that ends after an hour. | morning |
| 2.2 | Tests for accounts: a wrong password, a taken name, an ended token. | morning |
| 2.3 | The rule, in the log, before any run: "correct" means that of the buyers who ask for one seat at the same moment, exactly one gets it, and the tables show one hold. | noon |
| 2.4 | The simple hold: read the seat, then write it. This is the textbook mistake, built on purpose. It can only be chosen in tests. It never runs on the live service. Every hold gets its end here, and an ended hold counts as free, so that the later fixes are built and compared in their final form. | afternoon |
| 3.9 | The checking script: it reads the tables and reports any seat sold twice, any booking without a hold, more seats sold than exist, and two holds of one seat at the same moment. It also reports a hold that began after the hold that was booked, a booking whose seat or buyer is not the one of its hold, and a seat whose row does not agree with holds and bookings. After the race with the simple hold it must turn red. This shows that it can fail. | afternoon, before 2.5 |
| 2.5 | The race test: 200 buyers, one seat, the same moment, a real Postgres, repeated many times. The number of threads and of database connections is set on purpose, and the test counts how many buyers were inside the database at the same time. | afternoon |
| 2.6 | The result goes into `results/race_simple.txt`: in how many runs more than one buyer won, and how many buyers were inside the database together. | evening |
| 2.7 | Deploy the accounts. | evening |

**Done when:** the result file shows that the simple way gives one seat to more than one buyer, the checking script turns red after that race, logging in works live, and CI is green.

---

### Stage 3. One seat, one winner (Wed 30 Dec)

**Goal:** the heart of the project. After this day the service is correct.

| No. | Task | When |
|---|---|---|
| 3.2 | Fix B, built first: one statement that changes the seat only while it is still free, and says whether it did. An ended hold counts as free in the same statement. | morning |
| 3.1 | Fix A: lock the seat's row while one buyer decides (`SELECT ... FOR UPDATE`). | morning |
| 3.4 | The rule first, then the comparison of A and B: both must be correct, and their speed is measured. Result in `results/race_fixes.txt`. One is chosen, with the reason in the log. If the comparison is not finished at noon, fix A is dropped. | until noon |
| 3.6 | `POST /seats/{id}/hold` with clear answers: 201 held, 409 taken. A buyer who already holds the seat gets the same hold back, with the same end (200). A seat of an evening that has begun cannot be held. | afternoon |
| 3.7 | `POST /holds/{id}/confirm` with an `Idempotency-Key`. One transaction locks the seat's row, checks the hold, takes the pretend payment, writes the booking, and writes "booked" into the seat's row. This lock stays, also when fix A is dropped. Only the buyer who has the hold may confirm it. A hold that was taken before the evening began may still be confirmed after the start. The same key again returns the same booking. An ended hold answers 410. The pretend payment can be made to fail in tests. The tests are written with it: the same key twice, confirm after the end, two confirms at the same moment, another buyer's hold, and a hold that ends while its payment runs and another buyer asks for the seat. | afternoon |
| 3.10 | Tests, the big runs: 200 buyers and 1 seat, repeated. 1,000 buyers and 200 seats: 200 bookings, none double. | evening |
| 3.11 | Deploy. The checking script runs once against the live tables. | evening |

**Done when:** every check holds over repeated runs, the result files are written, the choice is in the log, and holding and confirming work live.

---

### Stage 4. Load: measure, then improve (Thu 31 Dec and Fri 1 Jan)

**Goal:** honest numbers, before and after each change.

| No. | Task | When |
|---|---|---|
| 4.1 | k6 on the Mac. | Thu morning |
| 4.2 | Three scripts in `load/`: the rush (many buyers, one seat), the sale (buyers across the big hall: seat map, hold, confirm), browsing (seat map only). The buyers log in before the measuring starts. Logging in is measured on its own. A fourth script sets the tables back before every run: all seats free, no holds, no bookings, no keys. It refuses every database except the one in Docker, and a test shows it. | Thu morning |
| 4.3 | The method, in the log, before any run: the machine, the settings, the tables set back before every run (4.2), three runs each and the middle one counts, the charger in, nothing else running, and a pause between runs, because a hot laptop is slower. A run with a change is compared with a run without it from the same day. What is measured: requests per second, the time of the middle request and of the slowest 5% and 1%, errors, double bookings. | Thu noon |
| 4.4 | Run 1, as built. The result file and the checking script's output are saved. | Thu afternoon |
| 4.5 | Set the number of database connections on purpose, and change nothing else. Run 2. Then look at the slow statements with `EXPLAIN ANALYZE`. If an index is missing, it gets a run of its own. If none is missing, the load report (7.2) says so. | Thu evening |
| 4.6 | Friday starts with Thursday's last run once more, for the comparison within one day. Then a copy of the seat map for one second. The runs compared Redis with the memory of the service, and the memory was taken (entries 28 and 29 of the log). It is not thrown away when a seat changes. Every call to Redis gets a short time limit: with the default settings a request waits for seconds when Redis is stopped, and longer when it hangs. Run 3, with the share of reads that Redis answered. | Fri morning |
| 4.7 | Limits in Redis: per buyer and per internet address, on signing up, logging in, holding and confirming. Reading gets a limit per internet address too, because the traffic at Render is limited (part 12). It is counted in the memory of the service, not in Redis. Too many requests get 429 and the time to wait. The service reads a visitor's address from a header only when a setting says so, and only the part that a visitor cannot fake. In the load test every buyer has an address of its own. The numbers are in entry 30 of the log. Run 4: a greedy client is slowed, the others are not (entry 31). | Fri afternoon |
| 4.8 | Redis down: the map does not need Redis, and the limits do not open: the service counts in its own memory until Redis answers again (entry 30 of the log). A line in the log says it, and so does `/ready`. This is decided, and tested. The drill: stop Redis during a run, and let it hang during another one. Bookings stay correct, and the time limit (4.6) holds. | Fri afternoon |
| 4.9 | A script (`load/table.py`) builds the README's table from the result files. A test holds the README to those files. | Fri evening |
| 4.10 | A small check against the live free service, on the last evening on sale: 10 buyers for a minute, labelled as such. It was done on 30 December (entry 35 of the log). | Fri evening |

**Done when:** the table has four measured rows from files (five if an index was missing), the checking script found nothing after any run, and the Redis drill is written down with what was seen.

---

### Stage 5. Running it (Sat 2 Jan)

**Goal:** the last two features for the page, and what a service needs besides its features.

| No. | Task | When |
|---|---|---|
| 3.5 | `DELETE /holds/{id}` lets a hold go. Only the buyer who has the hold may do this, and a test shows that another buyer cannot. It locks the seat's row first, like confirming (entry 37 of the log). | morning |
| 3.8 | `GET /me/bookings`. No new table step (entry 38 of the log). | morning |
| 5.1 | Logs as one JSON line per request, with a request number and the time it took. No password, no token and no address of a visitor in any log. | morning |
| 5.2 | `/health` says the process is up, and which commit runs. `/ready` says the database and Redis answer. `/ready` was built earlier, together with 4.8: without it nobody would notice that Redis is down. | morning |
| 5.4 | One shape for every error. A time limit on database statements. All settings from the environment. `.env.example` with names only. | afternoon |
| 5.6 | Proof of claim 6, before 5.5: a commit with a failing test is pushed to main on purpose and does not go live. Then it is taken back by a normal commit, and that one goes live. This is the only exception from the rule that main moves only when CI is green. It is in the log. | afternoon |
| 5.5 | The deploy gate, on since the first deploy (1.2), is checked and written down. The Alembic steps run at the start. The way back is written and tried once. Render's rollback switches automatic deploys off, so "After CI Checks Pass" is switched on again after it. | afternoon |
| 5.7 | Safety basics, checked and written down: hashing, the token's end, which page may call the service, checked inputs, the limit on logging in, and that a buyer reaches only their own holds and bookings. | evening |
| 5.8 | `docs/runbook.md`: what to do when the service sleeps, the database cannot be reached, Redis is down, a deploy is bad, a free limit is hit, or Upstash has deleted the free Redis (part 12). | evening |
| 5.3 | `/metrics`: counts and times for each method, route and status. Holds won and lost and refusals can be read from that, bookings only roughly (entry 41 of the log). Plain text. No dashboard. | evening, last |

**Done when:** letting a hold go and my bookings work live, `/ready` and `/metrics` answer live, the failing commit did not deploy, and the runbook holds each drill with what was seen.

**Done** on 30 December 2026, three days early (entries 37 to 47 of the log). Three cases of the runbook have no drill, and it says so: a used-up limit, a leaked secret, and a red checking script.

---

### Stage 6. The page (Mon 4 Jan, and Tue 5 Jan until noon)

**Goal:** a stranger understands the project in a minute and can book a seat.

| No. | Task | When |
|---|---|---|
| 6.1 | `web/`: React, TypeScript, Vite, tests, a size limit. Deployed to GitHub Pages by the last job of CI (entries 48, 52 and 53 of the log). | Mon morning |
| 6.2 | The first screen first: the evenings and the seat map with its legend, in the real colours and typefaces. The look is decided from pictures before the rest is built (entry 50). | Mon morning |
| 6.3 | Sign up and log in, or go on as a guest (entry 57). | Mon afternoon |
| 6.4 | Hold a seat, the countdown, confirm, the ticket, my bookings (entry 56). The bar on a phone, the keyboard and a screen reader came with it (entry 58). | Mon afternoon |
| 6.5 | The map asks again every few seconds, and only while the page is in front. Built together with 6.2 (entry 51). | Mon afternoon |
| 6.6 | "The rush": one button. The service sends 50 pretend buyers at one seat of a demo show at the same moment, through the same code as a real hold, and the page shows who won, who lost and how long each waited. At the end the winner lets the seat go, so that the rush can start again (entries 61, 62, 65 and 66). | Mon evening |
| 6.7 | Every state in plain words: the service is waking, offline, seat taken, hold ended, no seat free, slow down, no answer, a rush is already running (entry 63). | Mon evening |
| 6.8 | Phone layout, keyboard alone, a walk in a real browser as a job of CI, no request to any other address (entry 64). | Tue morning |

**Done when:** a stranger books a seat on the live page from a phone, the rush shows exactly one winner, and every check is green.

---

### Stage 7. Write-up and v1.0 (Tue 5 Jan, afternoon and evening)

**Goal:** a reader trusts the project in five minutes.

| No. | Task |
|---|---|
| 7.5 | Before 7.1: the price of everything after stage 4, measured once. The final code against `7ac2c8a`, by the method of entry 24 of the log (entries 70 and 71). |
| 7.1 | The README: what it is, the live links, one picture of the parts, how a booking goes, the table of numbers from files, how to run it, the tests, what is not built and where it loses. |
| 7.2 | The documents are complete: decisions, runbook, testing, and the load report with its method, the machine, the scripts and the raw files. |
| 7.3 | Final checks: a fresh copy of the repository, `docker compose up`, all tests. CI green. A walk through the live page. The checking script on the live tables. |
| 7.4 | The tag v1.0. |

**Done when:** v1.0 sits on a green commit, and every number in the README traces to a file through a test.

---

### Version 2.0. Several seats in one order (from Thu 31 Dec)

**Goal:** a buyer holds up to 6 seats of one evening together and pays once. Why this came in is in entry 82 of the log.

| Part | What |
|---|---|
| 1 | The service, on the branch `orders`. First the rules of the race, committed before any code. Then the table step in a commit of its own, the three addresses with their tests, the race, and the documents (entry 83). Nothing goes live. |
| 2 | The page, on the same branch: choose several seats, and pay once. First its rules (entry 85), then the page with its tests, the walk, and the bar measured in every state (entry 86). Nothing goes live. |
| 3 | The README, which says nothing about orders until then, the speed, and going live in three moves of main. Its tasks are below. All of them were done on 1 January 2027, and version 2.0 is live (entry 93). |

**Part 1 is done when** the way of the service is right in 100 of 100 races, the crowd is right in 100 of 100 races, and CI is green on the branch. **Part 2 is done when** the rules a to i of entry 85 are tested, the walk and the bar are green in CI on the branch, and Vaibhav has looked at the page.

| No. | Task of part 3 | |
|---|---|---|
| 3.1 | The measuring of the bar is never red without a reason, also on a busy computer (entry 87). | done |
| 3.2 | The plan for going live and for going back (entry 89, runbook). | done |
| 3.3 | The speed: buying one seat before and with version 2.0, and as an order with one seat. First the rule (entries 88 and 91), then 18 runs, or Vaibhav says "skip". | done |
| 3.4 | The README and the other documents for version 2.0. Somebody else reads the README before anything goes live. | done |
| 3.5 | Main moves to `8dc5f43`, which has only the table step. | live at 21:08 |
| 3.6 | Main moves to `9bd1641`, the service with orders. | live at 21:11 |
| 3.7 | Main moves to the newest commit of the branch, with the new page and a small repair of the service (entry 91). | live at 21:16 |
| 3.8 | The checking script on the live tables, a look at the page on a phone, a new picture for the README, and the tag v2.0 on the last commit. | done |

**Part 3 is done when** `/health` names the last commit, `./check-live.sh` is green with its 15 rules, an order with several seats was booked on the live page, and every number in the README traces to a file through a test. Every step of 3.5 to 3.8 needs a yes of Vaibhav.

---

## 7. What was corrected before the first line of code

The first plan was read once more on 26 December. These places were wrong or missing.

| # | The first plan | What is wrong with it | The plan now |
|---|---|---|---|
| 1 | The page has one hall with 200 seats. | A booked seat never becomes free again. When all are sold, a visitor can only look at a full hall. | The show plays every evening, with 200 fresh seats each time. The seed script makes the evenings in advance, so no worker is needed (1.5). |
| 2 | 200 buyers ask "at the same moment". | By default Postgres takes 100 connections, SQLAlchemy opens at most 15, and FastAPI runs 40 plain handlers at a time. So at most 15 of the 200 would be inside the database at once. | These limits are set on purpose, and the test counts how many buyers were inside together (2.5). |
| 3 | The sale test logs the buyers in while it measures. | Checking a password is slow on purpose. It would hide what an index or a cache does. | The buyers log in before the measuring starts (4.2). |
| 4 | Runs of Thursday are compared with runs of Friday. | A laptop is not equally fast every day, and a hot one is slower. | A change is compared with a run without it from the same day, with pauses between runs (4.3). |
| 5 | There is a limit per internet address. | In the load test all buyers come from one address, so the limit hits all of them. And a visitor can send a false address in a header. | Every buyer of the load test has an address of its own. The service reads only the part that a visitor cannot fake (4.7). |
| 6 | "Each improvement made the service faster." | Nobody knows that before it is measured. | The effect of each change is shown, also when it is small or bad (claim 4). |
| 7 | The deploy waits for green tests from 2 January on. | The service is live from 28 December. Until then a failing test could go live. | Render's setting "After CI Checks Pass" is on from the first deploy (1.2). Stage 5 proves it. |
| 8 | The rush goes for one seat of a demo show. | The winner's hold blocks that seat for 2 minutes. A second rush in that time has no winner. | The winner lets the seat go at the end (6.6). |
| 9 | Python 3.12 is named, but not where the tests run. | The laptop has another Python version than the image. | Lint and tests run inside the image, by the same command everywhere (part 4). |
| 10 | Three sentences promised too much: "no personal data is stored", "nothing keeps state inside the process", "load tests never touch the free Redis". | An internet address is kept for a short time. The counters of `/metrics` live in the process. The small live check (4.10) uses the free Redis. | The sentences say what is true (parts 3, 4, 10 and 12). |

---

## 8. How each day runs

1. **Start:** this plan and the log are read. The day's stage and its first step are named.
2. **Small steps:** one change, the tests, the result shown, then the commit.
3. **Rules before results:** when a test will decide something, its rule is in the log and committed before the test runs.
4. **End:** everything is pushed, CI is green, the live service runs the day's work, and the log holds the day's decisions.

These hold without exception: secrets are never read, printed or committed, nothing costs money, a number comes from a file, nothing is claimed that is not built, and every decision is written down.

---

## 9. If time is short

Cut a feature. Never cut the tests, the checking script, the rules before results, or the honest README.

The order of cutting, first to last:

1. The small load check against the live free service (4.10). It is done, so it cannot be cut any more.
2. "The rush" on the page (6.6). The race test and the k6 run still prove the point.
3. `/metrics` (5.3). The logs stay.
4. The comparison of fix A and fix B (3.1, 3.4). Fix B, the guard in the database and the lock in confirming (3.7) stay. This cut does not wait for its turn: it is made on Wednesday if the comparison is not finished at noon.
5. The polish of the page. A plain page that works stays.
6. Sign up and log in (2.1). Pretend buyers stay.

A cut is written into the log with its reason, and the README says what is missing.

---

## 10. Risks, and what we do about them

| Risk | What we do |
|---|---|
| The accounts at the hosts take longer than planned. | They come first on Monday, and the skeleton goes live before any feature. |
| A free tier behaves differently than expected. | Part 12 holds what was checked. The live service is tried at every stage, not at the end. |
| The service sleeps on the free tier. | The page says "waking" in plain words. Nothing keeps the service awake on purpose, because that would use up the free hours. |
| Load numbers from a laptop vary. | A fixed method, the same start for every run, three runs, the middle one counts, comparisons within one day, and the machine is named next to the numbers. |
| The free Redis has a monthly limit on commands. | The big load tests use the Redis in Docker. Only the small live check (4.10) uses the free one. The page stops asking when it is not in front. |
| The work of a day takes longer than planned. | Part 9 decides what is cut. |
| After v1.0 nobody opens the page for weeks. | The next start of the service adds the missing evenings (1.8). If Upstash has deleted the free Redis by then, the service works without it, but also without its limits. The runbook says how to make a new one (5.8). |

---

## 11. Done means

This is the list of version 1.0. A box is ticked only with its proof. Looked at on 31 December 2026 (entries 74 to 77 of the log).

- [x] All six claims of part 2 are proven, each by a file or a test that a reader can run. *Proof: the table at the top of the README. Claim 6 was shown once, on one day.*
- [x] The live page books a seat from a phone. *Proof: Vaibhav booked a seat on an Android phone and saw the ticket, by hand, once, on 31 December 2026 (entry 76). No file shows it.*
- [x] CI is green, and it is the only way onto the live service. *Proof: Render waits for all checks of a commit, and a commit with a failing test stayed away (`results/deploys.txt`). A change of `render.yaml` did not wait (entry 55), so Auto Sync is off since 31 December 2026 (entry 75). Two clicks that Vaibhav can make by hand do not wait for CI: "Manual Deploy" and "Manual sync".*
- [x] The README's numbers come from result files through a script, and a test holds them. *Proof: `tests/test_readme.py`. `load/table.py` makes the table of the speed. The other numbers are written by hand, and the test compares them with the files.*
- [x] The README says what is not built and where the project loses. *Proof: its part "What does not work, and where it loses".*
- [x] `docs/decisions.md` holds every decision with its date and reason. *Proof: the entries of the log, from 1 on.*
- [x] A fresh copy of the repository runs with `docker compose up` and passes its tests. *Proof: a copy of `58207f9` from GitHub in an empty folder: 433 and 127 tests and the walk were green (entry 74).*
- [x] The tag v1.0 is set. *Proof: it sits on the commit that ticks this box (entry 77).*

---

## 12. The free tiers, as checked on 26 December 2026

| Host | What the free tier gives | What it means for us |
|---|---|---|
| Render (the service) | A free web service sleeps after 15 minutes without a request and needs about a minute to wake. 750 free hours and 5 GB of outgoing traffic a month for the whole account, shared with another live service, the API of Pune-AQI. 512 MB of memory and a tenth of a processor. No free background workers. | No worker in the design. No keep-awake. The big load tests run on the laptop. The password hash must fit into this memory (2.1). No payment card may be linked to the account (checked in 1.1): with one, Render bills for what goes over the 5 GB. Without one it sends no bill, but it stops all free services for the rest of the month, so Pune-AQI's API too. |
| Neon (Postgres) | 100 projects. Each has 100 compute hours a month and 1 GB. The database goes to sleep after 5 idle minutes and closes the open connections. | A project of its own, with Postgres 16 (1.1). `pool_pre_ping` replaces the closed connections (1.4), so the first request after a pause is slower, but does not fail. |
| Upstash (Redis) | One free database, 500,000 commands a month, about 256 MB, no card needed. A database without requests is deleted after about 30 days. Before that, Upstash sends two warnings by e-mail, after 15 and after about 22 days, and it keeps a backup of the data. | The big load tests never touch it. The runbook says how to make a new one (5.8). |
| GitHub | Actions and Pages are free for a public repository. | CI and the page cost nothing. |

Sources: render.com/docs/free, neon.com/docs/introduction/plans, upstash.com/pricing/redis. The deploy setting: render.com/docs/deploys. Render's regions, traffic, memory and rollback: render.com/docs/regions, /outbound-bandwidth, /compute-plans and /rollbacks. Neon's regions, versions and idle connections: neon.com/docs/introduction/regions, neon.com/docs/postgresql/postgres-version-policy and neon.com/guides/building-resilient-applications-with-postgres. The 30 days at Upstash: upstash.com/docs/redis/help/faq, read again on 27 December 2026. Upstash's price pages name no number of days.
These limits can change. They are checked again on the day the accounts are made.

---

## 13. Words used in this plan

| Word | Meaning |
|---|---|
| Race | Two requests that arrive so close together that each acts on what it saw before the other one wrote. |
| Hold | A seat kept for one buyer for a short time, before it is paid. |
| Order | Up to six seats of one evening that are held together and paid once. |
| Transaction | Several changes to the database that happen together or not at all. |
| Row lock | The database lets only one request change a row until that request is finished. |
| Deadlock | Two transactions wait for each other, so neither can go on. Postgres notices it after a second and ends one of them with an error. |
| UNIQUE rule | A rule inside the database: this value may exist only once. |
| Idempotent | Doing it twice has the same result as doing it once. |
| Migration | One numbered step that changes the tables. |
| Cache | A copy kept close by for a short time, so that the same question is not asked again. |
| Rate limit | A cap on how often one buyer may ask in a given time. |
| Hash | A one-way form of a password. The password cannot be read back from it. |
| Token | A signed note that says who is logged in, and until when. |
| Header | Extra lines that travel with a request. One of them can hold the visitor's internet address. |
| p95 | The time under which 95 of 100 requests finished. It shows the slow ones that an average hides. |
| Health and readiness | "The process runs" and "the process can do its work". |
| CI | Tests that run by themselves on every push. |

---

## 14. Decided, and still open

Decided on 26 December:

1. **The name** is `seat-rush`.
2. **Accounts** are a name and a password, without e-mail.
3. **The sizes:** 200 seats for every evening on the page, 5,000 seats for load tests, a hold of 2 minutes.
4. **The show** plays every evening. Confirmed after the review.

Decided on 30 December:

5. **The look of the page:** the bright counter, chosen from three pictures (entry 50 of the log).

Decided on 31 December:

6. **Several seats:** an order has up to 6 seats of one evening, all are held or none, and one payment books them all (entry 82 of the log).
