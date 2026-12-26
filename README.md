# seat-rush

**Only the skeleton is built.** There is a service that answers `GET /health` and says that the
process runs. It cannot show, hold or book a seat yet.

## What this will be

A small ticket service for one show. The show plays every evening, and every evening has 200 seats of
its own. Many buyers want the same seat at the same moment, and exactly one of them may get it.

The project wants to show two things, with tests and with measurements:

- the service never sells a seat twice;
- how fast it stays when many buyers come at once, and what each change did to its speed.

Neither is shown yet. A claim comes into this file only together with its proof: a test that a reader
can run, or a file that a script in this repository wrote.

## Run it

You need Docker with Compose, and the ports 8010, 5434 and 6380 free.

    docker compose up

Then open <http://127.0.0.1:8010/health>. The answer is `{"status":"up"}`. Postgres and Redis start as
well, but so far only the tests talk to them.

Lint and all tests, inside the image:

    docker compose run --rm test

Stop everything with `docker compose down`.

## What it will not do

There will be no real payments, no way to give a booked seat back, no e-mail, no waiting list, and
only one copy of the service. The full list is in part 3 of the plan.

## Read more

- [SPEC.md](SPEC.md): the plan. What is in, what is out, the stages with their dates, and what is cut
  first if time is short.
- [docs/decisions.md](docs/decisions.md): every decision, with its date and its reason.
