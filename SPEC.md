# Seat booking under load: the plan

Repository: `seat-rush`.
Agreed on Saturday 26 December 2026, before the first line of code. When the plan changes, the change and its reason go into `docs/decisions.md`, and this file is brought up to date.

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
| 1 | A seat is never sold twice. | A rule inside the database makes a second booking of the same seat impossible. A checking script reads the tables after every test and every load run. |
| 2 | When many buyers want one seat at the same moment, exactly one gets it. | A test sends 200 buyers at one seat at the same moment, many times over. Its result file also says how many of them were inside the database at the same time. |
| 3 | A request that is sent twice books once. | Tests repeat the same "confirm" with the same key. |
| 4 | The effect of each change on the speed is measured and shown, also when it is small or bad. | Load runs before and after, saved as files. The README's table is built from those files by a script. |
| 5 | The service stays correct when Redis is down. | A drill: Redis is stopped in the middle of a load run. |
| 6 | A commit with a failing test never reaches the live service. | Shown once on purpose, and written down. |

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
| F5 | Let a hold go, or let it run out. The seat is free again, by the clock. | 3 |
| F6 | See my bookings. | 3 |
| F7 | Get a clear answer when something does not work: seat taken, hold ended, evening sold out, slow down. | 3, 4, 6 |
| F8 | On the page: watch "the rush". 50 pretend buyers go for one seat at the same moment, and one wins. | 6 |

### What works behind the scenes

| # | Part | Stage |
|---|---|---|
| B1 | The guard in the database (claim 1). | 3 |
| B2 | The fix for the race between two buyers (claim 2). | 3 |
| B3 | Keys that make a repeated request harmless (claim 3). | 3 |
| B4 | The seat map kept in Redis for a short time, so that reading it is cheap. | 4 |
| B5 | Limits in Redis on how often one buyer, or one internet address, may ask. | 4 |
| B6 | Health, readiness, metrics and logs. | 5 |
| B7 | Load tests with k6, with their result files. | 4 |
| B8 | Docker Compose, CI, and a deploy that waits for green tests. | 0, 1, 5 |

### What is stored about a buyer

The name they choose, a hash of the password, their holds and their bookings. For the limits, their internet address is kept in Redis for a short time and then forgotten. Nothing else. The README says this too.

### What is out

The README will say each of these plainly.

- Real payments, card numbers, refunds. The page never asks for card details.
- Giving a booked seat back. A booking is final.
- A cap on how many seats one buyer may book.
- E-mail, password reset.
- A screen to create shows. Shows come from a seed script.
- Holding several seats in one go. One hold is one seat.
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
| Fast memory | Redis | The seat map for a short time, and the counters for the limits. |
| Tests | pytest, against a real Postgres and a real Redis | A race cannot be tested against a fake database. |
| Load tests | k6 | Free, runs on the Mac, scripts are short. |
| The page | React, TypeScript, Vite | Typed, and quick to build and to test. |
| One environment | Docker, Docker Compose | Lint and tests run inside the image, by the same command on the Mac and in CI. Which Python the Mac has does not matter. |
| CI and deploy | GitHub Actions | Tests on every push. Nothing goes live with a failing test. |
| Hosting | Render (service), Neon (Postgres), Upstash (Redis), GitHub Pages (page) | All free. Their limits are in part 12. |

### How one booking goes

1. The page asks for the seat map of one evening. The service reads it from Redis, or from Postgres when Redis has no fresh copy.
2. The buyer clicks a free seat. The service tries to hold it in Postgres. Of all buyers who try at that moment, one gets "held" and the others get "taken".
3. The page shows a countdown of 2 minutes.
4. The buyer confirms. The service checks that the hold is still alive, takes the pretend payment and writes the booking, all in one transaction.
5. If the buyer does nothing, the hold runs out by the clock and the seat counts as free again.

### Five choices that are fixed from the start

1. **Postgres decides who gets a seat. Redis never does.** The seat map from Redis may be a second old. The hold itself is always decided in Postgres.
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
| 1 | Mon 28 Dec | Accounts at the hosts. Tables, seed, reading. | The live service returns the seat map of the next evening: 200 free seats. |
| 2 | Tue 29 Dec | Accounts for buyers. The simple hold, and the bug it has. | A result file shows two winners for one seat. |
| 3 | Wed 30 Dec | One seat, one winner. Confirm, expiry, the checking script. | Every check holds over repeated runs, and it is live. |
| 4 | Thu 31 Dec, Fri 1 Jan | Load: measure, then indexes, cache, limits. | Four measured rows from files, zero double bookings. |
| 5 | Sat 2 Jan | Running it: logs, health, metrics, deploy gate, runbook. | A failing test on main does not deploy. |
| 6 | Mon 4 Jan, Tue 5 Jan until noon | The page. | A stranger books a seat from a phone. |
| 7 | Tue 5 Jan, afternoon | Write-up and the tag v1.0. | Every number in the README traces to a file. |

There is no spare day. Part 9 says what is cut first when a stage runs over.

---

## 6. The stages in full

### Stage 0. Agree and set up (Sat 26 Dec, evening)

**Goal:** an empty project that already tests itself.

| No. | Task |
|---|---|
| 0.1 | The plan is read and agreed. |
| 0.2 | The plan is checked for what is unclear, missing or not realistic, and corrected (part 7). |
| 0.3 | The git repository, with `SPEC.md` (this plan), `CLAUDE.md` (the rules for this project), `docs/decisions.md` with its first entries (why this project, the stack, what is out, what was corrected), and a README that claims nothing yet. |
| 0.4 | The skeleton: one package with a FastAPI service and `GET /health`, the first tests, pinned dependencies, lint. |
| 0.5 | `Dockerfile` and `docker-compose.yml` with three parts: the service, Postgres, Redis. |
| 0.6 | CI: lint, tests with Postgres and Redis beside them, the image build. A run with a skipped test fails. |
| 0.7 | The public repository on GitHub. First push. |

**Done when:** CI is green on the first push, and `docker compose up` answers `/health` on the Mac.

---

### Stage 1. Tables and reading (Mon 28 Dec)

**Goal:** the seat map of a real show, read from a real database, live.

| No. | Task | When |
|---|---|---|
| 1.1 | Accounts and wiring: a Neon project, an Upstash database, a Render web service. Secrets go into `.env` and into Render's settings, nowhere else. | morning |
| 1.2 | The skeleton is live: `/health` answers at Render's address. Render's setting "After CI Checks Pass" is on from this first deploy. | morning |
| 1.3 | The table design, written in the log first: which tables, which rules inside the database, where the state of a seat lives, and why. | morning |
| 1.4 | The tables as code, and the first Alembic step: buyers, shows (one row for each evening), seats, bookings, keys. | afternoon |
| 1.5 | A seed script. For the page: a small hall of 200 seats, for every evening of the next six months. For load tests: a big hall of 5,000 seats. Started again, the script adds only what is missing. | afternoon |
| 1.6 | Reading: `GET /shows` (the coming evenings, with the number of free seats), `GET /shows/{id}`, `GET /shows/{id}/seats`. | afternoon |
| 1.7 | Tests against a real Postgres. Each test starts from clean tables. | afternoon |
| 1.8 | The Alembic steps run when the service starts. Deploy. | evening |

**Done when:** the live address returns 200 seats for the next evening, all free, and CI is green.

---

### Stage 2. Buyers, the first hold, and the bug (Tue 29 Dec)

**Goal:** see the mistake with our own eyes before fixing it.

| No. | Task | When |
|---|---|---|
| 2.1 | Sign up and log in: `POST /auth/signup`, `POST /auth/login`, `GET /me`. The password is stored only as a hash. Logging in gives a signed token that ends after an hour. | morning |
| 2.2 | Tests for accounts: a wrong password, a taken name, an ended token. | morning |
| 2.3 | The rule, in the log, before any run: "correct" means that of the buyers who ask for one seat at the same moment, exactly one gets it, and the tables show one hold. | noon |
| 2.4 | The simple hold: read the seat, then write it. This is the textbook mistake, built on purpose. It can only be chosen in tests. It never runs on the live service. | afternoon |
| 2.5 | The race test: 200 buyers, one seat, the same moment, a real Postgres, repeated many times. The number of threads and of database connections is set on purpose, and the test counts how many buyers were inside the database at the same time. | afternoon |
| 2.6 | The result goes into `results/race_simple.txt`: in how many runs more than one buyer won, and how many buyers were inside the database together. | evening |
| 2.7 | Deploy the accounts. | evening |

**Done when:** the result file shows that the simple way gives one seat to more than one buyer, logging in works live, and CI is green.

---

### Stage 3. One seat, one winner (Wed 30 Dec)

**Goal:** the heart of the project. After this day the service is correct.

| No. | Task | When |
|---|---|---|
| 3.1 | Fix A: lock the seat's row while one buyer decides (`SELECT ... FOR UPDATE`). | morning |
| 3.2 | Fix B: one statement that changes the seat only while it is still free, and says whether it did. | morning |
| 3.3 | The last guard, always on: a UNIQUE rule, so that a second booking of a seat cannot be stored, whatever the code does. | morning |
| 3.4 | The rule first, then the comparison of A and B: both must be correct, and their speed is measured. Result in `results/race_fixes.txt`. One is chosen, with the reason in the log. | noon |
| 3.5 | A hold ends by the clock. An ended hold counts as free in the same statement. `DELETE /holds/{id}` lets a hold go. | afternoon |
| 3.6 | `POST /seats/{id}/hold` with clear answers: 201 held, 409 taken. | afternoon |
| 3.7 | `POST /holds/{id}/confirm` with an `Idempotency-Key`. One transaction writes the booking. The same key again returns the same booking. An ended hold answers 410. The pretend payment can be made to fail in tests. | afternoon |
| 3.8 | `GET /me/bookings`. | afternoon |
| 3.9 | The checking script: it reads the tables and reports any seat sold twice, any booking without a hold, more seats sold than exist. | evening |
| 3.10 | Tests: 200 buyers and 1 seat, repeated. 1,000 buyers and 200 seats: 200 bookings, none double. The same key twice. Confirm after the end. Two confirms at the same moment. | evening |
| 3.11 | Deploy. The checking script runs once against the live tables. | evening |

**Done when:** every check holds over repeated runs, the result files are written, the choice is in the log, and holding and confirming work live.

---

### Stage 4. Load: measure, then improve (Thu 31 Dec and Fri 1 Jan)

**Goal:** honest numbers, before and after each change.

| No. | Task | When |
|---|---|---|
| 4.1 | k6 on the Mac. | Thu morning |
| 4.2 | Three scripts in `load/`: the rush (many buyers, one seat), the sale (buyers across the big hall: seat map, hold, confirm), browsing (seat map only). The buyers log in before the measuring starts. Logging in is measured on its own. | Thu morning |
| 4.3 | The method, in the log, before any run: the machine, the settings, three runs each and the middle one counts, the charger in, nothing else running, and a pause between runs, because a hot laptop is slower. A run with a change is compared with a run without it from the same day. What is measured: requests per second, the time of the middle request and of the slowest 5% and 1%, errors, double bookings. | Thu noon |
| 4.4 | Run 1, as built. The result file and the checking script's output are saved. | Thu afternoon |
| 4.5 | Find the slow statements with `EXPLAIN ANALYZE`. Add the indexes they need. Set the number of database connections on purpose. Run 2. | Thu evening |
| 4.6 | Friday starts with run 2 once more, for the comparison within one day. Then the seat map in Redis: kept for a short time and thrown away when a seat changes. Run 3, with the share of reads that Redis answered. | Fri morning |
| 4.7 | Limits in Redis: per buyer and per internet address, on logging in, holding and confirming. Too many requests get 429 and the time to wait. The service reads a visitor's address from a header only when a setting says so, and only the part that a visitor cannot fake. In the load test every buyer has an address of its own. Run 4: a greedy client is slowed, the others are not. | Fri afternoon |
| 4.8 | Redis down: decide what happens (the map comes from Postgres, the limits are open, a line in the log), then test it. The drill: stop Redis during a run. Bookings stay correct. | Fri afternoon |
| 4.9 | A script builds the README's table from the result files. A test holds the README to those files. | Fri evening |
| 4.10 | A small check against the live free service, on a demo show: about 10 buyers for a minute, labelled as such. First to be cut. | Fri evening |

**Done when:** the table has four measured rows from files, every run ended with zero double bookings, and the Redis drill is written down with what was seen.

---

### Stage 5. Running it (Sat 2 Jan)

**Goal:** what a service needs besides its features.

| No. | Task | When |
|---|---|---|
| 5.1 | Logs as one JSON line per request, with a request number and the time it took. No password, no token and no full address of a visitor in any log. | morning |
| 5.2 | `/health` says the process is up. `/ready` says the database and Redis answer. | morning |
| 5.3 | `/metrics`: counts and times by route, holds won and lost, bookings, refusals by the limits. Plain text. No dashboard. | morning |
| 5.4 | One shape for every error. A time limit on database statements. All settings from the environment. `.env.example` with names only. | afternoon |
| 5.5 | The deploy gate, on since the first deploy (1.2), is checked and written down. The Alembic steps run at the start. The way back is written and tried once. | afternoon |
| 5.6 | Proof of claim 6: a commit with a failing test is pushed on purpose and does not go live. Then it is taken back. | afternoon |
| 5.7 | Safety basics, checked and written down: hashing, the token's end, which page may call the service, checked inputs, the limit on logging in. | evening |
| 5.8 | `docs/runbook.md`: what to do when the service sleeps, the database cannot be reached, Redis is down, a deploy is bad, a free limit is hit. | evening |

**Done when:** `/ready` and `/metrics` answer live, the failing commit did not deploy, and the runbook holds each drill with what was seen.

---

### Stage 6. The page (Mon 4 Jan, and Tue 5 Jan until noon)

**Goal:** a stranger understands the project in a minute and can book a seat.

| No. | Task | When |
|---|---|---|
| 6.1 | `web/`: React, TypeScript, Vite, tests, a size limit. Deployed to GitHub Pages by the last job of CI. | Mon morning |
| 6.2 | The first screen first: the evenings and the seat map with its legend, in the real colours and typefaces. The look is decided from pictures before the rest is built. | Mon morning |
| 6.3 | Sign up and log in. | Mon afternoon |
| 6.4 | Hold a seat, the countdown, confirm, the ticket, my bookings. | Mon afternoon |
| 6.5 | The map asks again every few seconds, and only while the page is in front. | Mon afternoon |
| 6.6 | "The rush": one button. The service sends 50 pretend buyers at one seat of a demo show at the same moment, through the same code as a real hold, and the page shows who won, who lost and how long each waited. At the end the winner lets the seat go, so that the rush can start again. | Mon evening |
| 6.7 | Every state in plain words: the service is waking, seat taken, hold ended, evening sold out, slow down, no answer. | Mon evening |
| 6.8 | Phone layout, keyboard alone, a walk in a real browser, no request to any other address. | Tue morning |

**Done when:** a stranger books a seat on the live page from a phone, the rush shows exactly one winner, and every check is green.

---

### Stage 7. Write-up and v1.0 (Tue 5 Jan, afternoon and evening)

**Goal:** a reader trusts the project in five minutes.

| No. | Task |
|---|---|
| 7.1 | The README: what it is, the live links, one picture of the parts, how a booking goes, the table of numbers from files, how to run it, the tests, what is not built and where it loses. |
| 7.2 | The documents are complete: decisions, runbook, testing, and the load report with its method, the machine, the scripts and the raw files. |
| 7.3 | Final checks: a fresh copy of the repository, `docker compose up`, all tests. CI green. A walk through the live page. The checking script on the live tables. |
| 7.4 | The tag v1.0. |

**Done when:** v1.0 sits on a green commit, and every number in the README traces to a file through a test.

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

1. The small load check against the live free service (4.10).
2. "The rush" on the page (6.6). The race test and the k6 run still prove the point.
3. `/metrics` (5.3). The logs stay.
4. The comparison of fix A and fix B (3.1, 3.4). Fix B and the guard in the database stay.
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
| Load numbers from a laptop vary. | A fixed method, three runs, the middle one counts, comparisons within one day, and the machine is named next to the numbers. |
| The free Redis has a monthly limit on commands. | The big load tests use the Redis in Docker. Only the small live check (4.10) uses the free one. The page stops asking when it is not in front. |
| The work of a day takes longer than planned. | Part 9 decides what is cut. |

---

## 11. Done means

- [ ] All six claims of part 2 are proven, each by a file or a test that a reader can run.
- [ ] The live page books a seat from a phone.
- [ ] CI is green, and it is the only way onto the live service.
- [ ] The README's numbers come from result files through a script, and a test holds them.
- [ ] The README says what is not built and where the project loses.
- [ ] `docs/decisions.md` holds every decision with its date and reason.
- [ ] A fresh copy of the repository runs with `docker compose up` and passes its tests.
- [ ] The tag v1.0 is set.

---

## 12. The free tiers, as checked on 26 December 2026

| Host | What the free tier gives | What it means for us |
|---|---|---|
| Render (the service) | A free web service sleeps after 15 minutes without a request and needs about a minute to wake. 750 free hours a month for the whole account, shared with another live service. No free background workers. | No worker in the design. No keep-awake. The big load tests run on the laptop. |
| Neon (Postgres) | 100 projects. Each has 100 compute hours a month and 1 GB. The database goes to sleep after 5 idle minutes. | A project of its own. The first request after a pause is slower. |
| Upstash (Redis) | One free database, 500,000 commands a month, about 256 MB, no card needed. | The big load tests never touch it. |
| GitHub | Actions and Pages are free for a public repository. | CI and the page cost nothing. |

Sources: render.com/docs/free, neon.com/docs/introduction/plans, upstash.com/pricing/redis. The deploy setting: render.com/docs/deploys.
These limits can change. They are checked again on the day the accounts are made.

---

## 13. Words used in this plan

| Word | Meaning |
|---|---|
| Race | Two requests that arrive so close together that each acts on what it saw before the other one wrote. |
| Hold | A seat kept for one buyer for a short time, before it is paid. |
| Transaction | Several changes to the database that happen together or not at all. |
| Row lock | The database lets only one request change a row until that request is finished. |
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

Still open:

4. **The look of the page.** It is decided on 4 January, from pictures.
