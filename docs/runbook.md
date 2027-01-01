# Runbook: what to do when something is wrong

Nobody gets a message when something breaks. You notice it only when you look. "Entry" means an
entry in the [log](decisions.md).

**Look here first**

| Address | What it says |
|---|---|
| [/health](https://seat-rush.onrender.com/health) | The process runs, and which commit. It asks neither Postgres nor Redis. |
| [/ready](https://seat-rush.onrender.com/ready) | If Postgres and Redis answer. It can be 10 seconds old. |
| [/metrics](https://seat-rush.onrender.com/metrics) | How many requests got which answer since the last start. |

## Find a request in the log

Every answer has a number in the header `X-Request-ID`, and every error also has it as `request`.

1. Render, service `seat-rush`, Logs. Paste the number into the search.
2. There is one line with the pattern of the address, the status and the milliseconds. If something
   broke, `error` says what kind, and `at` says where in our code.

In Docker: `docker compose logs app | grep NUMBER`. A good answer of `/health` writes no line.

**A drill showed:** in Docker the number from an error 404 found exactly its one line. Not tried in
Render.

## The service sleeps

- **You notice:** the first answer after a quiet time is slow. The free server sleeps after 15
  minutes without a request.
- **A buyer sees:** about a minute of waiting, or the error 502.
- **Do:** ask `/health` again after a minute. If it still does not answer, look at the last deploy
  and at the log in Render. Do not keep the service awake: that uses up the free hours.
- **A drill showed:** on 27 December the first request after a pause got 502 twice, and the next
  ones worked (entry 22).

## Postgres does not answer

- **You notice:** `/ready` says `"postgres": false`. The log has lines with status 503 and
  `OperationalError` or `TimeoutError`.
- **A buyer sees:** 503 with `database_down`, at once or after 5 to 15 seconds. A few may wait until
  Postgres is back. After a 503 at "confirm" they send the same request with the same key again.
- **Do:**
  1. Look at the status page of Neon, and in its console if the project is suspended because a limit
     is used up.
  2. If Neon works, look if somebody changed the password or `DATABASE_URL`.
  3. When Postgres is back, do nothing. The service connects again by itself.
  4. Run `./check-live.sh`.
- **A drill showed:** in Docker, with Postgres stopped, paused and cut off, `/health` went on
  answering. When Postgres was back, the first request worked at once (entry 42).
- **Watch out:** the service cannot start without Postgres. A deploy or a wake-up in this time
  fails.

## Redis is down, or Upstash has deleted it

- **You notice:** `/ready` says `"redis": false`. The log says `Redis failed`. Upstash deletes a
  free database after about 30 days without a request, and sends two e-mails before.
- **A buyer sees:** nothing. Holding and booking go on, and the limits count in the memory of the
  service.
- **Do:** if it is only down, wait. If it is deleted:
  1. Make a new free database in Upstash, in Singapore. Nothing has to be restored, because it only
     holds counters.
  2. Put its address into `REDIS_URL` in Render, under Environment, and choose "Save and deploy".
  3. `/ready` must say `true` twice.
- **A drill showed:** in Docker, with Redis stopped and paused in the middle of a sale, all 2,500
  seats were booked without an error ([results/limits.txt](../results/limits.txt)). A new database
  at Upstash: not tried.

## The rush does not start

- **You notice:** the page says why, in one sentence. `code` in the answer is the fixed word.
- **A visitor sees:** everything else works. Holding and booking do not depend on the rush.
- **Do:**
  - `rush_is_running`, `rush_needs_a_pause`: nothing. It takes at most half a minute.
  - `rush_seat_is_held`: nothing. The service stopped in the middle of a rush, and the hold ends
    within two minutes.
  - `no_rush`: look into the log. The seat or the pretend buyers are missing, or the server gave no
    more threads. A new start of the service makes what is missing.
- **A drill showed:** tests make each of these answers once (`tests/test_rush.py`). On the live
  service: not tried.

## A deploy is bad

A commit with red CI does not go live. This is for a commit that is green and still wrong.

- **You notice:** `/health` names the new commit, and `/metrics` or the log shows many errors 500.
- **A buyer sees:** errors, or wrong answers.
- **Do, if it is not urgent:** take the commit back with `git revert` and push it. It goes live
  after green CI.
- **Do, if it is urgent:**
  1. Render, service `seat-rush`, Deploys. Click Rollback next to the last good one.
  2. `/health` must name the old commit.
  3. Run `./check-live.sh`.
  4. Take the bad commit back on main with `git revert`.
  5. **Switch automatic deploys on again** in Settings: "After CI Checks Pass". A rollback switches
     them off.
- **If a green commit does not go live:** Render waits for all jobs of CI, also for the one that
  brings the page to GitHub Pages and for the walk in a real browser. A new version of Chrome can
  turn the walk red without a change of ours. Start a failed job again on GitHub. If it is urgent,
  click "Manual Deploy" in Render.
- **After a change of `render.yaml`:** first green CI on main, then Vaibhav clicks "Manual sync" on
  the page of the Blueprint in Render. Auto Sync is off there since 31 December 2026 (Blueprint,
  Settings). Before, Render deployed such a change at once, without waiting for CI (entries 55 and
  59 of the log). Without the click the new setting is not there, although the new code can be live
  already. Nobody has tried such a change since.
- **Two clicks do not wait for CI:** "Manual Deploy" and "Manual sync". So look at CI before.
- **Three traps:**
  - **A new table step.** If the bad version brought one, the old version does not start: "Can't
    locate revision identified by ...". Then a rollback is not possible. Repair it with a new
    commit. So a new table step gets a commit of its own.
  - **Old secrets.** A rollback also brings back the settings of the old deploy, so also a password
    that was changed since then.
  - **Seven days.** Render keeps the old builds of a free service for 7 days, and at most 5 of them.
- **A drill showed:** on 30 December a rollback on the live service took less than a minute, and
  `/health` answered all the time ([results/deploys.txt](../results/deploys.txt)). A normal deploy
  took 45 seconds once and 13 minutes another time, so wait before you think that it was refused.
  The list of deployments on GitHub names the wrong commit after a rollback. In Docker, tables that
  were one step newer than the code stopped the start with the sentence above.

## Version 2.0 went live, and how to go back

Done on 1 January 2027, by the plan of entry 89 and without a red step (entry 93). Main moved three
times. Each commit was green on the branch `orders` before, and the next move came only when CI on
main was green and `/health` named the last one. From the push to `/health` each
took between 2:44 and 4:04 minutes. These were the steps:

1. From main: `./check-live.sh` must be green.
2. `git push origin 8dc5f43:main`. Only the table step. Wait until `/health` names `8dc5f43`.
3. `git push origin 9bd1641:main`. The service with orders, still with the page of version 1.1. Wait
   until `/health` names `9bd1641`. Then hold a seat on the live page and let it go.
4. `git push origin orders:main`. The new page, and a small repair of the service (entry 91). Wait
   until `/health` names this commit, and open the page. It is the new one if it says "Choose up to
   6 free seats".
5. From main: `./check-live.sh` must be green. It has 15 rules now, and 11 before.

- **If step 2 had not gone live:** look at the log in Render. If the table step has run, version 1.1
  works only until it sleeps, because it cannot start with the newer tables. Repair it at once with
  a new commit.
- **If step 3 or 4 had not gone live:** everything before it goes on working. There is no hurry.

**Going back to the service without orders.** Only if the orders themselves are wrong. For a mistake
of the page, or if `9bd1641` is good enough, this is not needed.

1. First the page of version 1.1. GitHub, Actions, the run of `9bd1641` on main, "Re-run all jobs".
   This is possible for 30 days. Later: a new commit with
   `git checkout 9bd1641 -- web walk` and green CI.
2. Open the page. It is the old one if it says "Choose a free seat. It is held for you".
3. Wait 12 minutes: a browser may keep the new page for 10, and an order lives for 2.
4. Render, Deploys, Rollback to `8dc5f43`. Render keeps the last 5 builds, and only for 7 days.
   `/health` must name it.
5. Run `./check-live.sh` with the newest code. It names an order that is booked only in part.
6. Take the page and the orders back on main too, with `git revert`. Otherwise the next push brings
   them again. Then switch automatic deploys on again in Render.

**Never go back to version 1.1 or 1.0** after step 2. They do not start with the newer tables.

- **A drill showed:** going live worked as written. Going back was not tried on the live service. In
  Docker version 1.1 went on working while the new tables came, and did not start with them
  afterwards (entry 83).

## A free limit is used up

| Limit in a month | Then | A buyer sees |
|---|---|---|
| Render: 750 hours for all free services together | Render stops all of them until the next month, also those of other projects. | No answer of ours |
| Render: 5 GB of traffic | The same, as long as no payment card is linked. | No answer of ours |
| Neon: 100 compute hours, or 5 GB of traffic | Postgres is off until the next month. | 503. When the service sleeps, it cannot start again. |
| Neon: 1 GB of data | Nothing new can be stored. | Reading works, holding and booking do not. |
| Upstash: 500,000 commands | Redis refuses. | Nothing, see "Redis is down" |

- **You notice:** in the dashboards of the three hosts.
- **Do:** wait for the next month. The budget is zero, so nobody links a card. Run the service in
  Docker to show it.
- **A drill showed:** not tried. The table comes from the documentation of the hosts, read on 30
  December 2026.

## A secret has leaked

The repository is public. A secret that was in it once has leaked, also if the commit is gone.

- **You notice:** GitHub or a host writes to you, or you see it yourself.
- **A buyer sees:** some 503 while the password of Postgres changes. After a new `TOKEN_KEY`,
  everybody has to log in again.
- **Do:** first make the old one worthless, then clean up.

| Secret | Do |
|---|---|
| `DATABASE_URL` | Neon, Roles, Reset password. Put the new address into Render, "Save and deploy". Then restart the compute in Neon, because open connections survive a new password. |
| `REDIS_URL` | Upstash, reset the password. Put the new address into Render, "Save and deploy". |
| `TOKEN_KEY` | Put 64 new random characters into Render, "Save and deploy". `openssl rand -hex 32` makes them. All old tokens end at once. |

After that `/ready` must say `true` twice, and `./check-live.sh` must be green. **Do not roll back
to a deploy from before the change**, because that brings the old secret back.

- **A drill showed:** not tried. A test shows that a token with another key is refused.

## The checking script is red

- **You notice:** `./check-live.sh` ends with `RED` and names the rule and how many cases it found.
- **A buyer sees:** perhaps nothing. Perhaps two people have the same seat.
- **Do:**
  1. Stop the selling: Render, Settings, "Suspend Web Service".
  2. Keep the tables as they are. Make a branch in Neon, which is a copy. Correct nothing by hand
     yet.
  3. Run the query of the broken rule from `app/check.py` on the copy, to see the rows.
  4. Look in the log for the requests of that time. Write a test that shows the mistake, and only
     then repair it.
- **A drill showed:** the script has never been red on the live tables. Tests make every rule red
  once (`tests/test_check.py`). The steps above: not tried.
