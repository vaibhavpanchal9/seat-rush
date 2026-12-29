"""The web service. It puts the parts together and answers GET /health.

The accounts are in accounts.py, the evenings in shows.py, holding and confirming in booking.py,
the limits in limits.py, and GET /ready in ready.py.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app import accounts, booking, ready, shows

app = FastAPI(title="seat-rush")
# Answers of 500 bytes and more are compressed, if the client says that it accepts gzip. The host
# gives us little traffic. Strength 6 instead of 9: for the big hall it is much faster (entry 10).
app.add_middleware(GZipMiddleware, compresslevel=6)
app.include_router(accounts.router)
app.include_router(shows.router)
app.include_router(booking.router)
app.include_router(ready.router)


@app.exception_handler(RequestValidationError)
def wrong_request(request: Request, error: RequestValidationError) -> JSONResponse:
    """Say what is wrong and where. FastAPI's own answer repeats what was sent, also a password."""
    detail = [{key: found[key] for key in ("type", "loc", "msg")} for found in error.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


@app.get("/health")
def health() -> dict[str, str]:
    """Say that the process runs, and nothing more. It asks neither Postgres nor Redis."""
    return {"status": "up"}
