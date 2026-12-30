"""Accounts: who gets in, who does not, and what no answer and no log line may show."""

import asyncio
import json
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from time import monotonic, sleep

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import accounts, start
from app.accounts import make_token
from app.db import engine
from app.main import app
from app.tables import buyers
from tests.database import add_buyer, add_show
from tests.errors import without_number

client = TestClient(app)
PASSWORD = "correct-horse-battery"


def sign_up(name="asha", password=PASSWORD, client=client):
    return client.post("/auth/signup", json={"name": name, "password": password})


def log_in(name="asha", password=PASSWORD, client=client):
    return client.post("/auth/login", json={"name": name, "password": password})


def me(token):
    return client.get("/me", headers={"Authorization": f"Bearer {token}"})


def test_sign_up_log_in_and_me():
    created = sign_up("Asha")
    token = log_in("aSHA").json()["access_token"]

    assert (created.status_code, created.json()) == (201, {"name": "asha"})
    assert me(token).json() == {"name": "asha"}
    end = jwt.decode(token, options={"verify_signature": False})["exp"]
    assert 3590 < end - datetime.now().timestamp() <= 3600


def test_only_a_hash_with_the_chosen_settings_is_stored():
    sign_up()

    with engine.connect() as connection:
        stored = connection.scalar(select(buyers.c.password_hash))
    assert stored.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert PASSWORD not in stored


@pytest.mark.parametrize("name", ["ab", "a" * 21, "a b c", "asha\n", "ásha", "\u212aumar", ""])
def test_name_outside_the_rule_is_refused(name):
    assert sign_up(name).status_code == 422


@pytest.mark.parametrize(("length", "status"), [(7, 422), (8, 201), (128, 201), (129, 422)])
def test_password_has_8_to_128_characters(length, status):
    assert sign_up(password="x" * length).status_code == status


def test_password_may_hold_any_whole_character():
    password = "\U0001f600 पासवर्ड"  # in JSON the first one is sent as a pair of two halves
    assert sign_up(password=password).status_code == 201
    assert log_in(password=password).status_code == 200


def test_taken_name_answers_409_and_changes_nothing():
    sign_up()

    assert sign_up("ASHA", "another-password").status_code == 409
    assert log_in().status_code == 200


def test_same_name_twice_at_the_same_moment():
    with TestClient(app) as shared, ThreadPoolExecutor(4) as threads:
        answers = list(threads.map(lambda _: sign_up(client=shared).status_code, range(4)))

    assert sorted(answers) == [201, 409, 409, 409]
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(buyers)) == 1


def test_unknown_name_and_wrong_password_look_the_same(monkeypatch):
    sign_up()
    compared = []
    real = accounts.password_fits
    monkeypatch.setattr(accounts, "password_fits", lambda *v: compared.append(v[0]) or real(*v))

    wrong, unknown = log_in(password="wrong-password"), log_in("nobody", "wrong-password")

    assert wrong.status_code == unknown.status_code == 401
    assert without_number(wrong) == without_number(unknown)
    # Both did the work of one hash, with the same settings.
    assert len(compared) == 2
    assert compared[0].split("$")[:4] == compared[1].split("$")[:4]


def signed(key=None, method="HS256", **content):
    """A token that is good, except for what the test changes."""
    good = {"sub": "1", "exp": datetime.now(UTC) + timedelta(hours=1)}
    content = {name: value for name, value in (good | content).items() if value is not None}
    return jwt.encode(content, key if key is not None else os.environ["TOKEN_KEY"], method)


def test_only_a_good_token_gets_in():
    with engine.begin() as connection:
        buyer = add_buyer(connection, "asha")

    assert me(signed(sub=str(buyer))).status_code == 200
    bad = {
        "ended": make_token(buyer, lasts=timedelta(seconds=-1)),
        "signed with another key": signed("another key that is also long enough"),
        "another method": signed(os.environ["TOKEN_KEY"] * 2, "HS512"),
        "another method, right key": signed(method="HS384"),
        "not signed at all": signed("", "none"),
        "without an end": signed(exp=None),
        "of a buyer who is not there": signed(sub="999"),
        "no token": "abc",
    }
    assert {why: me(token).status_code for why, token in bad.items()} == dict.fromkeys(bad, 401)
    assert client.get("/me").status_code == 401


@pytest.mark.parametrize("path", ["/auth/signup", "/auth/login"])
@pytest.mark.parametrize(
    "body",
    [
        json.dumps({"name": "asha", "password": "geheim"}),  # too short
        json.dumps({"name": "asha", "password": "geheim" * 30}),  # too long
        json.dumps({"name": "geheim geheim", "password": PASSWORD}),  # in the wrong field
        json.dumps({"password": "geheim-geheim"}),  # the name is missing
        json.dumps({"name": "odd9", "password": "\ud800geheim-geheim"}),  # half of a pair
        json.dumps(["geheim"]),
        '{"password": "geheim-geheim"',  # no JSON
    ],
)
def test_422_never_repeats_what_was_sent(path, body):
    answer = client.post(path, content=body, headers={"Content-Type": "application/json"})

    assert answer.status_code == 422
    assert "geheim" not in answer.text
    assert answer.json()["code"] == "wrong_input"
    assert answer.json()["fields"][0]["in"] == "body"  # it still says where


def test_no_password_and_no_token_in_any_log_line(caplog, capfd):
    caplog.set_level(logging.DEBUG)
    sign_up()
    sign_up()
    log_in(password="wrong-password")
    sign_up("x", "geheim")
    token = log_in().json()["access_token"]
    me(token)
    me(token + "x")

    lines = caplog.text + "".join(capfd.readouterr())
    assert "/auth/login" in lines  # the test client itself writes these lines, so the test can see
    for secret in (PASSWORD, "wrong-password", "geheim", token, "$argon2"):
        assert secret not in lines


def wait_until(true, seconds=5):
    """Wait, but not for ever. The checks after it then say what is wrong."""
    end = monotonic() + seconds
    while not true() and monotonic() < end:
        sleep(0.01)


def test_waiting_logins_do_not_block_the_seat_map(monkeypatch):
    with engine.begin() as connection:
        add_show(connection)
    go, count, running = threading.Event(), threading.Lock(), []

    def slow_hash(*_):
        with count:
            running.append(threading.current_thread().name)
        go.wait(10)
        return False

    monkeypatch.setattr(accounts, "password_fits", slow_hash)
    monkeypatch.setattr(accounts, "hash_turns", asyncio.Semaphore(4))
    with TestClient(app) as shared, ThreadPoolExecutor(60) as threads:
        begin = monotonic()
        # Every one with a name of its own. One name may log in only 10 times a minute.
        logins = [threads.submit(log_in, f"buyer-{n}", client=shared) for n in range(60)]
        wait_until(lambda: len(running) == 4)
        sleep(0.3)  # the other 56 are waiting now, more than there are threads

        assert shared.get("/shows").status_code == 200
        assert monotonic() - begin < 1.8  # the logins were still waiting
        wait_until(lambda: sum(login.done() for login in logins) == 56)
        go.set()
        answers = [login.result() for login in logins]

    assert len(running) == 4
    assert all(thread.startswith("hash") for thread in running)  # not a thread of FastAPI
    assert sorted(answer.status_code for answer in answers) == [401] * 4 + [503] * 56
    assert next(a for a in answers if a.status_code == 503).headers["Retry-After"] == "2"


@pytest.mark.parametrize("key", [None, "", "short"])
def test_service_does_not_start_without_a_good_key(monkeypatch, key):
    monkeypatch.delenv("TOKEN_KEY")
    if key is not None:
        monkeypatch.setenv("TOKEN_KEY", key)

    with pytest.raises(SystemExit, match="^TOKEN_KEY is missing or shorter than 32 characters"):
        start.main()


def test_no_other_page_may_read_an_answer():
    """Without this header a browser does not show our answer to a page of another address."""
    page = {"Origin": "https://example.com"}
    asked_first = client.options("/shows", headers=page | {"Access-Control-Request-Method": "GET"})
    for answer in (client.get("/shows", headers=page), asked_first):
        assert "Access-Control-Allow-Origin" not in answer.headers
