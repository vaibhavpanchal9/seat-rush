"""Reading: what a buyer sees."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.db import engine
from app.main import app
from app.seed import seed_small_hall
from tests.database import add_booking, add_buyer, add_hold, add_show

client = TestClient(app)


def get(path):
    response = client.get(path)
    assert response.status_code == 200, response.text
    return response.json()


def test_list_has_the_next_14_evenings():
    seed_small_hall(engine)

    evenings = get("/shows")

    starts = [evening["starts_at"] for evening in evenings]
    assert len(evenings) == 14
    assert starts == sorted(starts)
    assert all(start.endswith("T19:30:00+05:30") for start in starts)  # the time in India
    assert {evening["free_seats"] for evening in evenings} == {200}


def test_list_has_only_evenings_of_the_small_hall_that_have_not_begun():
    with engine.begin() as connection:
        add_show(connection, starts="-1 second")
        later, _ = add_show(connection, starts="2 days")
        soon, _ = add_show(connection, starts="1 minute")
        add_show(connection, starts="1 day", hall="big")

    assert [evening["id"] for evening in get("/shows")] == [soon, later]


def test_state_of_a_seat_follows_the_clock():
    with engine.begin() as connection:
        show, [untouched, ended, alive, booked] = add_show(connection, seat_count=4)
        buyer = add_buyer(connection, "buyer")
        add_hold(connection, ended, buyer, starts="-3 minutes", ends="-1 second")
        add_hold(connection, alive, buyer)
        hold = add_hold(connection, booked, buyer, starts="-3 minutes", ends="-1 second")
        add_booking(connection, booked, hold, buyer)

    states = {seat["id"]: seat["state"] for seat in get(f"/shows/{show}/seats")}

    assert states == {untouched: "free", ended: "free", alive: "held", booked: "booked"}
    assert get(f"/shows/{show}")["free_seats"] == 2
    assert get("/shows")[0]["free_seats"] == 2


def test_no_answer_names_a_buyer_or_a_hold():
    with engine.begin() as connection:
        show, [held, booked] = add_show(connection, seat_count=2)
        buyer = add_buyer(connection, "somebody")
        add_hold(connection, held, buyer)
        add_booking(connection, booked, add_hold(connection, booked, buyer), buyer)

    one = get(f"/shows/{show}")
    seat_map = get(f"/shows/{show}/seats")

    assert set(one) == set(get("/shows")[0]) == {"id", "title", "starts_at", "free_seats"}
    assert datetime.fromisoformat(one["starts_at"]).utcoffset().total_seconds() == 5.5 * 3600
    assert seat_map == [
        {"id": held, "row": "A", "number": 1, "state": "held"},
        {"id": booked, "row": "A", "number": 2, "state": "booked"},
    ]


def test_seat_map_is_compressed_if_the_client_accepts_it():
    with engine.begin() as connection:
        show, _ = add_show(connection, seat_count=200)

    path = f"/shows/{show}/seats"
    plain = client.get(path, headers={"Accept-Encoding": "identity"})
    compressed = client.get(path, headers={"Accept-Encoding": "gzip"})

    assert "Content-Encoding" not in plain.headers
    assert compressed.headers["Content-Encoding"] == "gzip"
    assert compressed.json() == plain.json()  # the test client has unpacked it
    assert int(compressed.headers["Content-Length"]) < int(plain.headers["Content-Length"]) / 5


@pytest.mark.parametrize("show_id", [0, -1, 999, 2**63, -(2**63) - 1])
@pytest.mark.parametrize("path", ["/shows/{}", "/shows/{}/seats"])
def test_unknown_show_answers_404(path, show_id):
    assert client.get(path.format(show_id)).status_code == 404


def test_connection_that_postgres_has_closed_does_not_hurt():
    get("/shows")
    # Neon does this after five quiet minutes.
    close = text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :name")
    with create_engine(engine.url.set(database="postgres")).connect() as other:
        assert other.scalars(close, {"name": engine.url.database}).all()

    get("/shows")


def test_connection_that_is_closed_while_it_is_tested_does_not_hurt(monkeypatch):
    # The same without luck. SQLAlchemy tests a connection before it lends it. If Postgres closes it
    # in this very moment, the test ends with an error that does not say "gone" (entry 91).
    engine.dispose()  # a new connection is not tested: the first request makes one for the second
    get("/shows")
    tested = []

    def fails_once(connection):
        tested.append(connection)
        if len(tested) == 1:
            raise engine.dialect.loaded_dbapi.ProgrammingError("can't change 'autocommit' now")
        return True

    monkeypatch.setattr(engine.dialect, "do_ping", fails_once)
    get("/shows")
    assert len(tested) == 1
