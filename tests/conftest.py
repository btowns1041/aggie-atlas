"""Test setup. Tests never touch the real database, the real data folder or the
internet.

Each run builds the tables once, in its own Postgres schema (a separate set of
tables inside the test database), and deletes that schema at the end. So several
runs can share one test database.
"""

import os
import re
import urllib.request

import psycopg
import pytest
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from db.connection import ENV_FILE, connect
from db.create_tables import create_tables


def _test_database_url() -> str:
    load_dotenv(ENV_FILE)
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.exit("TEST_DATABASE_URL is not set. See .env.example.", returncode=1)
    name = conninfo_to_dict(url).get("dbname") or ""
    real = conninfo_to_dict(os.getenv("DATABASE_URL", "")).get("dbname")
    if not re.search(r"_test(_|$)", name) or name == real:
        pytest.exit(f"Refusing to run tests against the database {name!r}.", returncode=1)
    return url


def _create_database_if_missing(url: str) -> None:
    name = conninfo_to_dict(url)["dbname"]
    with psycopg.connect(make_conninfo(url, dbname="postgres"), autocommit=True) as conn:
        found = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if not found:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


@pytest.fixture(scope="session", autouse=True)
def _test_tables(tmp_path_factory):
    """Point connect() at fresh tables for the whole run."""
    url = _test_database_url()
    _create_database_if_missing(url)
    schema = f"run_{os.getpid()}"
    name = sql.Identifier(schema)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)
        # Postgres reads this for every new connection, so connect() lands in
        # this run's schema without knowing about it.
        patch.setenv("PGOPTIONS", f"-c search_path={schema}")
        patch.setenv("DATA_DIR", str(tmp_path_factory.mktemp("data")))
        patch.setenv("OPENALEX_API_KEY", "")
        with connect() as conn:
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(name))
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(name))
            create_tables(conn)
        yield
        with connect() as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(name))


@pytest.fixture(autouse=True)
def _no_internet(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("A test tried to use the internet")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)


@pytest.fixture
def db():
    """A connection whose changes are undone after the test. The usual choice."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@pytest.fixture
def saved_db():
    """For testing code that opens its own connection, such as a command or a
    web route. Changes are really saved, then every table is emptied."""
    with connect() as conn:
        conn.autocommit = True
        yield conn
        tables = conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"
        ).fetchall()
        names = sql.SQL(", ").join(sql.Identifier(row[0]) for row in tables)
        conn.execute(sql.SQL("TRUNCATE {} RESTART IDENTITY CASCADE").format(names))
