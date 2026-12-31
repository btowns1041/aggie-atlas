"""Work out the numbers for every paper, past grant and open grant, for matching by meaning.

    python -m search.index

Run it after loading any of them. Only new or changed text is worked out.
"""

import hashlib

import psycopg

from db.connection import connect
from search.model import MODEL, embed

TEXT_LENGTH = 900  # characters. The model stops reading soon after this

_RECORDS = """
SELECT 'paper', id, title, abstract FROM papers
UNION ALL SELECT 'grant', id, title, abstract FROM grants
UNION ALL SELECT 'opportunity', id, title, description FROM opportunities
"""


def read_texts(conn: psycopg.Connection) -> dict[tuple[str, int], str]:
    """The text that stands for each record: its title, then its abstract or description."""
    return {
        (kind, record_id): f"{title}. {abstract or ''}"[:TEXT_LENGTH]
        for kind, record_id, title, abstract in conn.execute(_RECORDS)
    }


def text_key(text: str) -> str:
    """Changes when the text or the model does, so old numbers are never reused."""
    return hashlib.sha256(f"{MODEL}\n{text}".encode()).hexdigest()


def read_vectors(conn: psycopg.Connection) -> dict[tuple[str, int], list[float]]:
    """The saved numbers of every record that has them."""
    saved = dict(conn.execute("SELECT text_key, vector FROM text_vectors"))
    keys = {record: text_key(text) for record, text in read_texts(conn).items()}
    return {record: saved[key] for record, key in keys.items() if key in saved}


def update_index(conn: psycopg.Connection) -> int:
    """Add what is missing and drop what is no longer used. Returns how many were added."""
    texts = {text_key(text): text for text in read_texts(conn).values()}
    saved = {key for (key,) in conn.execute("SELECT text_key FROM text_vectors")}
    new = [key for key in texts if key not in saved]
    for key, vector in zip(new, embed([texts[key] for key in new]), strict=True):
        conn.execute("INSERT INTO text_vectors (text_key, vector) VALUES (%s, %s)", (key, vector))
    conn.execute("DELETE FROM text_vectors WHERE NOT text_key = ANY(%s)", (list(texts),))
    return len(new)


if __name__ == "__main__":
    with connect() as connection:
        print(f"Worked out {update_index(connection)} new texts.")
