"""Every request gets a number. It is in the answer as X-Request-ID, and in every error."""

import secrets

from starlette.datastructures import MutableHeaders


class EveryRequest:
    """It stands around the whole app. A plain ASGI class: the decorator @app.middleware("http")
    was much slower in a trial (entry 40 of the log)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":  # the start and the end of the service
            await self.app(scope, receive, send)
            return
        # A number that a visitor sends is not taken. It could be anything, also a password.
        number = scope["request_number"] = secrets.token_hex(8)

        async def send_with_number(message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["X-Request-ID"] = number
            await send(message)

        await self.app(scope, receive, send_with_number)
