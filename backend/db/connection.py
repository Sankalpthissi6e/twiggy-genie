"""Opens connections to the database. The address comes from the .env file."""

import os
from contextlib import contextmanager
from functools import lru_cache

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

load_dotenv()


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "")
    if not url or "YOUR_" in url:
        raise SystemExit("DATABASE_URL is missing. Copy .env.example to .env and fill it in.")
    return url


def connect() -> psycopg.Connection:
    """One connection, for scripts such as migrate and seed."""
    return psycopg.connect(database_url(), connect_timeout=15)


@lru_cache
def pool() -> ConnectionPool:
    """A few open connections that the web server shares, because opening one is slow."""
    return ConnectionPool(
        database_url(),
        min_size=1,
        max_size=8,
        open=True,
        check=ConnectionPool.check_connection,
        kwargs={"row_factory": dict_row, "connect_timeout": 15},
    )


@contextmanager
def reading():
    """For looking things up. Faster than transaction(), because there is nothing to undo."""
    with pool().connection() as db:
        db.autocommit = True
        try:
            yield db
        finally:
            if not db.closed:
                db.autocommit = False


@contextmanager
def transaction():
    """Everything inside succeeds together, or nothing is saved."""
    with pool().connection() as db:
        yield db
