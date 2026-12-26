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
