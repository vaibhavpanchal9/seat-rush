"""One line of JSON for every request, and the number that every request gets.

The number is in the answer as X-Request-ID, and in every error. The line has the pattern of the
address, like /shows/{show_id}, and never the address itself: people write secrets behind a question
mark. No line has a name, a password, a token or an internet address. Entry 40 of the log.
"""

import json
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from traceback import walk_tb

from starlette.datastructures import MutableHeaders

from app.metrics import count

HERE = Path(__file__).parent
# A visitor can send any word as the method.
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}


def kind_of(error: Exception) -> str:
    """Only what kind of error it is. The text of a database error can show a whole row, with the
    hash of a password."""
    inside = getattr(error, "orig", None)  # SQLAlchemy wraps the errors of the driver
    return type(error).__name__ + (f" ({type(inside).__name__})" if inside else "")


def places_of(error: Exception) -> list[str]:
    """Where in our own code it happened, the last place at the end."""
    return [
        f"{path.name}:{line} {frame.f_code.co_name}"
        for frame, line in walk_tb(error.__traceback__)
        if (path := Path(frame.f_code.co_filename)).parent == HERE and path.name != "log.py"
    ]


class EveryRequest:
    """It stands around the whole app. A plain ASGI class, because with @app.middleware("http")
    browsing lost about a quarter of its speed in a trial."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":  # the start and the end of the service
            await self.app(scope, receive, send)
            return
        begin, status = perf_counter(), 0  # 0: there was no answer
        # A number that a visitor sends is not taken. It could be anything, also a password.
        number = scope["request_number"] = secrets.token_hex(8)

        async def send_with_number(message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = number
            await send(message)

        more = {}
        try:
            await self.app(scope, receive, send_with_number)
        except Exception as error:
            # The buyer already has their 500. It ends here, because uvicorn would write its text.
            more = {"error": kind_of(error), "at": places_of(error)}
        else:
            if "error" in scope:  # Postgres did not answer, see app/errors.py
                more = {"error": kind_of(scope["error"])}

        seconds = perf_counter() - begin
        method = scope["method"] if scope["method"] in METHODS else "other"
        pattern = getattr(scope.get("route"), "path", "unknown")
        count(method, pattern, status, seconds)
        if pattern == "/health" and status == 200:
            return  # the host asks every few seconds
        line = {
            "time": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%S.%f}"[:-3] + "Z",
            "request": number,
            "method": method,
            "pattern": pattern,
            "status": status,
            "ms": round(seconds * 1000, 1),
        }
        sys.stdout.write(json.dumps(line | more) + "\n")
        sys.stdout.flush()
