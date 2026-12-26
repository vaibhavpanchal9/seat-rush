"""The start: it waits for the database, but not for ever."""

from contextlib import nullcontext

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from app.start import wait_for_database


class WakesUpLate:
    """Stands for a database that answers at the third try."""

    tries = 0

    def connect(self):
        self.tries += 1
        if self.tries < 3:
            raise OperationalError("", None, Exception("still asleep"))
        return nullcontext()


def test_start_tries_again():
    database = WakesUpLate()

    wait_for_database(database, tries=5, pause=0)

    assert database.tries == 3


def test_start_ends_with_a_clear_line_if_no_database_answers():
    nobody = create_engine("postgresql://seatrush:top-secret@127.0.0.1:1/seatrush")

    with pytest.raises(SystemExit) as end:
        wait_for_database(nobody, tries=2, pause=0)

    line = str(end.value)
    assert line.startswith("The database did not answer after 2 tries, so the service ends.")
    assert "Connection refused" in line
    assert "top-secret" not in line
