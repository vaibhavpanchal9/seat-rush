"""The limits: who is refused, for how long, and what a refusal costs. The tests set the clock."""

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from ipaddress import ip_address
from time import monotonic, sleep
from types import SimpleNamespace
from uuid import uuid4

import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy import insert

from app import accounts, booking, limits, shows
from app.accounts import make_token
from app.db import engine
from app.main import app
from app.redis_client import CarefulRedis
from app.tables import buyers
from tests.database import add_buyer, add_show
from tests.redis_that_fails import failing_redis
from tests.test_accounts import wait_until
from tests.test_redis_client import nobody_listens

HEADER = "CF-Connecting-IP"
REAL_WAIT = limits.WAIT  # most tests set it to 0
HOME = "203.0.113.7"  # an address that is only for examples
WINDOW_BEGINS = 1_800_000_000  # a window of one minute and one of ten minutes begin here


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Five seconds after the beginning of a window. Refusals do not wait, if a test wants none."""
    clock = SimpleNamespace(now=WINDOW_BEGINS + 5)
    monkeypatch.setattr(limits.limits, "now", lambda: clock.now)
    monkeypatch.setattr(limits, "WAIT", 0)
    monkeypatch.setattr(limits, "HEADER", HEADER)
    monkeypatch.setattr(limits, "told", False)
    return clock


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def buyer_tokens(count):
    rows = [{"name": f"buyer-{n}", "password_hash": "x"} for n in range(count)]
    with engine.begin() as connection:
        ids = connection.scalars(insert(buyers).returning(buyers.c.id), rows).all()
    return [make_token(id) for id in ids]


@pytest.fixture
def asks(monkeypatch):
    """Every question to Redis, counted."""
    asks = []
    real = limits.limits.redis.ask
    monkeypatch.setattr(limits.limits.redis, "ask", lambda q: asks.append(q) or real(q))
    return asks


# --- Every limit ----------------------------------------------------------------------------------


def address(n):
    return f"10.0.{n // 250}.{n % 250 + 1}"


def sign_up(client, n, one, tokens):
    body = {"name": f"new-{n}", "password": "a good password"}
    return client.post("/auth/signup", json=body, headers={HEADER: HOME})


def log_in(client, n, one, tokens):
    same_name = one == "name"
    body = {"name": "asha" if same_name else f"nobody-{n}", "password": "a good password"}
    return client.post(
        "/auth/login", json=body, headers={HEADER: address(n) if same_name else HOME}
    )


def buying(path, method="POST"):
    def ask(client, n, one, tokens):
        """One buyer from many addresses, or many buyers behind one address."""
        same_buyer = one == "buyer"
        token = tokens[0] if same_buyer else tokens[n % len(tokens)]
        headers = {
            HEADER: address(n) if same_buyer else HOME,
            "Authorization": f"Bearer {token}",
            "Idempotency-Key": f"key-{n}",
        }
        return client.request(method, path, headers=headers)

    return ask


def read(client, n, one, tokens):
    paths = ["/shows", "/shows/1", "/shows/1/seats", "/me", "/me/bookings"]
    return client.get(paths[n % 5], headers={HEADER: HOME})


hold, confirm = buying("/seats/999/hold"), buying(f"/holds/{uuid4()}/confirm")
let_go = buying(f"/holds/{uuid4()}", "DELETE")
EVERY_LIMIT = [
    ("sign up", sign_up, "address", 20, 600),
    ("log in", log_in, "name", 10, 60),
    ("log in", log_in, "address", 30, 60),
    ("hold", hold, "buyer", 20, 60),
    ("hold", hold, "address", 120, 60),
    ("confirm", confirm, "buyer", 20, 60),
    ("confirm", confirm, "address", 120, 60),
    ("let go", let_go, "buyer", 20, 60),
    ("let go", let_go, "address", 120, 60),
    ("read", read, "address", 120, 60),
]


@pytest.mark.parametrize(
    ("what", "ask", "one", "most", "seconds"),
    EVERY_LIMIT,
    ids=[f"{row[0]} by {row[2]}" for row in EVERY_LIMIT],
)
def test_every_limit(client, clock, monkeypatch, what, ask, one, most, seconds):
    tokens = buyer_tokens(10)
    passed = [ask(client, n, one, tokens).status_code for n in range(most)]
    assert 429 not in passed

    with monkeypatch.context() as broken:  # the expensive work must not even begin
        broken.setattr(accounts, "in_turn", None)
        for part in (accounts, booking, shows):
            broken.setattr(part, "engine", None)
        refused = ask(client, most, one, tokens)
        assert refused.status_code == 429
        assert refused.headers["Retry-After"] == str(seconds - 5)
        assert refused.json() == {
            "detail": f"Too many requests. Try again in {seconds - 5} seconds."
        }
        clock.now = WINDOW_BEGINS + seconds - 0.5
        assert ask(client, most + 1, one, tokens).headers["Retry-After"] == "1"

    clock.now = WINDOW_BEGINS + seconds
    assert ask(client, most + 2, one, tokens).status_code == passed[2]


def test_every_counter_in_redis_ends_with_its_window(client):
    [token] = buyer_tokens(1)
    sign_up(client, 1, "address", [])
    log_in(client, 1, "name", [])
    hold(client, 1, "buyer", [token])
    confirm(client, 1, "buyer", [token])

    in_redis = limits.limits.redis.client
    left = {name.decode(): in_redis.ttl(name) for name in in_redis.scan_iter("limit:*")}
    assert len(left) == 7
    assert left.pop(f"limit:signup address:{HOME}:{WINDOW_BEGINS // 600}") in (594, 595)
    assert set(left.values()) <= {54, 55}


def test_memory_forgets_by_itself():
    async def count():
        one = limits.Limits(None)
        end = one.now() + 0.1
        one.count_here("a counter", end)
        one.keep(one.over, ("hold buyer", "a token"), end, end)
        before = len(one.counted), len(one.over)
        await asyncio.sleep(0.2)
        return before, one.counted, one.over

    assert asyncio.run(count()) == ((1, 1), {}, {})


@pytest.mark.parametrize(("setting", "refused"), [("off", False), ("high", False), ("", True)])
def test_the_setting_for_the_load_runs(client, monkeypatch, setting, refused):
    chosen = limits.choose_limits(setting, os.environ["REDIS_URL"])
    monkeypatch.setattr(accounts, "limits", chosen)
    [token] = buyer_tokens(1)

    answers = {hold(client, n, "buyer", [token]).status_code for n in range(30)}
    assert answers == ({404, 429} if refused else {404})


def test_a_wrong_setting_is_refused():
    with pytest.raises(ValueError, match="LIMITS must be"):
        limits.choose_limits("of", None)


# --- The address ----------------------------------------------------------------------------------


@pytest.mark.parametrize("setting", ["", HEADER])
def test_a_forged_header_changes_nothing(monkeypatch, setting):
    """Without the setting, the address of the connection counts, and with it only that header."""
    monkeypatch.setattr(limits, "HEADER", setting)
    client = TestClient(app, client=(HOME, 50000))
    own = {HEADER: HOME} if setting else {}

    def ask(n):
        forged = {"X-Forwarded-For": address(n), "X-Real-IP": address(n), "Forwarded": address(n)}
        if not setting:
            forged[HEADER] = address(n)
        return client.get("/shows", headers=forged | own).status_code

    assert [ask(n) for n in range(122)] == [200] * 120 + [429] * 2


@pytest.mark.parametrize("sent", [{}, {HEADER: "no address"}])
def test_without_the_header_nobody_shares_a_counter(client, caplog, sent):
    assert {client.get("/shows", headers=sent).status_code for _ in range(130)} == {200}
    assert caplog.messages == [f"No good address in the header {HEADER}. It is not counted."]


def test_one_network_of_ipv6_counts_as_one(client):
    def ask(text):
        return client.get("/shows", headers={HEADER: text}).status_code

    network = int(ip_address("2001:db8:1:2::"))
    assert {ask(str(ip_address(network + n * 2**50 + n))) for n in range(120)} == {200}
    assert ask("2001:db8:1:2:ffff::1") == 429
    assert ask("2001:db8:1:3::1") == 200


def test_an_ipv4_address_inside_ipv6_is_that_address(client):
    for _ in range(120):
        client.get("/shows", headers={HEADER: HOME})
    assert client.get("/shows", headers={HEADER: f"::ffff:{HOME}"}).status_code == 429


# --- The greedy client ----------------------------------------------------------------------------


def test_a_greedy_buyer_does_not_block_the_others_behind_the_address(client, asks):
    greedy, other = buyer_tokens(2)

    def ask(token):
        headers = {HEADER: HOME, "Authorization": f"Bearer {token}"}
        return client.post("/seats/999/hold", headers=headers).status_code

    assert [ask(greedy) for _ in range(221)] == [404] * 20 + [429] * 201
    assert len(asks) == 21  # after the first refusal, Redis is not asked again
    assert ask(other) == 404


def test_reading_never_asks_redis(client, asks):
    assert client.get("/shows", headers={HEADER: HOME}).status_code == 200
    assert asks == []


def test_waiting_refusals_do_not_slow_the_seat_map(client, monkeypatch):
    """45 are waiting, more than there are threads."""
    monkeypatch.setattr(limits, "WAIT", REAL_WAIT)
    with engine.begin() as connection:
        show, _ = add_show(connection)
        token = make_token(add_buyer(connection, "asha"))
    for n in range(20):
        hold(client, n, "buyer", [token])

    def refused(n):
        begin = monotonic()
        return hold(client, n, "buyer", [token]).status_code, monotonic() - begin

    with ThreadPoolExecutor(45) as threads:
        waiting = [threads.submit(refused, n) for n in range(45)]
        wait_until(lambda: limits.limits.waiting == 45)
        begin = monotonic()
        assert client.get(f"/shows/{show}/seats", headers={HEADER: HOME}).status_code == 200
        assert monotonic() - begin < 0.5
        assert not any(one.done() for one in waiting)
        answers = [one.result() for one in waiting]

    assert {status for status, _ in answers} == {429}
    assert min(seconds for _, seconds in answers) >= 1
    assert max(seconds for _, seconds in answers) < 2  # nobody stood in line for a thread
    assert limits.limits.waiting == 0


def test_only_so_many_wait(client, monkeypatch):
    assert limits.MOST_WAITING == 200
    monkeypatch.setattr(limits, "MOST_WAITING", 2)
    [token] = buyer_tokens(1)
    for n in range(21):
        hold(client, n, "buyer", [token])
    monkeypatch.setattr(limits, "WAIT", REAL_WAIT)

    with ThreadPoolExecutor(5) as threads:
        asked = [threads.submit(hold, client, n, "buyer", [token]) for n in range(5)]
        wait_until(lambda: sum(one.done() for one in asked) == 3)
        assert limits.limits.waiting == 2
        assert {one.result().status_code for one in asked} == {429}


# --- Redis is down --------------------------------------------------------------------------------


@pytest.mark.parametrize("trouble", ["stopped", "hanging", "refusing"])
def test_without_redis_the_limits_still_count(client, monkeypatch, caplog, trouble):
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        token = make_token(add_buyer(connection, "asha"))
    headers = {HEADER: HOME, "Authorization": f"Bearer {token}"}

    with failing_redis("everything" if trouble == "refusing" else None) as failing:
        where = nobody_listens() if trouble == "stopped" else failing.address
        monkeypatch.setattr(limits.limits, "redis", CarefulRedis(where))
        begin = monotonic()
        held = client.post(f"/seats/{seat}/hold", headers=headers)
        assert monotonic() - begin < 1
        again = [client.post(f"/seats/{seat}/hold", headers=headers) for _ in range(20)]
        booked = client.post(
            f"/holds/{held.json()['hold_id']}/confirm", headers=headers | {"Idempotency-Key": "k"}
        )
        ready = client.get("/ready")

    assert held.status_code == 201
    assert [answer.status_code for answer in again] == [200] * 19 + [429]
    assert booked.status_code == 201
    assert (ready.status_code, ready.json()) == (503, {"postgres": True, "redis": False})
    kind = {"stopped": "ConnectionError", "hanging": "TimeoutError", "refusing": "ResponseError"}
    assert caplog.messages == [f"Redis failed ({kind[trouble]}). Nobody asks it for 5 s."]


def test_a_hanging_redis_does_not_slow_the_seat_map(client, monkeypatch):
    with engine.begin() as connection:
        show, _ = add_show(connection)
    tokens = buyer_tokens(45)
    release = []
    end = monotonic() + 3  # not for ever: a broken service must turn this red, and not hang it

    def hang(question):
        while not release and monotonic() < end:
            sleep(0.01)

    monkeypatch.setattr(limits.limits, "redis", SimpleNamespace(ask=hang))
    with ThreadPoolExecutor(45) as threads:
        holds = [threads.submit(hold, client, n, "address", tokens) for n in range(45)]
        sleep(0.3)
        try:
            begin = monotonic()
            assert client.get(f"/shows/{show}/seats", headers={HEADER: HOME}).status_code == 200
            assert monotonic() - begin < 0.5
            assert not any(one.done() for one in holds)
        finally:
            release.append("go")
        assert {one.result().status_code for one in holds} == {404}


def test_counters_are_made_in_one_transaction(client, monkeypatch):
    """Otherwise a counter could be left without an end, if the service stops in between."""
    seen = []
    real = redis.Redis.pipeline
    monkeypatch.setattr(
        redis.Redis,
        "pipeline",
        lambda self, transaction=True: seen.append(transaction) or real(self, transaction),
    )
    hold(client, 1, "buyer", buyer_tokens(1))
    assert seen == [True]
