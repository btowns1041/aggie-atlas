"""One database connection per request."""

from collections.abc import Iterator

import psycopg

from db.connection import connect


def get_conn() -> Iterator[psycopg.Connection]:
    # Leaving the "with" block saves the changes, or undoes them after an error,
    # and then closes the connection.
    with connect() as conn:
        yield conn
