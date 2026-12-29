"""GET /ready. What it says without Redis is in test_limits.py."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import limits, ready
from app.main import app

client = TestClient(app)


def test_both_answer():
    answer = client.get("/ready")
    assert (answer.status_code, answer.json()) == (200, {"postgres": True, "redis": True})


def test_postgres_does_not_answer(monkeypatch):
    monkeypatch.setattr(ready, "engine", create_engine("postgresql://nobody@127.0.0.1:1/nothing"))
    answer = client.get("/ready")
    assert (answer.status_code, answer.json()) == (503, {"postgres": False, "redis": True})


def test_the_answer_is_kept_for_ten_seconds(monkeypatch):
    asked = []
    real = limits.limits.redis.ask
    monkeypatch.setattr(limits.limits.redis, "ask", lambda q: asked.append(q) or real(q))
    now = [1000.0]
    monkeypatch.setattr(ready, "monotonic", lambda: now[0])

    for moment, looked in [(1000, 1), (1009.9, 1), (1010, 2)]:
        now[0] = moment
        assert client.get("/ready").status_code == 200
        assert len(asked) == looked
