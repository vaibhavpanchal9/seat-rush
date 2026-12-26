# seat-rush

A small ticket service for one show. Many buyers want the same seat at the same moment, and exactly
one of them may get it. The plan is `SPEC.md`: what is in, what is out, the stages with their dates,
and the order of cutting (part 9). Every decision is in `docs/decisions.md`.

## Where the work stands

Stage 0 is done: CI was green on the first push, on 26 December 2026. Stage 1 of 7 has begun, the
tables and reading.

Built so far, on the branch `stage-1`: the six tables with their Alembic step, the seeds for both
halls, reading (`/shows`, one show, its seats), and the start as one process. `render.yaml`
describes the live service. Still missing in stage 1: the accounts at the hosts and the first deploy
(1.1, 1.2). Main moves to the tables only after Render is connected.

CI runs lint and all tests on every push of every branch. Then it starts the live image and asks
`/health` and `/shows`.

## Where things are

| What | File |
|---|---|
| The start: Alembic steps, evenings, service | `app/start.py` |
| The connection to Postgres | `app/db.py` |
| The tables for the queries, and the steps that make them | `app/tables.py`, `app/migrations/versions/` |
| The seeds for the small and the big hall | `app/seed.py` |
| Reading | `app/shows.py` |
| Emptying the test database and filling it with a few rows | `tests/database.py` |

## Commands

Everything runs in Docker. Nothing uses the Python of the computer.

| What for | Command |
|---|---|
| Lint and all tests, inside the image | `docker compose run --rm test` |
| Only some tests | `docker compose run --rm test pytest -k health` |
| Start the service, Postgres and Redis | `docker compose up`, then open http://127.0.0.1:8010/shows |
| Add the big hall for load tests, only in Docker, after a first start | `docker compose run --rm app python -m app.seed` |
| Stop everything | `docker compose down` |
| Stop everything and empty the databases | `docker compose down --volumes` |
| Compare the clocks of the Mac and the database | `date -u; docker compose exec postgres date -u` |

Ports on this Mac: the service has 8010, Postgres 5434, Redis 6380. Other programs use 5432, 5433,
8000 and 8001.

Compose names the database volume after the folder. So a fresh copy for a check gets a folder with
another name, and ends with `docker compose down --volumes`.

## Habits

- One small step, then lint and tests, then show the result, then ask before the commit.
- A commit message has a first line of at most 72 characters, an empty line, then the reason.
- After the first push, work on a branch. Main moves only when CI is green on that branch, and only
  fast-forward.
- Before a push, check exactly the committed files in a fresh copy. Say which paths changed and
  whether they start a deploy.
- When a test decides something, its rule is committed before the test runs.
- No test may be skipped. Break a copy on purpose to see that a new test or guard can fail.
- A step in `app/migrations/versions/` that has been pushed is never changed. A change is a new
  step.
- Tests and the big load tests never touch a cloud service.
- If the Mac slept, compare its clock with the clock of the database container before a test run.
- Every report says what it does not show.
- A wrong statement is corrected openly in a new log entry. Old entries are not rewritten.
