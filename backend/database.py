"""One database connection per request."""

from collections.abc import Iterator
from typing import Annotated

import psycopg
from fastapi import Depends

from db.connection import connect


def get_db() -> Iterator[psycopg.Connection]:
    with connect() as conn:
        yield conn


Database = Annotated[psycopg.Connection, Depends(get_db)]
