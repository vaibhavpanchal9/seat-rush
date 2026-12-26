"""The web service. So far it answers GET /health."""

from fastapi import FastAPI

app = FastAPI(title="seat-rush")


@app.get("/health")
def health() -> dict[str, str]:
    """Say that the process runs, and nothing more. It asks neither Postgres nor Redis."""
    return {"status": "up"}
