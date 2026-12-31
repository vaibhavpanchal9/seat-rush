"""The shape of every error, the time limits for Postgres, and the names of the settings."""

import gzip
import importlib
import pkgutil
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text

import app as package
from app import booking, db, shows
from app.accounts import make_token
from app.db import engine, for_request
from app.errors import ERRORS
from app.main import app
from app.tables import holds, seats
from tests.database import add_buyer, add_show
from tests.errors import assert_error

client = TestClient(app, raise_server_exceptions=False)
CODE = {path.name: path.read_text() for path in Path("app").glob("*.py")}


@pytest.fixture
def world():
    with engine.begin() as connection:
        _, [seat] = add_show(connection)
        buyer = add_buyer(connection, "asha")
    return seat, {"Authorization": f"Bearer {make_token(buyer)}"}


# --- The shape ------------------------------------------------------------------------------------


def test_every_code_word_is_used_and_no_other():
    code = "".join(CODE.values())
    used = set(re.findall(r'Problem\(\s*"(\w+)"', code)) | {"unknown_address", "wrong_method"}
    used |= set(re.findall(r'"(wrong_request)"', code))
    assert used == set(ERRORS)
    others = {name for name, text in CODE.items() if "HTTPException(" in text}
    assert others == set()


def test_no_error_is_made_once_for_all():
    """Python hangs the places of every raise onto the object. Only Starlette takes them off again,
    and we do not want to depend on that."""
    modules = [
        importlib.import_module(f"app.{m.name}") for m in pkgutil.iter_modules(package.__path__)
    ]
    shared = [
        f"{module.__name__}.{name}"
        for module in modules
        for name, value in vars(module).items()
        if isinstance(value, BaseException)
    ]
    assert len(modules) > 10
    assert shared == []


def test_errors_of_the_framework_have_the_shape_too():
    assert_error(client.get("/nothing/here"), "unknown_address")
    wrong_method = client.put("/shows")
    assert_error(wrong_method, "wrong_method")
    assert wrong_method.headers["Allow"] == "GET"
    headers = {"Content-Type": "application/json"}
    not_utf8 = client.post("/auth/login", content=b"\xff", headers=headers)
    assert_error(not_utf8, "wrong_request")


def test_422_says_which_fields_are_wrong():
    answer = client.post("/auth/signup", json={"name": "a!", "password": "short"})

    assert answer.status_code == 422
    assert answer.json() == {
        "detail": ERRORS["wrong_input"][1],
        "code": "wrong_input",
        "request": answer.headers["X-Request-ID"],
        "fields": [
            {"in": "body", "field": "name", "problem": "string_pattern_mismatch"},
            {"in": "body", "field": "password", "problem": "too_short"},
        ],
    }


def test_422_names_every_mistake_once():
    """The limit for logging in reads the body too, so FastAPI checks it twice."""
    answer = client.post("/auth/login", json={"name": "a!"})

    assert answer.json()["fields"] == [
        {"in": "body", "field": "name", "problem": "string_pattern_mismatch"},
        {"in": "body", "field": "password", "problem": "missing"},
    ]


def test_422_does_not_repeat_a_part_of_the_address(world):
    """The message of pydantic would name the first wrong character."""
    answer = client.delete("/holds/~geheim~", headers=world[1])
    assert answer.json()["fields"] == [
        {"in": "path", "field": "hold_id", "problem": "uuid_parsing"}
    ]
    assert "~" not in answer.text


def test_an_unexpected_error_has_the_shape_and_no_text(world, monkeypatch):
    def broken(*_):
        raise RuntimeError("geheim")

    monkeypatch.setattr(booking, "hold_seat", broken)
    answer = client.post(f"/seats/{world[0]}/hold", headers=world[1])
    assert_error(answer, "unexpected")


# --- Postgres is slow or away ---------------------------------------------------------------------


def test_a_statement_that_takes_too_long(world, monkeypatch):
    seat, headers = world
    monkeypatch.setattr(db, "STATEMENT_SECONDS", 0.3)
    with ThreadPoolExecutor(1) as threads, engine.begin() as other:
        other.execute(select(seats).where(seats.c.id == seat).with_for_update())
        begin = monotonic()
        asked = threads.submit(client.post, f"/seats/{seat}/hold", headers=headers)
        answer = asked.result(timeout=2)  # without a time limit it would wait for ever
        assert monotonic() - begin >= 0.3
    assert_error(answer, "database_down")
    assert answer.headers["Retry-After"] == "5"
    with engine.connect() as connection:
        assert connection.execute(select(holds)).all() == []
    assert client.post(f"/seats/{seat}/hold", headers=headers).status_code == 201


def test_no_connection_gets_free(monkeypatch):
    one = create_engine(engine.url, pool_size=1, max_overflow=0, pool_timeout=0.2)
    monkeypatch.setattr(shows, "engine", one)
    with one.connect():
        answer = client.get("/shows")
    assert_error(answer, "database_down")
    assert client.get("/shows").status_code == 200
    one.dispose()


def test_postgres_cannot_be_reached(monkeypatch):
    monkeypatch.setattr(shows, "engine", create_engine("postgresql://nobody@127.0.0.1:1/nothing"))
    answer = client.get("/shows")
    assert_error(answer, "database_down")
    assert answer.headers["Retry-After"] == "5"


def test_the_time_limits_are_only_for_requests():
    limit = text("SHOW statement_timeout")
    one = create_engine(engine.url, pool_size=1)
    with for_request(one) as connection:
        assert connection.scalar(limit) == "5s"
    with one.connect() as connection:  # the same connection, and the limit is gone
        assert connection.scalar(limit) == "0"
    one.dispose()
    assert engine.pool._timeout == 5


def test_every_request_has_the_limit():
    """Only the start, the table steps and the checking script use the engine without it."""
    direct = re.compile(r"engine\.(connect|begin)\(")
    assert {name for name, text in CODE.items() if direct.search(text)} == {
        "check.py",
        "db.py",  # for_request itself
        "seed.py",
        "start.py",
    }


def test_a_cut_way_is_noticed():
    with engine.connect() as connection:
        settings = connection.connection.dbapi_connection.info.get_parameters()
    expected = {"keepalives_idle": "5", "keepalives_interval": "5", "tcp_user_timeout": "10000"}
    assert expected.items() <= settings.items()


def test_health_answers_when_all_threads_wait(monkeypatch):
    """45 requests wait, and there are 40 threads. The host asks /health, and restarts the service
    if it does not answer."""
    release = threading.Event()
    monkeypatch.setattr(shows.copies, "make", lambda _: release.wait(5) and gzip.compress(b"[]"))
    with TestClient(app) as shared, ThreadPoolExecutor(45) as threads:
        asked = [threads.submit(shared.get, f"/shows/{number}/seats") for number in range(45)]
        sleep(0.5)
        begin = monotonic()
        try:
            assert shared.get("/health").status_code == 200
            assert monotonic() - begin < 0.5
            assert not any(one.done() for one in asked)
        finally:
            release.set()


# --- The settings ---------------------------------------------------------------------------------


def test_the_example_names_every_setting_and_no_value():
    in_code = set(re.findall(r'environ(?:\.get\(|\[)\s*"(\w+)"', "".join(CODE.values())))
    lines = Path(".env.example").read_text().splitlines()
    names = [line for line in lines if line and not line.startswith("#")]
    assert sorted(names) == sorted(f"{name}=" for name in in_code)
    for name in names:
        assert lines[lines.index(name) - 1].startswith("# ")
