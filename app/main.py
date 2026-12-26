"""The web service. It answers GET /health and shows the evenings with their seats."""

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware

from app import shows

app = FastAPI(title="seat-rush")
# Answers of 500 bytes and more are compressed, if the client says that it accepts gzip. The host
# gives us little traffic. Strength 6 instead of 9: for the big hall it is much faster (entry 10).
app.add_middleware(GZipMiddleware, compresslevel=6)
app.include_router(shows.router)


@app.get("/health")
def health() -> dict[str, str]:
    """Say that the process runs, and nothing more. It asks neither Postgres nor Redis."""
    return {"status": "up"}
