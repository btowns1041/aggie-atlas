"""Made-up professors, papers and grants for tests and for trying the pages.

Everything is FAKE and labeled FAKE. Two titles contain HTML on purpose, to show
that pages print outside text instead of running it.
"""

import argparse
import os
from datetime import UTC, date, datetime

from psycopg.types.json import Jsonb

from db.create_tables import create_tables
from loaders.matches import link_grants, link_papers
from loaders.sources import save_source

FETCHED = datetime(2026, 12, 1, tzinfo=UTC)
ATTACK = "FAKE <script>window.hacked = true</script><img src=x onerror='window.hacked = true'>"


def _add(conn, table: str, **values) -> int:
    # Table and column names are written in this file, never taken from outside.
    names, marks = ", ".join(values), ", ".join(["%s"] * len(values))
    return conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks}) RETURNING id", tuple(values.values())
    ).fetchone()[0]


def add_fake_research(conn, many_papers: int = 0) -> dict:
    """Add 2 professors and return the new ids. many_papers gives the first one more."""

    def source(path):
        return save_source(conn, f"https://example.com/FAKE/{path}", "FAKE source", FETCHED)

    ada = _add(conn, "researchers", name="FAKE Ada Example", department="FAKE Computer Science",
               profile_url="https://example.com/FAKE/ada", source_id=source("ada"))
    bo = _add(conn, "researchers", name="FAKE Bo Sample", department="FAKE Computer Science",
              takes_undergrads="yes", takes_undergrads_source_id=source("bo-email"),
              source_id=source("bo"))
    matches = {
        person: _add(conn, "name_matches", researcher_id=person, outside_system="openalex",
                     outside_id=f"FAKE-A{person}", outside_name="FAKE", status="confirmed",
                     decided_at=FETCHED, source_id=source("match"))
        for person in (ada, bo)
    }

    def paper(person, name, title, year):
        paper_id = _add(conn, "papers", openalex_id=f"FAKE-W-{name}", title=title, year=year,
                        source_id=source(f"paper-{name}"))
        link_papers(conn, matches[person], {paper_id: (None, None)})
        return paper_id

    drones = paper(ada, "drones", "FAKE paper about drones that inspect bridges", 2025)
    attack = paper(ada, "attack", ATTACK, 2024)
    water = paper(bo, "water", "FAKE paper about clean water sensors", None)
    extra = [paper(ada, f"extra-{i}", f"FAKE extra paper number {i}", 2000 + i % 20)
             for i in range(many_papers)]

    topic = _add(conn, "topics", name="FAKE topic: robotics")
    for paper_id in (drones, attack, *extra):
        _add(conn, "paper_topics", paper_id=paper_id, topic_id=topic, score=0.9)

    grant = _add(conn, "grants", award_number="FAKE-001", title="FAKE grant for safer drones",
                 funder="FAKE funder", starts_on=date(2024, 9, 1), ends_on=date(2027, 8, 31),
                 source_id=source("grant"))
    _add(conn, "name_matches", researcher_id=ada, outside_system="nsf", outside_id="FAKE-001",
         outside_name="FAKE", evidence=Jsonb({"role": "lead"}), status="confirmed",
         decided_at=FETCHED, source_id=source("award-match"))
    link_grants(conn, ada)
    return {"ada": ada, "bo": bo, "drones": drones, "attack": attack, "water": water,
            "grant": grant, "topic": topic}


if __name__ == "__main__":
    # For looking at the pages by hand. Fills only a database named as a test one.
    import psycopg
    from dotenv import load_dotenv

    from db.connection import ENV_FILE

    parser = argparse.ArgumentParser(description="Add FAKE data to the TEST database.")
    parser.add_argument("--papers", type=int, default=80)
    load_dotenv(ENV_FILE)
    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as connection:
        if "_test" not in connection.info.dbname:
            raise SystemExit("Refusing: TEST_DATABASE_URL does not name a test database.")
        create_tables(connection)
        print(add_fake_research(connection, parser.parse_args().papers))
