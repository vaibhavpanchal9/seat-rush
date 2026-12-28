"""Asking Redis: the real one, and one that is stopped, hangs or refuses. The service must never
wait long for it."""

import logging
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from time import monotonic

import pytest

from app.redis_client import CarefulRedis
from tests.redis_that_fails import failing_redis

IN_TIME = 1.0  # seconds. One time limit is 0.3


def nobody_listens():
    with socket.create_server(("127.0.0.1", 0)) as server:
        return f"redis://127.0.0.1:{server.getsockname()[1]}/0"


def ask(careful):
    """One question, and the seconds until the answer."""
    begin = monotonic()
    answer = careful.ask(lambda client: client.get("x"))
    return answer, monotonic() - begin


def test_redis_works(caplog):
    careful = CarefulRedis(os.environ["REDIS_URL"])
    careful.ask(lambda client: client.set("test-redis-client", "an answer", px=1000))

    assert careful.ask(lambda client: client.get("test-redis-client")) == b"an answer"
    assert caplog.messages == []


def test_redis_is_stopped(caplog):
    careful = CarefulRedis(nobody_listens())
    asked = [ask(careful) for _ in range(3)]

    assert [answer for answer, _ in asked] == [None] * 3
    assert max(seconds for _, seconds in asked) < IN_TIME
    assert caplog.messages == ["Redis failed (ConnectionError). Nobody asks it for 5 s."]


def test_redis_hangs(caplog):
    with failing_redis() as hanging:
        careful = CarefulRedis(hanging.address)
        asked = [ask(careful) for _ in range(20)]

        assert [answer for answer, _ in asked] == [None] * 20
        assert max(seconds for _, seconds in asked) < IN_TIME
        assert hanging.connections == 1  # only the first one asked, then came the pause
    assert caplog.messages == ["Redis failed (TimeoutError). Nobody asks it for 5 s."]


@pytest.mark.parametrize("refuses", [{"everything"}, {"GET"}], ids=str)
def test_redis_refuses(caplog, refuses):
    with failing_redis(refuses) as refusing:
        careful = CarefulRedis(refusing.address)
        first, seconds = ask(careful)
        asked = refusing.asked
        others = [ask(careful) for _ in range(5)]

        assert [first, *(answer for answer, _ in others)] == [None] * 6
        assert max(seconds, *(seconds for _, seconds in others)) < IN_TIME
        assert refusing.asked == asked > 0
    assert caplog.messages == ["Redis failed (ResponseError). Nobody asks it for 5 s."]


def test_many_errors_together_are_one_pause_and_one_line(caplog):
    with failing_redis() as hanging, ThreadPoolExecutor(50) as threads:
        careful = CarefulRedis(hanging.address)
        begin = monotonic()
        asked = list(threads.map(lambda _: ask(careful), range(50)))

        assert monotonic() - begin < 2 * IN_TIME
        assert {answer for answer, _ in asked} == {None}
    assert len(caplog.messages) == 1


def test_after_the_pause_redis_is_asked_again(monkeypatch, caplog):
    careful = CarefulRedis(nobody_listens())
    assert careful.ask(lambda client: client.get("x")) is None
    assert careful.ask(lambda client: 1 / 0) is None  # not even called

    careful.pause_until = monotonic()  # five seconds later
    assert careful.ask(lambda client: "an answer") == "an answer"
    assert [record.levelno for record in caplog.records] == [logging.WARNING]
