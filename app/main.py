"""The web service. It answers GET /health and shows the evenings with their seats."""

from fastapi import FastAPI

from app import shows

app = FastAPI(title="seat-rush")
app.include_router(shows.router)


@app.get("/health")
def health() -> dict[str, str]:
    """Say that the process runs, and nothing more. It asks neither Postgres nor Redis."""
    return {"status": "up"}
