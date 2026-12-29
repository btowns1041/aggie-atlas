import json
from datetime import UTC, datetime

import pytest

from labeling import make_pairs as command
from labeling.pairs import read_pairs
from labeling.saved_records import read_outside_records, read_researchers
from loaders.sources import save_source

EVIDENCE = {"other_names": [], "orcid": None, "works_count": 2, "topics": [], "schools": []}


@pytest.fixture
def people(db):
    """Two FAKE professors, two FAKE authors and one FAKE award."""
    source = save_source(db, "https://example.test/x", "FAKE source", datetime.now(UTC))
    ids = [
        db.execute(
            "INSERT INTO researchers (name, department, source_id)"
            " VALUES (%s, 'Fake Department', %s) RETURNING id",
            (name, source),
        ).fetchone()[0]
        for name in ("Zed Fakeman", "Quinn Fakeman")
    ]
    matches = [
        (ids[0], "openalex", "A1", "Z. Fakeman"),
        (ids[1], "openalex", "A1", "Z. Fakeman"),  # suggested for both people
        (ids[0], "openalex", "A2", "Ann Fakeman"),
        (ids[1], "nsf", "123", "Quinn Fakeman"),
    ]
    for match in matches:
        db.execute(
            "INSERT INTO name_matches (researcher_id, outside_system, outside_id, outside_name,"
            " evidence, source_id) VALUES (%s, %s, %s, %s, %s, %s)",
            (*match, json.dumps(EVIDENCE), source),
        )
    return ids


@pytest.fixture
def paper_calls(monkeypatch):
    calls = []

    def fake_papers(author_id, limit):
        calls.append(author_id)
        return [{"title": "A FAKE Paper", "year": 2020, "url": "https://example.test/W1"}]

    monkeypatch.setattr(command.openalex, "fetch_author_papers", fake_papers)
    return calls


def test_reads_each_outside_record_once(db, people):
    records = read_outside_records(db)
    assert sorted(record.outside_id for record in records) == ["123", "A1", "A2"]
    assert records[0].evidence == EVIDENCE


def test_reads_confirmed_papers_as_evidence(db, people):
    source, match = db.execute("SELECT source_id, id FROM name_matches ORDER BY id").fetchone()
    paper = db.execute(
        "INSERT INTO papers (openalex_id, title, year, source_id)"
        " VALUES ('W9', 'A FAKE confirmed paper', 2021, %s) RETURNING id",
        (source,),
    ).fetchone()[0]
    db.execute(
        "INSERT INTO researcher_papers (researcher_id, paper_id, name_match_id)"
        " VALUES (%s, %s, %s)",
        (people[0], paper, match),
    )
    zed, quinn = read_researchers(db)
    assert [work.url for work in zed.works] == ["https://openalex.org/W9"]
    assert quinn.works == ()


def test_makes_the_file_once_and_adds_nothing_the_second_time(db, people, paper_calls, tmp_path):
    path = tmp_path / "pairs.jsonl"
    added, pairs = command.update_pairs_file(db, path)
    assert added == len(pairs) == 6  # 2 people, each with 3 records
    assert sorted(paper_calls) == ["A1", "A2"]  # one call for each author
    assert read_pairs(path) == pairs
    for pair in pairs:
        assert bool(pair.outside.works) == (pair.outside.system == "openalex")

    before = path.read_text()
    assert command.update_pairs_file(db, path)[0] == 0
    assert path.read_text() == before


def test_search_looks_up_every_researcher_widely(db, people, monkeypatch):
    calls = []
    monkeypatch.setattr(
        command.openalex,
        "find_candidates",
        lambda conn, researcher_id, wide, spending: calls.append((researcher_id, wide)),
    )
    monkeypatch.setattr(
        command.nsf, "find_candidates", lambda conn, researcher_id: calls.append(researcher_id)
    )
    command.search_everyone(db)
    assert calls == [(people[0], True), people[0], (people[1], True), people[1]]
