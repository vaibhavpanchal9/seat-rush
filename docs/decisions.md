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
