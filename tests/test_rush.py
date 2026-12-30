"""The rush: many pretend buyers, one seat, one winner. And nothing in it may wait forever."""

from concurrent.futures import ThreadPoolExecutor
from threading import current_thread
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app import limits, rush
from app.accounts import make_token
from app.booking import hold_seat
from app.check import count_cases, one_moment
from app.db import engine
from app.main import app
from app.seed import RUSH_BUYERS, seed_rush, seed_small_hall
from app.tables import RUSH, buyers, holds, seats, shows
from tests.database import add_buyer, add_hold
from tests.errors import assert_error

ALL = len(RUSH_BUYERS)
ONE_WINNER = ["lost"] * (ALL - 1) + ["won"]
client = TestClient(app, client=("203.0.113.7", 5000))


@pytest.fixture(autouse=True)
def seat(monkeypatch):
    """The seat of the rush, as the start of the service makes it. Refusals do not wait."""
    monkeypatch.setattr(limits, "WAIT", 0)
    assert seed_rush(engine) == 1
    with engine.connect() as connection:
        return connection.scalar(select(seats.c.id).join(shows).where(shows.c.hall == RUSH))


def seat_is_held(seat):
    with engine.connect() as connection:
        held = select(seats.c.held_until > func.clock_timestamp()).where(seats.c.id == seat)
        return bool(connection.scalar(held))


def results(answer):
    assert answer.status_code == 200, answer.text
    return [one["result"] for one in answer.json()["buyers"]]


def no_pause():
    rush.turn.free_at = 0


# --- One winner -----------------------------------------------------------------------------------


def test_one_wins_and_the_seat_is_free_again(seat):
    for number in range(1, 4):
        answer = client.post("/rush")
        assert sorted(results(answer)) == ONE_WINNER
        assert [one["buyer"] for one in answer.json()["buyers"]] == list(range(1, ALL + 1))
        assert all(0 < one["ms"] < 5000 for one in answer.json()["buyers"])
        assert answer.json()["seat_is_free"] is True
        assert not seat_is_held(seat)
        with engine.connect() as connection:
            assert connection.scalar(select(func.count()).select_from(holds)) == number
        no_pause()
    with one_moment(engine) as connection:
        assert set(count_cases(connection).values()) == {0}


def test_every_buyer_has_a_thread_of_its_own_and_the_same_function_decides(monkeypatch):
    seen = []

    def watched(*args, **kwargs):
        seen.append((current_thread().name, args[2]))
        return hold_seat(*args, **kwargs)

    monkeypatch.setattr(rush, "hold_seat", watched)
    results(client.post("/rush"))
    names, ids = zip(*seen, strict=True)
    assert len(set(names)) == len(set(ids)) == ALL
    assert all(name.startswith("rush") for name in names)  # none of the 40 threads for visitors


# --- Real buyers ----------------------------------------------------------------------------------


def test_for_a_real_buyer_the_seat_does_not_exist(seat):
    seed_small_hall(engine)
    with engine.begin() as connection:
        token = make_token(add_buyer(connection, "asha"))
        show = connection.scalar(select(shows.c.id).where(shows.c.hall == RUSH))
    hold = client.post(f"/seats/{seat}/hold", headers={"Authorization": f"Bearer {token}"})

    assert_error(hold, "no_such_seat")
    assert not seat_is_held(seat)
    assert_error(client.get(f"/shows/{show}"), "no_such_show")
    assert_error(client.get(f"/shows/{show}/seats"), "no_such_show")
    assert show not in [one["id"] for one in client.get("/shows").json()]


@pytest.mark.parametrize("path", ["/auth/signup", "/auth/login"])
def test_nobody_can_be_a_pretend_buyer(path):
    answer = client.post(path, json={"name": RUSH_BUYERS[0], "password": "nobody can log in"})
    assert (answer.status_code, answer.json()["code"]) == (422, "wrong_input")
    assert {one["field"] for one in answer.json()["fields"]} == {"name"}


def test_the_seed_adds_nothing_twice():
    assert seed_rush(engine) == 0
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(buyers)) == ALL


# --- Who comes too early --------------------------------------------------------------------------


def test_one_rush_at_a_time_and_then_a_pause(seat):
    with engine.begin() as connection, ThreadPoolExecutor(1) as threads:
        connection.execute(select(seats).where(seats.c.id == seat).with_for_update())
        first = threads.submit(client.post, "/rush")
        while not rush.turn.running:  # the rush waits for the lock, with all connections
            sleep(0.01)
        second = client.post("/rush")
        connection.rollback()
        assert sorted(results(first.result())) == ONE_WINNER
    seconds = int(second.headers["Retry-After"])
    assert 1 <= seconds <= rush.LONGEST + rush.PAUSE
    assert_error(second, "rush_is_running", seconds=seconds)

    third = client.post("/rush")
    assert_error(third, "rush_needs_a_pause", seconds=int(third.headers["Retry-After"]))
    assert 8 <= int(third.headers["Retry-After"]) <= 10


def test_three_in_a_minute_for_one_address_and_an_early_click_does_not_count(monkeypatch):
    monkeypatch.setattr(limits.limits, "now", lambda: 1_800_000_005)
    for _ in range(3):
        results(client.post("/rush"))
        assert_error(client.post("/rush"), "rush_needs_a_pause", seconds=10)
        no_pause()
    assert_error(client.post("/rush"), "too_many_requests", seconds=55)
    neighbour = TestClient(app, client=("203.0.113.8", 5000))
    results(neighbour.post("/rush"))


def test_after_a_stop_in_the_middle_the_rush_says_when_the_seat_is_free(seat):
    with engine.begin() as connection:
        buyer = connection.scalar(select(buyers.c.id).limit(1))
        add_hold(connection, seat, buyer, starts="-80 seconds", ends="40 seconds")
    answer = client.post("/rush")
    assert_error(answer, "rush_seat_is_held", seconds=int(answer.headers["Retry-After"]))
    assert 38 <= int(answer.headers["Retry-After"]) <= 40


# --- Nothing waits forever ------------------------------------------------------------------------


def test_who_has_no_answer_in_time_is_shown_and_a_late_winner_lets_go(seat, monkeypatch):
    monkeypatch.setattr(rush, "LONGEST", 0.5)
    monkeypatch.setattr(rush, "ALL_READY", 0.5)
    with engine.begin() as connection:
        connection.execute(select(seats).where(seats.c.id == seat).with_for_update())
        begin = monotonic()
        answer = client.post("/rush")
        assert monotonic() - begin < 3
        assert results(answer) == ["no answer"] * ALL
        assert {one["ms"] for one in answer.json()["buyers"]} == {None}
    # Now the lock is gone, and somebody wins too late. Nobody else would let this hold go.
    end = monotonic() + 5
    while monotonic() < end:
        with engine.connect() as connection:
            count = connection.scalar(select(func.count()).select_from(holds))
        if count and not seat_is_held(seat):
            return
        sleep(0.05)
    raise AssertionError("the seat is still held")


def test_if_the_computer_gives_no_more_threads_nobody_waits_at_the_start(monkeypatch):
    class Few(ThreadPoolExecutor):
        given = 0

        def submit(self, work, *values):
            Few.given += 1
            if Few.given > 20:
                raise RuntimeError("can't start new thread")
            return super().submit(work, *values)

    monkeypatch.setattr(rush, "ThreadPoolExecutor", Few)
    begin = monotonic()
    assert_error(client.post("/rush"), "no_rush")
    assert monotonic() - begin < 2
    assert rush.turn.running is False


def test_if_not_all_come_to_the_start_nobody_waits_there(monkeypatch):
    monkeypatch.setattr(rush, "ALL_READY", 0.3)
    one_buyer = rush.Run.one_buyer

    def one_is_missing(run, number, buyer_id):
        if number != ALL:
            one_buyer(run, number, buyer_id)

    monkeypatch.setattr(rush.Run, "one_buyer", one_is_missing)
    begin = monotonic()
    assert_error(client.post("/rush"), "no_rush")
    assert monotonic() - begin < 3


def test_if_the_winner_cannot_let_go_the_answer_says_so(seat, monkeypatch):
    def broken(*_):
        raise TimeoutError

    monkeypatch.setattr(rush, "let_go", broken)
    answer = client.post("/rush")
    assert sorted(results(answer)) == ONE_WINNER
    assert answer.json()["seat_is_free"] is False
    assert seat_is_held(seat)
    no_pause()
    assert client.post("/rush").status_code == 409


def test_without_a_free_connection_there_is_an_answer_too(seat, monkeypatch):
    monkeypatch.setattr(engine.pool, "_timeout", 0.3)
    borrowed = [engine.connect() for _ in range(15)]
    try:
        assert_error(client.post("/rush"), "database_down")
    finally:
        for connection in borrowed:
            connection.close()
    assert rush.turn.running is False


def test_a_booked_seat_is_no_rush(seat):
    with engine.begin() as connection:
        connection.execute(update(seats).where(seats.c.id == seat).values(booked=True))
    assert_error(client.post("/rush"), "no_rush")
