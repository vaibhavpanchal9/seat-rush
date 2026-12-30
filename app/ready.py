"""GET /ready: do Postgres and Redis answer? The service itself goes on without Redis, so without
this nobody would notice that it is down.

The host asks /health and not this one. Otherwise it would restart the service for an outage that a
restart cannot repair.
"""

import asyncio
from time import monotonic

from fastapi import APIRouter, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.db import engine, for_request
from app.limits import limits

router = APIRouter()
KEPT = 10  # seconds. So nobody can use up the free commands of Redis with this address


def postgres_answers() -> bool:
    try:
        with for_request(engine) as connection:
            return connection.scalar(select(1)) == 1
    except SQLAlchemyError:
        return False


async def redis_answers() -> bool:
    if limits.redis is None:
        return False
    loop = asyncio.get_running_loop()
    # In the five seconds after an error Redis is not asked, and that is a "no" too.
    return bool(
        await loop.run_in_executor(limits.threads, limits.redis.ask, lambda client: client.ping())
    )


class Ready:
    def __init__(self):
        self.answer: dict[str, bool] = {}
        self.until = 0.0
        self.looking: asyncio.Task | None = None

    async def look(self) -> None:
        try:
            self.answer = {
                "postgres": await run_in_threadpool(postgres_answers),
                "redis": await redis_answers(),
            }
            self.until = monotonic() + KEPT
        finally:
            self.looking = None

    async def get(self) -> dict[str, bool]:
        """Only one looks at a time. The others wait for the same answer, without a thread."""
        if monotonic() >= self.until:
            if self.looking is None:
                self.looking = asyncio.create_task(self.look())
            await asyncio.shield(self.looking)
        return self.answer


state = Ready()


@router.get("/ready")
async def ready(response: Response) -> dict[str, bool]:
    """200 if both answer, and 503 if one does not. The answer can be 10 seconds old."""
    answer = await state.get()
    if not all(answer.values()):
        response.status_code = 503
    return answer
