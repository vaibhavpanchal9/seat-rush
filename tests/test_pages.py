"""Our page can read every answer, also every error. Another page can read none."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import limits, shows
from app.main import app
from app.pages import pages_from

OURS = "https://our-page.example"  # docker-compose.yml sets it for the tests
client = TestClient(app, raise_server_exceptions=False, client=("203.0.113.7", 5000))


def broken(*_):
    raise RuntimeError


def answer_with(status, monkeypatch, headers):
    """One answer of the service with this status."""
    path = "/shows"
    if status == 401:
        path = "/me"
    if status == 404:
        path = "/nothing/here"
    if status == 422:
        path = "/shows/geheim"
    if status == 429:
        monkeypatch.setattr(limits, "WAIT", 0)
        # The clock stands still, so no minute ends in between.
        monkeypatch.setattr(limits.limits, "now", lambda: 1_800_000_005)
        for _ in range(120):
            client.get(path)
    if status == 500:
        monkeypatch.setattr(shows, "for_request", broken)
    if status == 503:
        away = create_engine("postgresql://nobody@127.0.0.1:1/nothing")
        monkeypatch.setattr(shows, "engine", away)
    answer = client.get(path, headers=headers)
    assert answer.status_code == status
    return answer


@pytest.mark.parametrize("status", [200, 401, 404, 422, 429, 500, 503])
def test_our_page_can_read_every_answer(status, monkeypatch):
    answer = answer_with(status, monkeypatch, {"Origin": OURS})
    assert answer.headers["Access-Control-Allow-Origin"] == OURS
    readable = answer.headers["Access-Control-Expose-Headers"].split(", ")
    assert sorted(readable) == ["Retry-After", "X-Request-ID"]
    assert "Access-Control-Allow-Credentials" not in answer.headers


@pytest.mark.parametrize("status", [200, 401, 404, 422, 429, 500, 503])
@pytest.mark.parametrize("other", ["https://example.com", OURS + ".example.com", "null"])
def test_another_page_can_read_none(status, other, monkeypatch):
    answer = answer_with(status, monkeypatch, {"Origin": other})
    assert "Access-Control-Allow-Origin" not in answer.headers


def ask_first(origin, method, header="authorization"):
    """Before anything but a simple reading, a browser asks if the page may do it."""
    wish = {"Access-Control-Request-Method": method, "Access-Control-Request-Headers": header}
    return client.options("/me/bookings", headers={"Origin": origin} | wish)


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "DELETE"])
def test_our_page_may_send_what_it_needs(method):
    answer = ask_first(OURS, method, "authorization, content-type, idempotency-key")
    assert answer.status_code == 200
    assert answer.headers["Access-Control-Allow-Origin"] == OURS


def test_nothing_else_is_allowed():
    assert ask_first(OURS, "PATCH").status_code == 400
    assert ask_first(OURS, "GET", "x-something").status_code == 400
    other = ask_first("https://example.com", "GET")
    assert other.status_code == 400
    assert "Access-Control-Allow-Origin" not in other.headers


def test_the_setting():
    assert pages_from("") == []
    assert pages_from("https://a.github.io, http://127.0.0.1:8020") == [
        "https://a.github.io",
        "http://127.0.0.1:8020",
    ]
    for wrong in ("*", "https://a.github.io/", "https://a.github.io/seat-rush", "a.github.io"):
        with pytest.raises(SystemExit):
            pages_from(wrong)
