"""Create the target PostgreSQL database if it does not exist yet."""

import psycopg
from sqlalchemy.engine import make_url

from core.config import get_settings


def ensure_database() -> None:
    url = make_url(get_settings().database_url)
    target_db = url.database or "factory_os"
    conn = psycopg.connect(
        host=url.host or "localhost",
        port=url.port or 5432,
        user=url.username or "postgres",
        password=url.password,
        dbname="postgres",
        autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
            if cur.fetchone() is None:
                cur.execute(f'CREATE DATABASE "{target_db}"')
                print(f"CREATED_DB:{target_db}")
            else:
                print(f"EXISTS_DB:{target_db}")
    finally:
        conn.close()


if __name__ == "__main__":
    ensure_database()
