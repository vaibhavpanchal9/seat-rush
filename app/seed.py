"""The evenings and their seats. Nobody types them in: the service adds them itself."""

from sqlalchemy import Engine, text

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


def seed_small_hall(engine: Engine) -> int:
    """Add the evenings that are missing. Gives back the number of new seats."""
    with engine.begin() as connection:
        return connection.execute(SMALL_HALL).rowcount
