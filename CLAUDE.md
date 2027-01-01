# seat-rush

A small ticket service for one show. Many buyers want the same seat at the same moment, and exactly
one of them may get it. Version 2.0 is being built: a buyer can hold up to 6 seats of one evening
together and pays once. The plan is `SPEC.md`: what is in, what is out, the stages with their dates,
and the order of cutting (part 9). Every decision is in `docs/decisions.md`.

## Where the work stands

**Version 2.0, several seats in one order, has three parts** (end of part 6 of the plan). Part 1,
the service, is done on the branch `orders`, with its tests, its race and its documents (entries 82
to 84). Part 2, the page, is done there too (entries 85 and 86). Part 3 has two halves (SPEC.md, 3.1
to 3.8). The first one is the last work on the branch: the bar script on a busy computer (entry 87),
a rare error and the speed (entries 88 and 91), the plan for going live (entry 89), the README and
the documents (entry 90). The second one is going live. Nothing of version 2.0 is live. Main and the
live service are still version 1.1. Until then:

- `./check-live.sh` runs only from main. The checking script of `orders` needs the new tables, and
  the live database does not have them yet.
- Going live takes three moves of main: `8dc5f43`, then `9bd1641`, then the newest commit of
  `orders`. Each one only when `/health` names the one before. Going back: first the page of version
  1.1, and only then the service. All steps are in the runbook.
- Whoever goes back from `orders` to main in this folder needs `docker compose down --volumes`
  first. The old code does not start with the newer tables.
- `app/` is frozen: version 2.0 gets exactly the one of `42dc292` (entry 91). Its speed is measured,
  for one seat (entry 92): no clear difference by the older address. As an order faster in the rush
  and slower in the sale. The older rows in the README belong to version 1.0.

**Version 1.0 and 1.1.** All stages, 0 to 7, are done and live. Version 1.0 has the tag v1.0 (entry
77). Since 27 December 2026 the service is live at https://seat-rush.onrender.com. Buyers can make
an account there, hold a seat and confirm the hold. The checking script was green on the live tables
on 27, 30 and 31 December. Stage 4 measured the load on the laptop: 15 kept database connections
(entry 26), a copy of the seat map for one second (entry 29), and limits that go on counting without
Redis (entries 30 to 33). The limit for an address was tested live (entry 34), and ten buyers used
the live service for a minute (entry 35). Stage 5 brought letting a hold go, my bookings, one shape
for errors, time limits for Postgres, the JSON log and `/metrics` (entries 37 to 45). A commit with
a failing test did not go live, and one rollback was tried (entry 46). Stage 6 is the page. The page
is at https://vaibhavpanchal9.github.io/seat-rush/. Its first screen shows the evenings and the
seats (entries 48 to 54). One can book a seat there, as a guest or with an account (entries 56 to
59). The rush with 50 pretend buyers stands at the top of the page, every state has a plain
sentence, and CI walks through the page in a real Chrome (entries 60 to 67). In stage 7 the price of
what came after stage 4 was measured (entries 70 and 71), the page got its last changes (entry 72),
and the README and the documents became new (entries 73 and 75). Vaibhav booked a seat from a phone
(entry 76). `app/` in version 1.0 is exactly the one of `c72efca`, which was measured. After a
change of `app/` the speed in the README belongs to version 1.0 only. What stays open is in entry
77. Version 1.1 changes only the page: the clicked seat is marked on the map, and the margins, the
bar and the rush box are repaired (entries 78 to 80). It is live since 31 December 2026, Vaibhav
looked at it on a phone, and it has the tag v1.1 (entry 81).

Built so far: the seven tables with their two Alembic steps, the seeds for both halls, reading
(`/shows`, one show, its seats), compressed answers, the start as one process, accounts, the
checking script, the races with the simple hold and with two fixes, holding, confirming, the big
runs over HTTP, the load runs, the limits, letting go, my bookings, what stage 5 brought, and the
three addresses for an order with their race. `render.yaml` describes the live service. Render
deploys every push to main after its CI run is green, also if only documents changed.

CI runs lint and all tests on every push of every branch. Then it starts the live image and asks
`/health` and `/shows`. A second job checks and builds the page. A third one walks
through the page in a real Chrome. A fourth one brings it to GitHub Pages, only from main. Render
waits for all four.

## Where things are

| What | File |
|---|---|
| The start: Alembic steps, evenings, service | `app/start.py` |
| The connection to Postgres, and its time limits. A request uses `for_request(engine)` | `app/db.py` |
| The tables for the queries, and the steps that make them | `app/tables.py`, `app/migrations/versions/` |
| The seeds for the small and the big hall | `app/seed.py` |
| Reading | `app/shows.py` |
| The copy of the seat map, for one second | `app/copies.py` |
| The limits: the address of a visitor, counting, refusing | `app/limits.py` |
| `/ready`: do Postgres and Redis answer | `app/ready.py` |
| Asking Redis without waiting long | `app/redis_client.py` |
| Accounts: password, token, the three addresses | `app/accounts.py` |
| Holding, confirming and letting go: here it is decided who gets a seat | `app/booking.py` |
| Several seats in one order: holding, confirming and letting go, all or none | `app/orders.py` |
| My bookings | `app/bookings.py` |
| The rush: pretend buyers, one seat, one winner | `app/rush.py` |
| All errors with their code words | `app/errors.py` |
| The line in the log for each request, and its number | `app/log.py` |
| `/metrics` | `app/metrics.py` |
| The names of all settings. A test compares them with `app/` | `.env.example` |
| The pretend payment | `app/payment.py` |
| The checking script, with 15 rules | `app/check.py` |
| The simple hold with its mistake, fix A, the races and the big runs. Not in the live image | `race/` |
| Two ways to hold several seats that go wrong, and their race against the service | `race/order_ways.py`, `race/orders.py` |
| What they wrote. Tests hold the README and `docs/` to these files | `results/` |
| The load runs: k6 scripts, their fixed work, the reset, the report. Not in the live image | `load/` |
| Which pages may read the answers | `app/pages.py` |
| The page: when it asks the service, and what it says | `web/src/board.ts` |
| The page: the chosen seats, who is buying, the order and its number, the countdown, the bookings | `web/src/buyer.ts` |
| The page: the rush, its sentence and its picture | `web/src/rush.ts`, `Crowd.tsx` |
| The rules for the look of the page, measured at every size (entry 78). The walk runs it | `walk/look.mjs` |
| The bar of a small screen in every state, with a made-up service (entry 85, rule h). The walk runs it | `walk/bar.mjs` |
| The walk through the page in a real Chrome, and three rushes on the live service | `walk/walk.mjs`, `walk/live.mjs` |
| The recorded rush for a sleeping service. `load/recorded.py` makes it from a trial | `web/src/recorded.json` |
| The page: what stands there if drawing fails | `web/src/Safe.tsx` |
| The page: the screen, and the colours | `web/src/App.tsx`, `Evenings.tsx`, `Hall.tsx`, `Column.tsx`, `style.css` |
| The page: a pretended service and clock for its tests | `web/src/pretend.tsx` |
| The page: its size limit | `web/size.js` |
| What to do when something is wrong, and what is protected by which test | `docs/runbook.md`, `docs/safety.md` |
| All addresses, errors and limits. The method and all load runs. What is tested how | `docs/api.md`, `docs/load.md`, `docs/testing.md` |
| The picture of the README. `walk/picture.mjs` takes it on the live page | `docs/rush.png` |
| The addresses that the page links to. One is a heading of the README | `web/src/links.ts` |
| Emptying the test database and filling it with a few rows | `tests/database.py` |

## Commands

Everything runs in Docker. Nothing uses the Python of the computer.

| What for | Command |
|---|---|
| Make the load table of the README again, after `docker compose build race` | `docker compose run --rm --no-deps -v ./README.md:/srv/README.md race python -m load.table` |
| Lint and all tests, inside the image | `docker compose run --rm test` |
| The same for the page, with its build and size | `docker compose run --rm web-test` |
| The walk through the page in a real Chrome, while `docker compose up` runs | `./walk/run.sh` |
| Only the measured rules for the look, with every number | `./walk/run.sh look` |
| Only the bar in every state, with every number. About a minute. `PORT=9336` in front for a second one at the same time | `./walk/run.sh bar` |
| The trial of the rush with a tenth of a processor. Commit first | `./load/rush_trial.sh` |
| Only some tests | `docker compose run --rm test pytest -k health` |
| The races and the big runs. Each writes one file into `results/`. Commit first | `./race/run.sh simple`, `fixes`, `orders` or `big` |
| One load run that does not count. It writes no file. `order` instead of `H`: orders with one seat | `./load/run.sh try rush H` |
| How Postgres runs the statements that matter | `COMMIT=$(git rev-parse --short HEAD) docker compose run --rm race python -m load.explain > results/explain.txt` |
| All measured load runs. Only when Vaibhav says so, with the charger in. Commit first | `./load/run.sh all` |
| Check the tables of the service in Docker | `docker compose run --rm app python -m app.check` |
| The same for the live tables. Only Vaibhav runs it, and it asks for the address | `./check-live.sh` |
| See which commit is live, every 30 seconds. It keeps the free server awake, so only for a test. Then write `results/deploys.txt` | `./watch-deploys.sh`, then `./watch-deploys.sh report` |
| Start the page, the service, Postgres and Redis | `docker compose up`, then open http://127.0.0.1:8020 or http://127.0.0.1:8010/shows |
| Add the big hall for load tests, only in Docker, after a first start | `docker compose run --rm app python -m app.seed` |
| Stop everything | `docker compose down` |
| Stop everything and empty the databases | `docker compose down --volumes` |
| Compare the clocks of the Mac and the database | `date -u; docker compose exec postgres date -u` |

Ports on this Mac: the page has 8020, the service 8010, Postgres 5434, Redis 6380. Other programs
use 5432, 5433, 8000 and 8001.

Compose names the database volume after the folder. So a fresh copy for a check gets a folder with
another name, and ends with `docker compose down --volumes`.

## Habits

- One small step, then lint and tests, then show the result, then ask before the commit.
- A commit message has a first line of at most 72 characters, an empty line, then the reason.
- After the first push, work on a branch. Main moves only when CI is green on that branch, and only
  fast-forward.
- Before a push, check exactly the committed files in a fresh copy. Say which paths changed. Every
  push to main starts a deploy.
- When a test decides something, its rule is committed before the test runs.
- npm runs only in Docker. A new package only when Vaibhav says so.
- Auto Sync is off in Render since 31 December 2026 (entry 75). A change of `render.yaml` needs
  green CI and then a click of Vaibhav on "Manual sync". Main only gets commits that were green on a
  branch.
- No test may be skipped. Break a copy on purpose to see that a new test or guard can fail.
- An error is a new `Problem("code_word")` each time, never one object for all.
- Code that locks the rows of several seats begins with the smallest number (entry 82).
- A step in `app/migrations/versions/` that has been pushed is never changed. A change is a new
  step.
- A link check compares addresses as text and asks nobody (entry 80).
- Tests and the big load tests never touch a cloud service. The only exceptions were one small check
  with ten buyers, `load/live_check.py`, three rushes, `walk/live.mjs`, and one for a picture,
  `walk/picture.mjs`. They run again only when Vaibhav says so.
- If the Mac slept, compare its clock with the clock of the database container before a test run.
- The README has at most 1,600 words without its tables, and 211 lines. What is longer goes into
  `docs/`.
- Every report says what it does not show.
- A wrong statement is corrected openly in a new log entry. Old entries are not rewritten.
