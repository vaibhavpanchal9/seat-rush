"""The copy of the seat map: the same answer, one second long, and made by only one."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import sleep

import pytest
from fastapi.testclient import TestClient

from app import shows
from app.copies import Copies
from app.db import engine
from app.main import app
from tests.database import add_booking, add_buyer, add_hold, add_show

client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def made(monkeypatch):
    """One entry for every new map."""
    found = []

    def make(show_id):
        found.append(show_id)
        return shows.packed_map(show_id)

    monkeypatch.setattr(shows, "copies", Copies(make))
    return found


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


@pytest.mark.parametrize(("encoding", "sent"), [("gzip", "gzip"), ("identity", None)])
def test_the_copy_is_the_same_answer(made, show, encoding, sent):
    in_postgres = [seat.model_dump(mode="json") for seat in shows.seats_of_show(show)]
    answers = [get_map(show, encoding), get_map(show, encoding)]

    assert [answer.headers["X-Seat-Map"] for answer in answers] == ["new", "copy"]
    for answer in answers:
        assert answer.status_code == 200
        assert answer.json() == in_postgres  # the test client has unpacked it
        assert answer.headers["Content-Type"] == "application/json"
        assert answer.headers.get("Content-Encoding") == sent
        assert answer.headers["Vary"] == "Accept-Encoding, Origin"
    assert {seat["state"] for seat in in_postgres} == {"free", "held", "booked"}


def test_unknown_show_answers_404_and_nothing_is_kept(made):
    assert [get_map(999).status_code for _ in range(2)] == [404, 404]
    assert made == [999, 999]
    assert shows.copies.being_made == shows.copies.finished == {}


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
    class FinishedBetweenTwoLooks(Copies):
        looks = 0

        def look(self, show_id):
            self.looks += 1
            return None if self.looks == 1 else b"the map of somebody else"

    made = []
    copies = FinishedBetweenTwoLooks(made.append)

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
