"""Adds FAKE people, matches, papers and grants for tests."""

from datetime import UTC, datetime

from psycopg.types.json import Jsonb

from loaders.sources import save_source


def add_source(db, path="fake"):
    return save_source(db, f"https://example.org/{path}", "FAKE source", datetime.now(UTC))


def add_person(db, name="FAKE Person"):
    return db.execute(
        "INSERT INTO researchers (name, department, source_id) VALUES (%s, 'FAKE Science', %s)"
        " RETURNING id",
        (name, add_source(db)),
    ).fetchone()[0]


def add_match(db, person, outside_id="A1", system="openalex", name="F. Person", evidence=None):
    return db.execute(
        "INSERT INTO name_matches (researcher_id, outside_system, outside_id, outside_name,"
        " evidence, source_id) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (person, system, outside_id, name, Jsonb(evidence or {}), add_source(db, outside_id)),
    ).fetchone()[0]


def add_paper(db, person, match, openalex_id="W1", title="FAKE paper"):
    paper = db.execute(
        "INSERT INTO papers (openalex_id, title, year, source_id) VALUES (%s, %s, 2020, %s)"
        " RETURNING id",
        (openalex_id, title, add_source(db, openalex_id)),
    ).fetchone()[0]
    link_paper(db, person, match, paper)
    return paper


def link_paper(db, person, match, paper):
    db.execute(
        "INSERT INTO researcher_papers (researcher_id, paper_id, name_match_id, name_on_paper,"
        " school_on_paper) VALUES (%s, %s, %s, 'F. Person', 'FAKE University')",
        (person, paper, match),
    )


def add_grant(db, person, match, number="1"):
    grant = db.execute(
        "INSERT INTO grants (award_number, title, funder, starts_on, source_id)"
        " VALUES (%s, 'FAKE grant', 'FAKE funder', '2020-01-01', %s) RETURNING id",
        (number, add_source(db, f"grant{number}")),
    ).fetchone()[0]
    db.execute(
        "INSERT INTO researcher_grants (researcher_id, grant_id, name_match_id, role)"
        " VALUES (%s, %s, %s, 'lead')",
        (person, grant, match),
    )
    return grant


def statuses(db):
    return [row[0] for row in db.execute("SELECT status FROM name_matches ORDER BY id")]


def count(db, table):
    return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
