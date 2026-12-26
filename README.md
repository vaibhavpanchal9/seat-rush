# seat-rush

**Nothing is built yet.** So far this repository holds the plan and the rules for the work.

## What this will be

A small ticket service for one show. The show plays every evening, and every evening has 200 seats of
its own. Many buyers want the same seat at the same moment, and exactly one of them may get it.

The project wants to show two things, with tests and with measurements:

- the service never sells a seat twice;
- how fast it stays when many buyers come at once, and what each change did to its speed.

Neither is shown yet. A claim comes into this file only together with its proof: a test that a reader
can run, or a file that a script in this repository wrote.

## What it will not do

There will be no real payments, no way to give a booked seat back, no e-mail, no waiting list, and
only one copy of the service. The full list is in part 3 of the plan.

## Read more

- [SPEC.md](SPEC.md): the plan. What is in, what is out, the stages with their dates, and what is cut
  first if time is short.
- [docs/decisions.md](docs/decisions.md): every decision, with its date and its reason.
