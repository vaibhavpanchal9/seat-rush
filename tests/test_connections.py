"""Postgres and Redis answer, and in both the tests have a database of their own."""

import os

import psycopg
import redis


def test_postgres_answers():
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5) as connection:
        name = connection.execute("SELECT current_database()").fetchone()[0]

    assert name == "seatrush_test"


def test_redis_answers():
    client = redis.Redis.from_url(os.environ["REDIS_URL"], socket_timeout=5)

    assert client.ping()
    assert int(client.client_info()["db"]) == 1  # the running service will use number 0
