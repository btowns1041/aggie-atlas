"""The ontology and the database must describe the same tables."""

import re
from datetime import UTC, datetime

import psycopg
import pytest

from db.create_tables import create_tables
from loaders.matches import decide
from loaders.sources import save_source
from ontology.loader import load_ontology
from tests.fake_matches import add_match, add_paper, add_person

ONTOLOGY = load_ontology()
# Never shown to users, so left out of the ontology on purpose.
HIDDEN_TABLES = {
    "name_matches", "match_labels", "match_papers", "paper_checks", "result_ratings",
    "text_vectors",
}
SQL_TYPES = {
    "string": {"text"},
    "enum": {"text"},
    "integer": {"integer", "bigint"},
    "float": {"double precision"},
    "boolean": {"boolean"},
    "date": {"date"},
    "timestamp": {"timestamp with time zone"},
}


def read_columns(db) -> dict[str, dict[str, tuple[str, bool]]]:
    """{table: {column: (type, required)}}"""
    tables = {}
    for table, column, kind, nullable in db.execute(
        "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns"
        " WHERE table_schema = current_schema()"
    ):
        tables.setdefault(table, {})[column] = (kind, nullable == "NO")
    return tables


def ontology_tables() -> dict[str, dict]:
    tables = {item.table: item.properties for item in ONTOLOGY.object_types.values()}
    for link in ONTOLOGY.link_types.values():
        tables[link.link_table.table] = link.properties
    return tables


def test_every_table_is_in_the_ontology_or_hidden_on_purpose(db):
    assert set(read_columns(db)) == set(ontology_tables()) | HIDDEN_TABLES


def test_columns_types_and_required_agree(db):
    columns = read_columns(db)
    for table, properties in ontology_tables().items():
        for name, item in properties.items():
            kind, required = columns[table][name]
            assert kind in SQL_TYPES[item.type], f"{table}.{name}"
            assert required == item.required, f"{table}.{name}"


def test_no_column_is_missing_from_the_ontology(db):
    columns = read_columns(db)
    for item in ONTOLOGY.object_types.values():
        assert set(columns[item.table]) == set(item.properties), item.table
    for link in ONTOLOGY.link_types.values():
        table = link.link_table
        # How a link was made (name_match_id) is hidden on purpose.
        expected = {"id", table.from_column, table.to_column} | set(link.properties)
        assert set(columns[table.table]) - {"name_match_id"} == expected, table.table


def test_links_point_at_the_right_tables(db):
    found = set(
        db.execute(
            "SELECT c.conrelid::regclass::text, a.attname, c.confrelid::regclass::text"
            " FROM pg_constraint c JOIN pg_attribute a"
            " ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]"
            " WHERE c.contype = 'f' AND c.connamespace = current_schema()::regnamespace"
        )
    )
    for link in ONTOLOGY.link_types.values():
        table = link.link_table
        start = ONTOLOGY.object_types[link.from_object].table
        end = ONTOLOGY.object_types[link.to_object].table
        assert (table.table, table.from_column, start) in found
        assert (table.table, table.to_column, end) in found


def test_enum_values_match_the_check_in_the_database(db):
    rules = {}
    for table, column, text in db.execute(
        "SELECT c.conrelid::regclass::text, a.attname, pg_get_constraintdef(c.oid)"
        " FROM pg_constraint c JOIN pg_attribute a"
        " ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]"
        " WHERE c.contype = 'c' AND cardinality(c.conkey) = 1"
        " AND c.connamespace = current_schema()::regnamespace"
    ):
        rules[table, column] = set(re.findall(r"'([^']*)'::text", text))
    for table, properties in ontology_tables().items():
        for name, item in properties.items():
            if item.type == "enum":
                assert rules[table, name] == set(item.values), f"{table}.{name}"


def test_every_table_has_an_integer_id(db):
    for table, columns in read_columns(db).items():
        assert columns["id"] == ("integer", True), table


def test_create_tables_is_safe_to_run_again(db):
    before = read_columns(db)
    create_tables(db)
    assert read_columns(db) == before


def test_an_older_database_keeps_its_links(db):
    """Before match_papers existed, a link was the only record of its support."""
    person = add_person(db)
    match = add_match(db, person, status="confirmed")
    paper = add_paper(db, match)
    db.execute("DROP TABLE match_papers")
    create_tables(db)
    create_tables(db)
    assert decide(db, [match], "confirmed").papers_removed == 0
    linked = db.execute("SELECT paper_id, name_on_paper FROM researcher_papers").fetchall()
    assert linked == [(paper, "F. Person")]


# Rules that the database itself must enforce


@pytest.fixture
def source_id(db):
    return save_source(db, "https://example.com/fake", "FAKE source", datetime.now(UTC))


@pytest.fixture
def add_researcher(db, source_id):
    def _add(name):
        return db.execute(
            "INSERT INTO researchers (name, department, source_id)"
            " VALUES (%s, 'Fake Department', %s) RETURNING id",
            (name, source_id),
        ).fetchone()[0]

    return _add


def test_taking_undergrads_is_unknown_until_there_is_a_source(db, add_researcher, source_id):
    add_researcher("Fake Person")
    row = db.execute("SELECT takes_undergrads FROM researchers").fetchone()
    assert row == ("unknown",)
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
        db.execute("UPDATE researchers SET takes_undergrads = 'yes'")
    db.execute(
        "UPDATE researchers SET takes_undergrads = 'yes', takes_undergrads_source_id = %s",
        (source_id,),
    )


def test_a_match_starts_as_suggested_with_no_score(db, add_researcher, source_id):
    row = db.execute(
        "INSERT INTO name_matches"
        " (researcher_id, outside_system, outside_id, outside_name, source_id)"
        " VALUES (%s, 'openalex', 'A1', 'Fake Person', %s) RETURNING status, score, decided_at",
        (add_researcher("Fake Person"), source_id),
    ).fetchone()
    assert row == ("suggested", None, None)


def test_one_openalex_author_cannot_be_two_professors(db, add_researcher, source_id):
    insert = (
        "INSERT INTO name_matches (researcher_id, outside_system, outside_id, outside_name,"
        " status, decided_at, source_id)"
        " VALUES (%s, 'openalex', 'A1', 'Fake', 'confirmed', now(), %s)"
    )
    db.execute(insert, (add_researcher("Fake Person"), source_id))
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute(insert, (add_researcher("Other Fake"), source_id))
