"""GET /metrics counts every request."""

from fastapi.testclient import TestClient

from app import limits, metrics
from app.accounts import make_token
from app.db import engine
from app.main import app
from tests.database import add_buyer, add_show

client = TestClient(app)


def test_holds_won_and_lost_can_be_read(monkeypatch):
    metrics.requests.clear()
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        tokens = [make_token(add_buyer(connection, name)) for name in ("asha", "ravi", "mina")]
    for token in tokens:
        client.post(f"/seats/{seat}/hold", headers={"Authorization": f"Bearer {token}"})
    client.get("/nothing/here")

    answer = client.get("/metrics")
    assert answer.headers["Content-Type"].startswith("text/plain")
    lines = answer.text.splitlines()
    hold = 'method="POST",pattern="/seats/{seat_id}/hold"'
    assert f'requests_total{{{hold},status="201"}} 1' in lines
    assert f'requests_total{{{hold},status="409"}} 2' in lines
    assert 'requests_total{method="GET",pattern="unknown",status="404"} 1' in lines
    [seconds] = [
        line for line in lines if line.startswith(f'request_seconds_total{{{hold},status="409"')
    ]
    assert 0 < float(seconds.split()[-1]) < 5


def test_it_is_counted_as_reading(monkeypatch):
    monkeypatch.setattr(limits, "WAIT", 0)
    monkeypatch.setattr(limits.limits, "now", lambda: 1_800_000_005)  # no minute ends in between
    visitor = TestClient(app, client=("203.0.113.7", 5000))
    assert [visitor.get("/metrics").status_code for _ in range(121)] == [200] * 120 + [429]
