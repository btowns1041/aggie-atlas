"""One database connection per request, saved before the answer is sent.

    @router.post("")
    def add_thing(thing: Thing, db: Database) -> dict:
        db.execute(...)

A route never commits. When it returns, the changes are saved, and only then is
the answer sent. If the route raises, or the save itself fails, nothing is kept
and the page gets an error. So everything one request changes is saved together
or not at all.
"""

from collections.abc import Iterator
from typing import Annotated

import psycopg
from fastapi import Depends

from db.connection import connect


def get_db() -> Iterator[psycopg.Connection]:
    with connect() as conn:
        yield conn


# "function" closes the connection, which saves, when the route returns. FastAPI's
# usual scope does it after the answer is sent, so a page could hear "saved" first.
Database = Annotated[psycopg.Connection, Depends(get_db, scope="function")]
