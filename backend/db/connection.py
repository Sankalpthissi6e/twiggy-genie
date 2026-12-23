"""Opens a connection to the database. The address comes from the .env file."""

import os

import psycopg
from dotenv import load_dotenv

load_dotenv()


def connect() -> psycopg.Connection:
    url = os.getenv("DATABASE_URL", "")
    if not url or "YOUR_" in url:
        raise SystemExit("DATABASE_URL is missing. Copy .env.example to .env and fill it in.")
    return psycopg.connect(url, connect_timeout=15)
