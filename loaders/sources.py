"""Save where a fact came from. Every loader uses this."""

from datetime import datetime

import psycopg


def save_source(
    conn: psycopg.Connection, url: str, name: str, fetched_at: datetime, license: str | None = None
) -> int:
    """Return the id for this web address, keeping the newest fetch time."""
    if fetched_at.tzinfo is None:
        raise ValueError("fetched_at needs a time zone")
    return conn.execute(
        "INSERT INTO sources (url, name, license, fetched_at) VALUES (%s, %s, %s, %s)"
        " ON CONFLICT (url) DO UPDATE SET name = EXCLUDED.name,"
        " license = COALESCE(EXCLUDED.license, sources.license),"
        " fetched_at = GREATEST(sources.fetched_at, EXCLUDED.fetched_at) RETURNING id",
        (url, name, license, fetched_at),
    ).fetchone()[0]
