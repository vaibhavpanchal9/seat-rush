"""Set the tables back before a load run, so that every run begins with the same rows.

All tables are emptied. Then come the big hall (show 1, seats 1 to 5000), the evenings of the small
hall, and 200 buyers. It works only with the test database in Docker.
"""

from sqlalchemy import Engine, insert, select, text

from app.accounts import hasher
from app.db import engine, upgrade_tables
from app.seed import seed_big_hall, seed_small_hall
from app.tables import buyers, seats, shows
from tests.database import empty_tables

# The whole address, like in app/seed.py. The database "seatrush" is not on the list: somebody may
# be trying something there.
ONLY = "postgresql://seatrush@postgres:5432/seatrush_test"
BUYERS = 200
PASSWORD = "only-for-the-load-runs"  # load/common.js has the same one


def reset(engine: Engine) -> None:
    if str(engine.url) != ONLY:
        raise SystemExit("Only the test database in Docker is set back. This is another one.")
    upgrade_tables()
    empty_tables(engine)
    seed_big_hall(engine)
    seed_small_hall(engine)
    one_hash = hasher.hash(PASSWORD)  # the same for all, because 200 hashes would take long
    rows = [{"name": f"buyer-{n}", "password_hash": one_hash} for n in range(1, BUYERS + 1)]
    with engine.begin() as connection:
        connection.execute(insert(buyers), rows)
        # The scripts in load/ use these ids.
        hall = select(shows.c.hall).where(shows.c.id == 1)
        big = connection.scalars(select(seats.c.id).where(seats.c.show_id == 1)).all()
        assert connection.scalar(hall) == "big"
        assert sorted(big) == list(range(1, 5001))
    # Clean up what the last run has left, and write everything to the disk now. Otherwise Postgres
    # does it at some moment in the middle of the run.
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("VACUUM ANALYZE"))
        connection.execute(text("CHECKPOINT"))


if __name__ == "__main__":
    reset(engine)
