"""The shows and their seats. Nobody types them in.

The small hall is for the page. The service adds its evenings itself, at every start, and also the
one seat of the rush.
The big hall is for the load tests. It is made by hand, and only in Docker:

    docker compose run --rm app python -m app.seed
"""

from sqlalchemy import Engine, text

from app import db

# One statement, so an evening never exists without its seats. It adds only the evenings that are
# missing, and seats only for these.
SMALL_HALL = text("""
    WITH evenings AS (
        -- Today and the next six months, by the calendar of India. The show begins at 19:30 there.
        SELECT (day + time '19:30') AT TIME ZONE 'Asia/Kolkata' AS starts_at
        FROM (SELECT date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') AS today) AS india,
             generate_series(today, today + interval '6 months', interval '1 day') AS day
    ),
    new_shows AS (
        INSERT INTO shows (hall, title, starts_at)
        SELECT 'small', 'The Evening Show', starts_at
        FROM evenings
        WHERE starts_at > now()
        AND NOT EXISTS (
            SELECT 1 FROM shows WHERE hall = 'small' AND shows.starts_at = evenings.starts_at
        )
        ORDER BY starts_at
        ON CONFLICT DO NOTHING  -- another service, started at the same moment, may be faster
        RETURNING id
    )
    INSERT INTO seats (show_id, row_name, number)
    SELECT id, row_name, number
    FROM new_shows,
         unnest('{A,B,C,D,E,F,G,H,I,J}'::text[]) AS row_name,
         generate_series(1, 20) AS number
    ORDER BY id, row_name, number
""")


# The date is fixed and far away. So a second run finds this show again, and it never begins.
BIG_HALL = text("""
    WITH new_show AS (
        INSERT INTO shows (hall, title, starts_at)
        VALUES ('big', 'The Load Test', '2030-01-01 19:30 Asia/Kolkata')
        ON CONFLICT DO NOTHING
        RETURNING id
    )
    INSERT INTO seats (show_id, row_name, number)
    SELECT id, 'R' || to_char(row_number, 'FM00'), number  -- R01 to R50
    FROM new_show, generate_series(1, 50) AS row_number, generate_series(1, 100) AS number
    ORDER BY row_number, number
""")

# The rush (app/rush.py): one show, one seat, and the pretend buyers. How many there are was decided
# by a trial (entries 60, 61 and 65 of the log). Nobody can sign up or log in with these names,
# because a name has no space. And the text that stands where the hash of a password is, is no hash.
RUSH_BUYERS = [f"rush buyer {number:02}" for number in range(1, 51)]
RUSH_HALL = text("""
    WITH new_show AS (
        INSERT INTO shows (hall, title, starts_at)
        SELECT 'rush', 'The Rush', '2030-01-01 19:30 Asia/Kolkata'
        WHERE NOT EXISTS (SELECT 1 FROM shows WHERE hall = 'rush')
        ON CONFLICT DO NOTHING
        RETURNING id
    )
    INSERT INTO seats (show_id, row_name, number) SELECT id, 'A', 1 FROM new_show
""")
NEW_RUSH_BUYERS = text("""
    INSERT INTO buyers (name, password_hash)
    SELECT name, 'nobody can log in' FROM unnest(CAST(:names AS text[])) AS name
    WHERE NOT EXISTS (SELECT 1 FROM buyers WHERE buyers.name = name.name)
    ON CONFLICT DO NOTHING
""")

# The two databases that docker-compose.yml starts. Only these may get the big hall.
IN_DOCKER = (
    "postgresql://seatrush@postgres:5432/seatrush",
    "postgresql://seatrush@postgres:5432/seatrush_test",
)


def seed_small_hall(engine: Engine) -> int:
    """Add the evenings that are missing. Gives back the number of new seats."""
    with engine.begin() as connection:
        return connection.execute(SMALL_HALL).rowcount


def seed_rush(engine: Engine) -> int:
    """The seat of the rush and its buyers, if they are missing. The number of new seats."""
    with engine.begin() as connection:
        connection.execute(NEW_RUSH_BUYERS, {"names": RUSH_BUYERS})
        return connection.execute(RUSH_HALL).rowcount


def seed_big_hall(engine: Engine) -> int:
    """One show with 5,000 seats. It compares the whole address, before it connects."""
    if str(engine.url) not in IN_DOCKER:
        raise SystemExit("The big hall is only for the database in Docker. This is another one.")
    with engine.begin() as connection:
        return connection.execute(BIG_HALL).rowcount


if __name__ == "__main__":
    print("New seats in the big hall:", seed_big_hall(db.engine))
