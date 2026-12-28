"""Asking Redis, so that a Redis that is down never holds the service up. Entry 28 of the log.

The Python package can try again and again by itself, for seconds. Here every question has a time
limit and is asked once. After any error nobody asks Redis for five seconds. The service goes on
without it.

So far nothing in the service asks Redis. The limits (task 4.7) will.
"""

import logging
import os
from collections.abc import Callable
from threading import Lock
from time import monotonic

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

log = logging.getLogger(__name__)
PAUSE = 5  # seconds

# The time limits in seconds: for opening a connection, and for one answer. The live server has a
# tenth of a processor and may need longer ones than a laptop.
CONNECT_SECONDS = float(os.environ.get("REDIS_CONNECT_SECONDS") or 0.3)
ANSWER_SECONDS = float(os.environ.get("REDIS_ANSWER_SECONDS") or 0.3)


class CarefulRedis:
    def __init__(self, address: str):
        self.client = redis.Redis.from_url(
            address,
            socket_connect_timeout=CONNECT_SECONDS,
            socket_timeout=ANSWER_SECONDS,
            # No second try. In version 8.2.1 a client made by from_url() has none anyway, but one
            # made by Redis(host=...) has. We do not want to depend on that.
            retry=Retry(NoBackoff(), 0),
        )
        self.pause_until = 0.0
        self.lock = Lock()

    def ask[T](self, question: Callable[[redis.Redis], T]) -> T | None:
        """The answer of Redis. None: it has no answer, or it is not asked now."""
        if monotonic() < self.pause_until:
            return None
        try:
            return question(self.client)
        except (redis.RedisError, OSError) as error:  # also a refusal: the free limit is used up
            self.begin_pause(error)
            return None

    def begin_pause(self, error: Exception) -> None:
        with self.lock:
            if monotonic() < self.pause_until:
                return  # many have failed together, and one line is enough
            self.pause_until = monotonic() + PAUSE
        # Only the kind of error. Its text could contain the address.
        log.warning("Redis failed (%s). Nobody asks it for %s s.", type(error).__name__, PAUSE)
