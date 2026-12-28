"""A copy of the finished seat map, so that not every visitor has it made anew.

Making the map is the slow part: thousands of rows become JSON and are compressed. The copy is the
finished, compressed answer. It lives for one second. Holding and confirming do not touch it,
because Postgres decides about a seat and never the map. Entry 28 of the log has the reasons.
"""

from collections.abc import Callable
from concurrent.futures import Future
from threading import Lock
from time import monotonic
from typing import Protocol

from app.redis_client import CarefulRedis

LIFE = 1.0  # seconds, from the moment when the map is finished


class Place(Protocol):
    """Where the copies lie."""

    def get(self, show_id: int) -> bytes | None: ...
    def put(self, show_id: int, packed: bytes) -> None: ...


class InMemory:
    """In the memory of the service. Only shows that exist get here, so it stays small."""

    def __init__(self):
        self.copies: dict[int, tuple[float, bytes]] = {}

    def get(self, show_id: int) -> bytes | None:
        end, packed = self.copies.get(show_id, (0, None))
        return packed if monotonic() < end else None

    def put(self, show_id: int, packed: bytes) -> None:
        self.copies[show_id] = (monotonic() + LIFE, packed)


class InRedis:
    """In Redis, which throws them away itself. Without Redis there are simply no copies."""

    def __init__(self, address: str):
        self.redis = CarefulRedis(address)

    def get(self, show_id: int) -> bytes | None:
        return self.redis.ask(lambda client: client.get(f"seat-map:{show_id}"))

    def put(self, show_id: int, packed: bytes) -> None:
        life = int(LIFE * 1000)
        self.redis.ask(lambda client: client.set(f"seat-map:{show_id}", packed, px=life))


class Copies:
    def __init__(self, place: Place, make: Callable[[int], bytes]):
        self.place = place
        self.make = make
        self.lock = Lock()
        self.being_made: dict[int, Future[bytes]] = {}

    def get(self, show_id: int) -> tuple[bytes, str]:
        """The compressed map, and the word "copy" or "new"."""
        packed = self.place.get(show_id)
        if packed is not None:
            return packed, "copy"

        # Only one request makes a new map. The others wait for it and take the same one.
        with self.lock:
            running = self.being_made.get(show_id)
            if running is None:
                mine = self.being_made[show_id] = Future()
        if running is not None:
            return running.result(), "copy"

        try:
            # Somebody may have finished between the first look and now.
            packed, word = self.place.get(show_id), "copy"
            if packed is None:
                packed, word = self.make(show_id), "new"
                self.place.put(show_id, packed)
            mine.set_result(packed)
            return packed, word
        except BaseException as error:  # an unknown show too: those who wait get the same answer
            mine.set_exception(error)
            raise
        finally:
            with self.lock:
                del self.being_made[show_id]
