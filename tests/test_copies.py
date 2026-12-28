"""The copy of the seat map: the same answer, one second long, made by only one, and what happens
when Redis is in trouble."""

import logging
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep

import pytest
import redis
from fastapi.testclient import TestClient

from app import shows
from app.copies import Copies, InMemory, InRedis
from app.db import engine
from app.main import app
from app.redis_client import CarefulRedis
from tests.database import add_booking, add_buyer, add_hold, add_show
from tests.redis_that_fails import failing_redis

client = TestClient(app, raise_server_exceptions=False)


def use(monkeypatch, place):
    """The service with copies in this place. Gives back a list with one entry for every new map."""
    made = []

    def make(show_id):
        made.append(show_id)
        return shows.packed_map(show_id)

    monkeypatch.setattr(shows, "copies", Copies(place, make))
    return made


@pytest.fixture(params=["memory", "redis"])
def made(request, monkeypatch):
    if request.param == "memory":
        return use(monkeypatch, InMemory())
    address = os.environ["REDIS_URL"]
    assert address.endswith("/1")  # the number of the tests
    redis.Redis.from_url(address).flushdb()
    return use(monkeypatch, InRedis(address))


@pytest.fixture
def show():
    with engine.begin() as connection:
        show_id, seat_ids = add_show(connection, seat_count=200)
        buyer = add_buyer(connection, "buyer")
        add_hold(connection, seat_ids[1], buyer)
        add_booking(connection, seat_ids[2], add_hold(connection, seat_ids[2], buyer), buyer)
    return show_id


def get_map(show_id, encoding="gzip"):
    return client.get(f"/shows/{show_id}/seats", headers={"Accept-Encoding": encoding})


def states(show_id):
    return [seat["state"] for seat in get_map(show_id).json()]


# --- The same answer ------------------------------------------------------------------------------


@pytest.mark.parametrize("encoding", ["gzip", "identity"])
def test_the_copy_is_the_same_answer(made, show, monkeypatch, encoding):
    answers = [get_map(show, encoding), get_map(show, encoding)]
    monkeypatch.setattr(shows, "copies", None)
    from_postgres = get_map(show, encoding)

    assert [answer.headers["X-Seat-Map"] for answer in answers] == ["new", "copy"]
    assert from_postgres.headers["X-Seat-Map"] == "new"
    for answer in answers:
        assert answer.status_code == 200
        assert answer.content == from_postgres.content  # the test client has unpacked it
        for name in ("Content-Type", "Content-Encoding", "Vary"):
            assert answer.headers.get(name) == from_postgres.headers.get(name)
    assert {seat["state"] for seat in answers[1].json()} == {"free", "held", "booked"}


def test_unknown_show_answers_404_and_nothing_is_kept(made):
    assert [get_map(999).status_code for _ in range(2)] == [404, 404]
    assert made == [999, 999]
    assert shows.copies.being_made == {}


def test_every_show_has_a_copy_of_its_own(made, show):
    with engine.begin() as connection:
        other, _ = add_show(connection, starts="2 days", seat_count=3)

    assert [len(get_map(id).json()) for id in (show, other, show, other)] == [200, 3, 200, 3]


# --- One second -----------------------------------------------------------------------------------


def test_postgres_is_asked_again_only_after_a_second(made, show):
    get_map(show)
    get_map(show)
    assert len(made) == 1

    sleep(1.05)

    assert get_map(show).headers["X-Seat-Map"] == "new"
    assert len(made) == 2


def test_an_old_copy_sells_nothing_twice(made, show):
    assert states(show)[0] == "free"
    with engine.begin() as connection:
        first = shows.seats_of_show(show)[0].id
        assert client.post(
            "/auth/signup", json={"name": "late", "password": "long enough"}
        ).is_success
        add_hold(connection, first, add_buyer(connection, "faster"))
    login = client.post("/auth/login", json={"name": "late", "password": "long enough"})
    token = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert states(show)[0] == "free"  # the old copy
    assert client.post(f"/seats/{first}/hold", headers=token).status_code == 409

    sleep(1.05)
    assert states(show)[0] == "held"


# --- Only one at a time ---------------------------------------------------------------------------


def together(count, function):
    barrier = Barrier(count)

    def run(_):
        barrier.wait()
        return function()

    with ThreadPoolExecutor(count) as threads:
        return list(threads.map(run, range(count)))


def test_50_at_the_same_moment_make_one_new_map(made, show):
    answers = together(50, lambda: shows.copies.get(show))

    assert len(made) == 1
    assert sorted(word for _, word in answers) == ["copy"] * 49 + ["new"]
    assert len({packed for packed, _ in answers}) == 1


def test_a_map_that_was_finished_a_moment_ago_is_not_made_again():
    class FinishedBetweenTwoLooks(InMemory):
        looks = 0

        def get(self, show_id):
            self.looks += 1
            return None if self.looks == 1 else b"the map of somebody else"

    made = []
    copies = Copies(FinishedBetweenTwoLooks(), made.append)

    assert copies.get(1) == (b"the map of somebody else", "copy")
    assert made == []


def test_after_a_map_that_failed_the_next_request_works(made, show, monkeypatch):
    make = shows.copies.make

    def broken(show_id):
        sleep(0.2)  # so that the others are waiting
        raise RuntimeError("no map today")

    monkeypatch.setattr(shows.copies, "make", broken)
    with TestClient(app, raise_server_exceptions=False) as shared:
        answers = together(5, lambda: shared.get(f"/shows/{show}/seats").status_code)
    assert answers == [500] * 5

    monkeypatch.setattr(shows.copies, "make", make)
    assert get_map(show).status_code == 200


# --- Redis in trouble -----------------------------------------------------------------------------

IN_TIME = 1.0  # seconds. One time limit is 0.3


def nobody_listens():
    with socket.create_server(("127.0.0.1", 0)) as server:
        return f"redis://127.0.0.1:{server.getsockname()[1]}/0"


def timed_map(show_id):
    begin = monotonic()
    answer = get_map(show_id)
    assert answer.status_code == 200
    assert len(answer.json()) == 200
    return monotonic() - begin


def test_redis_is_stopped(show, monkeypatch, caplog):
    use(monkeypatch, InRedis(nobody_listens()))

    seconds = [timed_map(show) for _ in range(3)]

    print("A map with Redis stopped, in seconds:", [round(number, 3) for number in seconds])
    assert max(seconds) < IN_TIME
    assert caplog.messages == ["Redis failed (ConnectionError). Nobody asks it for 5 s."]


def test_redis_hangs(show, monkeypatch, caplog):
    with failing_redis() as hanging:
        use(monkeypatch, InRedis(hanging.address))

        seconds = [timed_map(show) for _ in range(20)]

        print("A map with Redis hanging, in seconds:", [round(number, 3) for number in seconds])
        assert max(seconds) < IN_TIME
        assert hanging.connections == 1  # only the first one asked, then came the pause
    assert caplog.messages == ["Redis failed (TimeoutError). Nobody asks it for 5 s."]


@pytest.mark.parametrize("refuses", [{"everything"}, {"GET"}, {"SET"}], ids=str)
def test_redis_refuses(show, monkeypatch, caplog, refuses):
    with failing_redis(refuses) as refusing:
        use(monkeypatch, InRedis(refusing.address))

        seconds = [timed_map(show)]
        asked = refusing.asked
        seconds += [timed_map(show) for _ in range(5)]

        print("A map with Redis refusing, in seconds:", [round(number, 3) for number in seconds])
        assert max(seconds) < IN_TIME
        assert refusing.asked == asked > 0
    assert len(caplog.messages) == 1


def test_many_errors_together_are_one_pause_and_one_line(show, monkeypatch, caplog):
    with failing_redis() as hanging:
        made = use(monkeypatch, InRedis(hanging.address))
        begin = monotonic()
        together(50, lambda: shows.copies.get(show))

        assert monotonic() - begin < 2 * IN_TIME
        assert len(made) < 50  # those who wait for the same map still share it
    assert len(caplog.messages) == 1


def test_after_the_pause_redis_is_asked_again(monkeypatch, caplog):
    careful = CarefulRedis(nobody_listens())
    assert careful.ask(lambda client: client.get("x")) is None
    assert careful.ask(lambda client: 1 / 0) is None  # not even called

    careful.pause_until = monotonic()  # five seconds later
    assert careful.ask(lambda client: "an answer") == "an answer"
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


# --- The setting ----------------------------------------------------------------------------------


def test_the_setting_chooses(monkeypatch):
    assert shows.copies is None  # the other tests run without a copy
    assert shows.choose_copies("") is None
    assert isinstance(shows.choose_copies("memory").place, InMemory)
    assert isinstance(shows.choose_copies("redis").place, InRedis)
    with pytest.raises(ValueError, match="must be empty, memory or redis"):
        shows.choose_copies("Redis")
