"""The start of the service: one process that does three things, one after the other.

It brings the tables up to date, it adds the missing evenings, and then it answers requests. It is
one process and not three, because the free server has only a tenth of a processor. Starting Python
three times would take much longer there.
"""

import os
import sys
from copy import deepcopy
from time import monotonic, sleep

import uvicorn
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from app.accounts import token_key_is_good
from app.db import engine, upgrade_tables
from app.main import app
from app.seed import seed_small_hall


def wait_for_database(engine: Engine, tries: int = 10, pause: float = 2) -> None:
    """Postgres may still be waking up. After the last try the service ends, with a clear line."""
    for number in range(tries):
        if number > 0:
            sleep(pause)
        try:
            with engine.connect():
                return
        except OperationalError as error:
            reason = " ".join(str(error.orig).split())
    sys.exit(f"The database did not answer after {tries} tries, so the service ends. {reason}")


def main() -> None:
    if not token_key_is_good():
        sys.exit("TOKEN_KEY is missing or shorter than 32 characters, so the service ends.")
    begin = monotonic()
    wait_for_database(engine)
    upgrade_tables()
    new_seats = seed_small_hall(engine)
    seconds = monotonic() - begin
    print(f"Tables and evenings ready after {seconds:.1f} s. New seats: {new_seats}", flush=True)
    # The host says in PORT where to listen. Without it, or if it is empty, the port is 8000.
    port = int(os.environ.get("PORT") or 8000)
    # By itself uvicorn can take a visitor's address from X-Forwarded-For. Here only app/limits.py
    # finds the address. And the line that uvicorn writes for each request leaves it out.
    without_address = deepcopy(uvicorn.config.LOGGING_CONFIG)
    without_address["formatters"]["access"]["fmt"] = (
        '%(levelprefix)s "%(request_line)s" %(status_code)s'
    )
    uvicorn.run(app, host="0.0.0.0", port=port, proxy_headers=False, log_config=without_address)


if __name__ == "__main__":
    main()
