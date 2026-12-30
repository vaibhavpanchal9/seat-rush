"""How Postgres runs the statements that matter: EXPLAIN ANALYZE on the tables of a load run.

    docker compose run --rm race python -m load.explain > results/explain.txt

It calls the functions of the service, takes the statements that they send, and lets Postgres
explain exactly these. Every statement runs twice before, so its rows are already in the memory.
"""

import os
from datetime import UTC, datetime

from sqlalchemy import Connection, event, text

from app.booking import hold_seat, own_hold, why_not
from app.db import engine
from app.shows import coming_evenings, seats_of_show
from load.reset import reset

HELD = 720


def statements_of(function) -> list[tuple]:
    """The statements that this function sends, each with its values."""
    sent = []

    def listen(connection, cursor, statement, values, context, many):
        if not statement.startswith("SET LOCAL"):  # the time limit. It cannot be explained
            sent.append((statement, values))

    event.listen(engine, "before_cursor_execute", listen)
    try:
        function()
    finally:
        event.remove(engine, "before_cursor_execute", listen)
    return sent


def explain(connection: Connection, statement: str, values: dict) -> list[str]:
    question = f"EXPLAIN (ANALYZE, BUFFERS) {statement}"
    for _ in range(3):
        with connection.begin_nested() as undo:  # the hold really runs, so it is taken back
            lines = connection.exec_driver_sql(question, values).scalars().all()
            undo.rollback()
    return lines


def in_transaction(function, *values):
    """Run it, and take it back."""

    def run():
        with engine.connect() as connection:
            function(connection, *values)

    return run


def main() -> None:
    reset(engine)
    # As many holds as after the sale, and of many buyers. In an almost empty table, or if all were
    # of one buyer, Postgres would choose another way.
    for seat in range(1, HELD + 1):
        with engine.begin() as connection:
            assert hold_seat(connection, seat, buyer_id=(seat - 1) % 40 + 1)
    with engine.begin() as connection:
        connection.execute(text("ANALYZE"))

    print("EXPLAIN ANALYZE of the statements that matter (python -m load.explain)")
    print()
    print(f"Date:      {datetime.now(UTC):%Y-%m-%d %H:%M} UTC")
    print(f"Commit:    {os.environ['COMMIT']}")
    print(f"Tables:    as before every load run, and 40 buyers hold the seats 1 to {HELD}")

    parts = {
        "The map of the big hall": lambda: seats_of_show(1),
        "The hold of a free seat": in_transaction(hold_seat, HELD + 1, 2),
        "The hold of a taken seat": in_transaction(hold_seat, 1, 2),
        "Refused buyer, question 1: is it their own hold?": in_transaction(own_hold, 1, 2),
        "Refused buyer, question 2: why not?": in_transaction(why_not, 1),
        "/shows: the next 14 evenings": coming_evenings,
    }
    for title, function in parts.items():
        for statement, values in statements_of(function):
            print("", f"--- {title}", "", statement, "", sep="\n")
            with engine.connect() as connection:
                print("\n".join(explain(connection, statement, values)))


if __name__ == "__main__":
    main()
