"""GET /me/bookings: every buyer sees their own bookings, and nobody else's."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.accounts import make_token
from app.db import engine
from app.main import app
from app.tables import holds
from tests.database import add_booking, add_buyer, add_hold, add_order, add_show

client = TestClient(app)


def get(buyer):
    answer = client.get("/me/bookings", headers={"Authorization": f"Bearer {make_token(buyer)}"})
    assert answer.status_code == 200
    return answer.json()


def book(connection, seat, buyer, at="0 minutes"):
    add_booking(connection, seat, add_hold(connection, seat, buyer, at), buyer)


def test_each_buyer_sees_only_their_own_bookings():
    with engine.begin() as connection:
        asha, ravi, mina = (add_buyer(connection, name) for name in ("asha", "ravi", "mina"))
        late, [a1, a2, held] = add_show(connection, starts="9 days", seat_count=3)
        early, [b1] = add_show(connection, starts="2 days")
        book(connection, a1, asha, "-9 minutes")
        book(connection, a2, ravi, "-8 minutes")
        book(connection, b1, asha, "-7 minutes")
        add_hold(connection, held, asha)  # held only, so it is not in the list

    first, second = get(asha)["bookings"]
    assert [first["seat_id"], second["seat_id"]] == [b1, a1]  # the newest booking is the first
    assert (first["show_id"], second["show_id"]) == (early, late)
    assert set(second) == {
        "booking_id",
        "order_id",
        "show_id",
        "title",
        "starts_at",
        "seat_id",
        "row",
        "number",
    }
    assert (second["title"], second["row"], second["number"]) == ("A show", "A", 1)
    assert second["starts_at"] == client.get(f"/shows/{late}").json()["starts_at"]
    assert datetime.fromisoformat(second["starts_at"]) > datetime.fromisoformat(first["starts_at"])
    assert [booking["seat_id"] for booking in get(ravi)["bookings"]] == [a2]
    assert get(mina) == {"bookings": [], "more": False}


def test_the_seats_of_one_order_have_its_number():
    with engine.begin() as connection:
        asha = add_buyer(connection, "asha")
        _, [a, b, alone] = add_show(connection, seat_count=3)
        order = add_order(connection, [a, b], asha)
        for hold in connection.execute(select(holds)).all():
            add_booking(connection, hold.seat_id, hold.id, asha)
        book(connection, alone, asha)

    orders = {booking["seat_id"]: booking["order_id"] for booking in get(asha)["bookings"]}
    assert orders == {a: str(order), b: str(order), alone: None}


@pytest.mark.parametrize(("count", "more"), [(200, False), (201, True)])
def test_at_most_200_and_the_answer_says_if_there_are_more(count, more):
    with engine.begin() as connection:
        asha = add_buyer(connection, "asha")
        _, seats = add_show(connection, seat_count=count)
        for seat in seats:
            book(connection, seat, asha)

    answer = get(asha)
    assert answer["more"] is more
    assert [booking["seat_id"] for booking in answer["bookings"]] == seats[::-1][:200]


def test_without_a_token_there_is_no_list():
    assert client.get("/me/bookings").status_code == 401
