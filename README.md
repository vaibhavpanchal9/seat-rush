# seat-rush

**It can show seats, but not sell them yet.** The service lists the coming evenings and shows every
seat of an evening as free, held or booked. Nobody can hold or book one, so for now all are free.

## Try it

It is live at <https://seat-rush.onrender.com/shows>. The free server sleeps after 15 minutes
without a request. The first request after such a pause takes about a minute.

| Address | Answer |
|---|---|
| [/shows](https://seat-rush.onrender.com/shows) | the next 14 evenings, with the number of free seats |
| [/shows/1](https://seat-rush.onrender.com/shows/1) | one evening, by its id from the list |
| [/shows/1/seats](https://seat-rush.onrender.com/shows/1/seats) | the 200 seats of this evening |
| [/health](https://seat-rush.onrender.com/health) | `{"status":"up"}`: the process runs, and nothing more |

## What this will be

A small ticket service for one show. The show plays every evening, and every evening has 200 seats of
its own. Many buyers want the same seat at the same moment, and exactly one of them may get it.

The project wants to show two things, with tests and with measurements:

- the service never sells a seat twice;
- how fast it stays when many buyers come at once, and what each change did to its speed.

Neither is shown yet. A claim comes into this file only together with its proof: a test that a reader
can run, or a file that a script in this repository wrote.

One part of the first claim is there: the database itself refuses a second booking of a seat. The
proof is `test_second_booking_of_a_seat_is_refused` in [tests/test_tables.py](tests/test_tables.py).

## Run it on your computer

You need Docker with Compose, and the ports 8010, 5434 and 6380 free.

    docker compose up

When it starts, the service makes its tables and adds an evening for every day of the next six
months. Then it answers:

| Address | Answer |
|---|---|
| <http://127.0.0.1:8010/shows> | the next 14 evenings, with the number of free seats |
| <http://127.0.0.1:8010/shows/1> | one evening |
| <http://127.0.0.1:8010/shows/1/seats> | its 200 seats |
| <http://127.0.0.1:8010/health> | `{"status":"up"}`: the process runs, and nothing more |

Redis starts as well, but so far only the tests talk to it.

Lint and all tests, inside the image:

    docker compose run --rm test

Stop everything with `docker compose down`.

## What does not work yet

- There are no accounts, and nobody can hold or book a seat.
- There is no page. The answers are plain JSON.
- How it behaves when many buyers come at once has not been tested or measured.

## What it will not do

There will be no real payments, no way to give a booked seat back, no e-mail, no waiting list, and
only one copy of the service. The full list is in part 3 of the plan.

## Read more

- [SPEC.md](SPEC.md): the plan. What is in, what is out, the stages with their dates, and what is cut
  first if time is short.
- [docs/decisions.md](docs/decisions.md): every decision, with its date and its reason.
