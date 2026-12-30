"""One JSON line for each request, and nothing secret in it."""

import json
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert

from app import accounts, booking, limits, shows
from app.accounts import make_token
from app.db import engine, for_request
from app.main import app
from app.tables import buyers
from tests.database import add_buyer, add_show

client = TestClient(app)


@pytest.fixture
def lines(capfd):
    """The lines since the last time. Each one must be JSON."""
    return lambda: [json.loads(line) for line in capfd.readouterr().out.splitlines()]


def test_the_line_of_a_request(lines):
    with engine.begin() as connection:
        show, _ = add_show(connection)
    answer = client.get(f"/shows/{show}?token=geheim")

    [line] = lines()
    assert line.pop("ms") > 0
    assert re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", line.pop("time"))
    assert line == {
        "request": answer.headers["X-Request-ID"],
        "method": "GET",
        "pattern": "/shows/{show_id}",
        "status": 200,
    }


def test_every_request_has_another_number_and_none_from_the_visitor(lines):
    sent = {"X-Request-ID": "geheim"}
    numbers = [client.get("/shows", headers=sent).headers["X-Request-ID"] for _ in range(3)]
    assert all(re.fullmatch("[0-9a-f]{16}", number) for number in numbers)
    assert [line["request"] for line in lines()] == numbers
    assert len(set(numbers)) == 3


def test_a_good_answer_of_health_writes_no_line(lines):
    assert "X-Request-ID" in client.get("/health").headers
    assert lines() == []
    client.post("/health")
    assert [line["status"] for line in lines()] == [405]


def test_what_a_visitor_makes_up_is_not_in_the_line(lines):
    client.get("/geheim/x")
    client.request("GEHEIM", "/shows")
    found = [(line["method"], line["pattern"], line["status"]) for line in lines()]
    assert found == [("GET", "unknown", 404), ("other", "/shows", 405)]


def test_an_unexpected_error_is_one_line_without_its_text(lines, monkeypatch, capfd):
    """The text of this error shows the whole row, with the hash of the password."""

    def store_without_a_name(name, password_hash):
        with for_request(engine) as connection:
            connection.execute(insert(buyers).values(name=None, password_hash=password_hash))

    monkeypatch.setattr(accounts, "store_buyer", store_without_a_name)
    answer = client.post("/auth/signup", json={"name": "asha", "password": "a good password"})

    out, err = capfd.readouterr()
    [line] = map(json.loads, out.splitlines())
    assert (answer.status_code, line["status"]) == (500, 500)
    assert line["request"] == answer.json()["request"]
    assert line["error"] == "IntegrityError (NotNullViolation)"
    assert [re.sub(r":\d+", "", place) for place in line["at"]][:1] == ["accounts.py sign_up"]
    assert "argon2" not in out + err + answer.text


def test_a_database_that_is_away_is_one_short_line(lines, monkeypatch):
    def away(*_):
        from sqlalchemy.exc import OperationalError

        raise OperationalError("SELECT geheim", {}, ConnectionError("geheim"))

    monkeypatch.setattr(shows, "for_request", away)
    assert client.get("/shows").status_code == 503
    [line] = lines()
    assert (line["status"], line["error"]) == (503, "OperationalError (ConnectionError)")
    assert "geheim" not in json.dumps(line)


def test_nothing_secret_is_in_any_line(monkeypatch, capfd, caplog):
    monkeypatch.setattr(limits, "HEADER", "CF-Connecting-IP")
    from_home = TestClient(
        app, client=("203.0.113.8", 5000), headers={"CF-Connecting-IP": "203.0.113.7"}
    )
    password = "a-secret-password"
    account = {"name": "asha-the-buyer", "password": password}
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        ravi = make_token(add_buyer(connection, "ravi-the-buyer"))

    def everything():
        from_home.post("/auth/signup?q=geheim", json=account)
        answer = from_home.post("/auth/login?q=geheim", json=account)
        token = answer.json().get("access_token", ravi)
        headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "my-geheim-key"}
        from_home.get(f"/me?token={token}", headers=headers)
        held = from_home.post(f"/seats/{seat}/hold", headers=headers).json()
        path = f"/holds/{held.get('hold_id', 'geheim')}"
        from_home.post(f"{path}/confirm", headers=headers)
        from_home.delete(path, headers=headers)
        from_home.get("/me/bookings", headers=headers)
        return token

    tokens = [ravi, everything()]

    def broken(*values):
        raise RuntimeError(f"geheim {values} {password}")

    for part, name in ((accounts, "in_turn"), (accounts, "find_buyer"), (booking, "for_request")):
        monkeypatch.setattr(part, name, broken)
    everything()

    out, err = capfd.readouterr()
    lines = [json.loads(line) for line in out.splitlines()]
    assert len(lines) == 14
    assert [line["status"] for line in lines].count(500) >= 4
    ours = [record.getMessage() for record in caplog.records if record.name != "httpx"]
    text = out + err + "".join(ours)
    secrets = ["asha", "ravi", password, "argon2", "203.0.113", "geheim", *tokens]
    assert [secret for secret in secrets if secret in text] == []
