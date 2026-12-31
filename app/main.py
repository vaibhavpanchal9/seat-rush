"""The web service. It puts the parts together and answers GET /health.

Every part has a file of its own: accounts.py, shows.py for the evenings, booking.py for holding,
confirming and letting go of one seat, orders.py for the same with several seats at once,
bookings.py for my bookings, rush.py, limits.py, ready.py for GET /ready, log.py for the lines in
the log, metrics.py for GET /metrics, errors.py for the shape of every error, and pages.py for the
pages that may read the answers.
"""

import os

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware

from app import accounts, booking, bookings, metrics, orders, ready, rush, shows
from app.errors import one_shape_for_every_error
from app.log import EveryRequest
from app.pages import readable_by_our_page

api = FastAPI(title="seat-rush")
# Answers of 500 bytes and more are compressed, if the client says that it accepts gzip. The host
# gives us little traffic. Strength 6 instead of 9: for the big hall it is much faster (entry 10).
api.add_middleware(GZipMiddleware, compresslevel=6)
api.include_router(accounts.router)
api.include_router(shows.router)
api.include_router(booking.router)
api.include_router(orders.router)
api.include_router(bookings.router)
api.include_router(rush.router)
api.include_router(ready.router)
api.include_router(metrics.router)
one_shape_for_every_error(api)

COMMIT = os.environ.get("RENDER_GIT_COMMIT", "")[:7] or "unknown"  # Render sets it


@api.get("/health")
async def health() -> dict[str, str]:
    """Say that the process runs, and which commit. It asks neither Postgres nor Redis.

    "async def", so it needs no thread. When Postgres hangs, all threads may be waiting for it. If
    this did not answer then, the host would restart the service, and that would not help.
    """
    return {"status": "up", "commit": COMMIT}


# Around everything, also around the errors.
app = EveryRequest(readable_by_our_page(api))
