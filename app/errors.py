"""Every error has one shape, and all code words stand here.

    {"detail": "This seat is taken.", "code": "seat_taken", "request": "0f3a..."}

"detail" is a sentence for people and may change. "code" is a fixed word for the page. "request" is
the number of the request, which is also in the log. An answer 422 to a wrong input also has
"fields". It says what is wrong and where, and never repeats what was sent. "seats_taken" also has
"seat_ids": the seats of the order that are taken.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as NoFreeConnection
from starlette.exceptions import HTTPException

ERRORS = {
    "not_logged_in": (401, "Please log in."),
    "wrong_login": (401, "Name or password is wrong."),
    "name_taken": (409, "This name is taken."),
    "too_many_logins": (503, "Too many people are logging in. Try again in a moment."),
    "no_such_show": (404, "There is no such show."),
    "no_such_seat": (404, "There is no such seat."),
    "no_such_hold": (404, "There is no such hold."),
    "seat_taken": (409, "This seat is taken."),
    "no_such_order": (404, "There is no such order."),
    "seats_taken": (409, "Some of these seats are taken, so none is held."),
    "different_evenings": (422, "All seats of an order must be of one evening."),
    "order_used": (409, "This number belongs to another order."),
    "order_ended": (410, "This order has ended."),
    "already_paid": (409, "This order is booked already."),
    "show_has_begun": (410, "This evening has begun. Its seats are no longer for sale."),
    "hold_ended": (410, "This hold has ended."),
    "already_booked": (409, "You have already booked this seat with this hold."),
    "booking_is_final": (409, "You have booked this, and a booking is final."),
    "wrong_key": (400, "Send a header Idempotency-Key with 1 to 100 characters."),
    "key_used": (422, "This Idempotency-Key was used for another hold or order."),
    "payment_refused": (402, "The payment was refused. Try again with a new Idempotency-Key."),
    "too_many_requests": (429, "Too many requests. Try again in {seconds} seconds."),
    "rush_is_running": (429, "A rush is already running. Try again in {seconds} seconds."),
    "rush_needs_a_pause": (429, "The last rush has just ended. Try again in {seconds} seconds."),
    "rush_seat_is_held": (
        409,
        "The last rush was cut off, and its seat is still held. Try again in {seconds} seconds.",
    ),
    "no_rush": (503, "The rush is not possible right now."),
    "wrong_input": (422, "Something in this request is missing or wrong."),
    "wrong_request": (400, "This request cannot be read."),
    "unknown_address": (404, "There is nothing at this address."),
    "wrong_method": (405, "This address does not answer this kind of request."),
    "database_down": (503, "The service cannot reach its data right now. Try again in a moment."),
    "unexpected": (500, "Something went wrong here. It is not your fault."),
}
# The errors that FastAPI raises by itself.
BY_STATUS = {404: "unknown_address", 405: "wrong_method"}


class Problem(HTTPException):
    """Raise it with one of the code words."""

    def __init__(self, code: str, headers: dict[str, str] | None = None, more=None, **values):
        status, detail = ERRORS[code]
        super().__init__(status, detail.format(**values), headers)
        self.code = code
        self.more = more or {}  # more fields for the answer


def answer(request: Request, problem: Problem, **more) -> JSONResponse:
    body = {
        "detail": problem.detail,
        "code": problem.code,
        "request": request.scope.get("request_number"),
    }
    return JSONResponse(
        body | problem.more | more, status_code=problem.status_code, headers=problem.headers
    )


# All of these are "async def", so they need no thread. When Postgres hangs, none may be free.


async def known(request: Request, error: HTTPException) -> JSONResponse:
    if not isinstance(error, Problem):
        error = Problem(BY_STATUS.get(error.status_code, "wrong_request"), error.headers)
    return answer(request, error)


async def wrong_input(request: Request, error: RequestValidationError) -> JSONResponse:
    # Only the place and the kind of the mistake. The messages of pydantic can repeat a character of
    # what was sent, and FastAPI's own answer repeats all of it, also a password.
    fields = []
    for found in error.errors():
        field = {
            "in": found["loc"][0],
            "field": ".".join(part for part in found["loc"][1:] if isinstance(part, str)),
            "problem": found["type"],
        }
        # If the limits read the body too, FastAPI checks it twice and finds every mistake twice.
        if field not in fields:
            fields.append(field)
    return answer(request, Problem("wrong_input"), fields=fields)


async def database_down(request: Request, error: Exception) -> JSONResponse:
    """Postgres does not answer, a statement took too long, or no connection got free."""
    request.scope["error"] = error  # for the log, app/log.py
    return answer(request, Problem("database_down", {"Retry-After": "5"}))


async def unexpected(request: Request, error: Exception) -> JSONResponse:
    return answer(request, Problem("unexpected"))


def one_shape_for_every_error(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, known)
    app.add_exception_handler(RequestValidationError, wrong_input)
    app.add_exception_handler(OperationalError, database_down)
    app.add_exception_handler(NoFreeConnection, database_down)
    app.add_exception_handler(Exception, unexpected)
