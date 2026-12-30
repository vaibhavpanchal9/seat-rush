"""What the tests expect of an error. Every error has the same shape, see app/errors.py."""

from app.errors import ERRORS


def assert_error(answer, code, **values):
    """The whole answer, with the number of the request that is in the header too."""
    status, detail = ERRORS[code]
    assert answer.status_code == status
    assert answer.json() == {
        "detail": detail.format(**values),
        "code": code,
        "request": answer.headers["X-Request-ID"],
    }


def without_number(answer):
    """To compare two errors: everything but the number of the request."""
    headers = {name: value for name, value in answer.headers.items() if name != "x-request-id"}
    return answer.status_code, {**answer.json(), "request": None}, headers
