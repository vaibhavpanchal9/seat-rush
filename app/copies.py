"""A copy of the finished seat map, so that not every visitor has it made anew.

Making the map is the slow part: thousands of rows become JSON and are compressed. The copy is the
finished, compressed answer. It lies in the memory of the service and lives for one second. Holding
and confirming do not touch it, because Postgres decides about a seat and never the map. The reasons
are in the entries 28 and 29 of the log.
"""

from collections.abc import Callable
from concurrent.futures import Future
from threading import Lock
from time import monotonic

LIFE = 1.0  # seconds, from the moment when the map is finished


class Copies:
    def __init__(self, make: Callable[[int], bytes]):
        self.make = make
        # For every show the end of the copy, and the copy. An unknown show never gets here, so
        # there is at most one small entry for each evening.
        self.finished: dict[int, tuple[float, bytes]] = {}
        self.being_made: dict[int, Future[bytes]] = {}
        self.lock = Lock()

    def look(self, show_id: int) -> bytes | None:
        """The copy, if it is not older than a second."""
        end, packed = self.finished.get(show_id, (0, None))
        return packed if monotonic() < end else None

    def get(self, show_id: int) -> tuple[bytes, str]:
        """The compressed map, and the word "copy" or "new"."""
        packed = self.look(show_id)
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
            packed, word = self.look(show_id), "copy"
            if packed is None:
                packed, word = self.make(show_id), "new"
                self.finished[show_id] = (monotonic() + LIFE, packed)
            mine.set_result(packed)
            return packed, word
        except BaseException as error:  # an unknown show too: those who wait get the same answer
            mine.set_exception(error)
            raise
        finally:
            with self.lock:
                del self.being_made[show_id]
