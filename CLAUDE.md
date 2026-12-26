# seat-rush

A small ticket service for one show. Many buyers want the same seat at the same moment, and exactly
one of them may get it. The plan is `SPEC.md`: what is in, what is out, the stages with their dates,
and the order of cutting (part 9). Every decision is in `docs/decisions.md`.

## Where the work stands

Stage 0 of 7, 26 December 2026. The plan and the rules are in. The skeleton in Docker and the CI come
next. Nothing runs yet, and nothing has been pushed.

## Commands

They work from the next commit on, the skeleton. Everything runs in Docker. Nothing uses the Python of
the computer.

| What for | Command |
|---|---|
| Lint and all tests, inside the image | `docker compose run --rm test` |
| Only some tests | `docker compose run --rm test pytest -k health` |
| Start the service, Postgres and Redis | `docker compose up`, then open http://127.0.0.1:8010/health |
| Stop everything | `docker compose down` |
| Stop everything and empty the databases | `docker compose down --volumes` |
| Compare the clocks of the Mac and the database | `date -u; docker compose exec postgres date -u` |

Ports on this Mac: the service has 8010, Postgres 5434, Redis 6380. Other programs use 5432, 5433,
8000 and 8001.

## Habits

- One small step, then lint and tests, then show the result, then ask before the commit.
- A commit message has a first line of at most 72 characters, an empty line, then the reason.
- After the first push, work on a branch. Main moves only when CI is green on that branch, and only
  fast-forward.
- Before a push, check exactly the committed files in a fresh copy. Say which paths changed and
  whether they start a deploy.
- When a test decides something, its rule is committed before the test runs.
- No test may be skipped. Break a copy on purpose to see that a new test or guard can fail.
- Tests and the big load tests never touch a cloud service.
- If the Mac slept, compare its clock with the clock of the database container before a test run.
- Every report says what it does not show.
- A wrong statement is corrected openly in a new log entry. Old entries are not rewritten.
