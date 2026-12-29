"""Add a researcher typed in by hand, with the page the facts came from.

python -m loaders.add_researcher --name "Fake Person" --department "Computer Science" \
    --source-url https://example.edu/faculty --fetched-on 2026-12-29

Safe to run again: it updates the same person instead of adding a second one.
Whether they take undergrads stays "unknown". Only the professor can answer that.
"""

import argparse
import re
from datetime import UTC, datetime

import psycopg

from db.connection import connect
from loaders.sources import save_source

DEFAULT_SOURCE_NAME = "NC A&T Computer Science faculty page"
WEB_ADDRESS = re.compile(r"https?://[^\s/]\S*")


def read_time(text: str) -> datetime:
    """Read 2026-12-29 or a full ISO time. Without a time zone, use this computer's."""
    try:
        time = datetime.fromisoformat(text.strip())
    except ValueError:
        raise ValueError(f"{text!r} is not a date. Write it like 2026-12-29.") from None
    return time if time.tzinfo else time.astimezone()


def _clean_text(label: str, text: str) -> str:
    text = " ".join(text.split())
    if not text:
        raise ValueError(f"The {label} is empty.")
    return text


def _clean_url(label: str, url: str) -> str:
    url = url.strip()
    if not WEB_ADDRESS.fullmatch(url):
        raise ValueError(f"The {label} must start with http:// or https:// and have no spaces.")
    return url


def add_researcher(
    conn: psycopg.Connection,
    name: str,
    department: str,
    source_url: str,
    fetched_at: datetime,
    profile_url: str | None = None,
    source_name: str = DEFAULT_SOURCE_NAME,
) -> int:
    """Add or update one researcher and return their id."""
    name = _clean_text("name", name)
    department = _clean_text("department", department)
    for label, text in (("name", name), ("department", department)):
        if "@" in text:
            raise ValueError(f"The {label} has an @ in it. Do not store email addresses.")
    source_name = _clean_text("source name", source_name)
    source_url = _clean_url("source address", source_url)
    if profile_url is not None:
        profile_url = _clean_url("profile address", profile_url)
    if fetched_at.tzinfo is None:
        raise ValueError("fetched_at needs a time zone")
    if fetched_at > datetime.now(UTC):
        raise ValueError("The date the page was read is in the future.")

    source_id = save_source(conn, source_url, source_name, fetched_at)
    return conn.execute(
        "INSERT INTO researchers (name, department, profile_url, source_id)"
        " VALUES (%s, %s, %s, %s)"
        " ON CONFLICT (name, department) DO UPDATE SET source_id = EXCLUDED.source_id,"
        " profile_url = COALESCE(EXCLUDED.profile_url, researchers.profile_url) RETURNING id",
        (name, department, profile_url, source_id),
    ).fetchone()[0]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m loaders.add_researcher", description="Add a researcher by hand."
    )
    parser.add_argument("--name", required=True)
    parser.add_argument("--department", required=True)
    parser.add_argument("--source-url", required=True, help="the page you read")
    parser.add_argument("--fetched-on", required=True, help="when you read it, like 2026-12-29")
    parser.add_argument("--profile-url", help="their own page, if they have one")
    parser.add_argument("--source-name", default=DEFAULT_SOURCE_NAME)
    args = parser.parse_args(argv)

    try:
        with connect() as conn:
            researcher_id = add_researcher(
                conn,
                args.name,
                args.department,
                args.source_url,
                read_time(args.fetched_on),
                args.profile_url,
                args.source_name,
            )
    except ValueError as error:
        raise SystemExit(str(error)) from None

    print(f"Saved. The researcher id is {researcher_id}.")
    print("Next, look for outside records that might be this person:")
    print(f"  .venv/bin/python -m loaders.openalex candidates --researcher {researcher_id}")
    print(f"  .venv/bin/python -m loaders.nsf candidates --researcher {researcher_id}")


if __name__ == "__main__":
    main()
