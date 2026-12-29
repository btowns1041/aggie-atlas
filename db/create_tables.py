"""Create any missing tables. Safe to run again.

python -m db.create_tables
"""

from pathlib import Path

import psycopg

from db.connection import connect

SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"


def create_tables(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    with connect() as conn:
        create_tables(conn)
        print(f"Tables are ready in {conn.info.dbname}.")
