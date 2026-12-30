"""GET /metrics: how many requests there were, and how long they took, since the service started.

For each method, pattern and status. A hold that was won is 201 at /seats/{seat_id}/hold, a lost one
is 409, and 429 is a refusal by the limits. The text has the form that Prometheus reads.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from app.limits import reading

router = APIRouter()
requests: dict[tuple[str, str, int], tuple[int, float]] = {}  # how many, and all their seconds


def count(method: str, pattern: str, status: int, seconds: float) -> None:
    """Only app/log.py calls this, in the event loop. So it needs no lock."""
    many, all_seconds = requests.get((method, pattern, status), (0, 0.0))
    requests[(method, pattern, status)] = (many + 1, all_seconds + seconds)


@router.get("/metrics", dependencies=[Depends(reading)], response_class=PlainTextResponse)
async def metrics() -> str:
    counts, times = ["# TYPE requests_total counter"], ["# TYPE request_seconds_total counter"]
    for (method, pattern, status), (many, seconds) in sorted(requests.items()):
        labels = f'{{method="{method}",pattern="{pattern}",status="{status}"}}'
        counts.append(f"requests_total{labels} {many}")
        times.append(f"request_seconds_total{labels} {seconds:.3f}")
    return "\n".join([*counts, *times]) + "\n"
