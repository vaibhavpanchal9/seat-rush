"""Reading: the coming evenings, one evening, and its seats. No answer names a buyer or a hold."""

import gzip
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AfterValidator, BaseModel, TypeAdapter
from sqlalchemy import RowMapping, Select, case, func, select

from app.copies import Copies
from app.db import engine, for_request
from app.errors import Problem
from app.limits import reading
from app.tables import RUSH, seats, shows

router = APIRouter(prefix="/shows", dependencies=[Depends(reading)])

INDIA = ZoneInfo("Asia/Kolkata")
IndiaTime = Annotated[datetime, AfterValidator(lambda moment: moment.astimezone(INDIA))]


class Show(BaseModel):
    id: int
    title: str
    starts_at: IndiaTime
    free_seats: int


class Seat(BaseModel):
    id: int
    row: str
    number: int
    state: Literal["free", "held", "booked"]


# A hold ends by the clock of Postgres. So the state is worked out anew at every reading.
state = case(
    (seats.c.booked, "booked"),
    (seats.c.held_until > func.now(), "held"),
    else_="free",
)
free_seats = (
    select(func.count())
    .where(seats.c.show_id == shows.c.id, state == "free")
    .scalar_subquery()
    .label("free_seats")
)
all_shows = select(shows.c.id, shows.c.title, shows.c.starts_at, free_seats)


def rows_of_show(show_id: int, query: Select) -> Sequence[RowMapping]:
    """What the query finds for this show. An unknown show answers 404."""
    rows = []
    if abs(show_id) < 2**63:  # Postgres stores no larger id, and would answer with an error
        with for_request(engine) as connection:
            rows = connection.execute(query).mappings().all()
    if not rows:
        raise Problem("no_such_show")
    return rows


@router.get("")
def coming_evenings() -> list[Show]:
    """The next 14 evenings of the small hall that have not begun."""
    query = (
        all_shows.where(shows.c.hall == "small", shows.c.starts_at > func.now())
        .order_by(shows.c.starts_at)
        .limit(14)
    )
    with for_request(engine) as connection:
        return [Show(**row) for row in connection.execute(query).mappings()]


@router.get("/{show_id}")
def one_show(show_id: int) -> Show:
    """One show, also when it has begun."""
    [row] = rows_of_show(show_id, all_shows.where(shows.c.id == show_id, shows.c.hall != RUSH))
    return Show(**row)


def seats_of_show(show_id: int) -> list[Seat]:
    """Every seat of one show, in the order of the hall."""
    this_show = select(shows.c.id).where(shows.c.id == show_id, shows.c.hall != RUSH)
    query = (
        select(seats.c.id, seats.c.row_name.label("row"), seats.c.number, state.label("state"))
        .where(seats.c.show_id == this_show.scalar_subquery())
        .order_by(seats.c.row_name, seats.c.number)
    )
    return [Seat(**row) for row in rows_of_show(show_id, query)]


all_seats = TypeAdapter(list[Seat])


def packed_map(show_id: int) -> bytes:
    """The finished answer: JSON, compressed with the same strength as in app/main.py."""
    return gzip.compress(all_seats.dump_json(seats_of_show(show_id)), compresslevel=6)


copies = Copies(packed_map)


@router.get("/{show_id}/seats", response_model=list[Seat])
def seat_map(show_id: int, request: Request) -> Response:
    """Every seat of one show, in the order of the hall. It can be a second old."""
    packed, word = copies.get(show_id)
    headers = {"X-Seat-Map": word}
    if "gzip" in request.headers.get("Accept-Encoding", ""):
        headers |= {"Content-Encoding": "gzip", "Vary": "Accept-Encoding"}
    else:
        packed = gzip.decompress(packed)
    return Response(packed, media_type="application/json", headers=headers)
