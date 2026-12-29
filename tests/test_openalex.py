"""Loading from OpenAlex. Every person, paper and answer here is FAKE."""

import io
import json
import urllib.parse
import urllib.request
from datetime import UTC, datetime

import pytest

from loaders import openalex
from loaders.fetch import FetchError, data_dir
from loaders.matches import decide, list_papers
from loaders.openalex import (
    LoaderError,
    Spending,
    fetch_author_papers,
    find_candidates,
    load_papers,
    main,
    rebuild_abstract,
)
from loaders.sources import save_source

NOW = datetime(2026, 1, 1, tzinfo=UTC)
AUTHOR = {
    "id": "https://openalex.org/A1",
    "display_name": "Fake Person",
    "display_name_alternatives": ["F. Person"],
    "orcid": None,
    "works_count": 3,
    "affiliations": [{"institution": {"id": "x", "display_name": "FAKE School"}, "years": [2020]}],
    "topics": [{"id": "x", "display_name": "FAKE Drones", "count": 2}],
}


def fake_work(number, **changes):
    return {
        "id": f"https://openalex.org/W{number}",
        "title": f"FAKE paper {number}",
        "publication_year": 2020,
        "abstract_inverted_index": {"paper": [1], "FAKE": [0]},
        "topics": [{"id": "x", "display_name": "FAKE Drones", "score": 0.9}],
        "authorships": [
            {"author": {"id": "https://openalex.org/A9"}, "raw_author_name": "Someone Else",
             "institutions": [], "raw_affiliation_strings": ["Other FAKE School"]},
            {"author": {"id": "https://openalex.org/A1"}, "raw_author_name": "F. Person",
             "institutions": [{"display_name": "FAKE School"}],
             "raw_affiliation_strings": ["FAKE Dept", "FAKE School"]},
        ],
        **changes,
    }


class FakeApi:
    """Answers with `records`, in pages of `page_size`, and remembers each request."""

    def __init__(self):
        self.records = []
        self.page_size = 100
        self.cost = 0.0001
        self.requests = []

    def __call__(self, request, timeout):
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(request.full_url).query))
        self.requests.append(query)
        cursor = query.get("cursor", "*")
        start = 0 if cursor == "*" else int(cursor)
        end = start + self.page_size
        meta = {"count": len(self.records), "cost_usd": self.cost}
        if "cursor" in query:
            meta["next_cursor"] = str(end) if end < len(self.records) else None
        answer = {"meta": meta, "results": self.records[start:end]}
        return io.BytesIO(json.dumps(answer).encode())


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    fake = FakeApi()
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    return fake


def add_researcher(conn, name="Fake Person"):
    source = save_source(conn, "https://example.com/fake", "FAKE", NOW)
    return conn.execute(
        "INSERT INTO researchers (name, department, source_id) VALUES (%s, 'FAKE', %s)"
        " RETURNING id", (name, source),
    ).fetchone()[0]


def add_match(conn, researcher_id, outside_id="A1", status="confirmed"):
    source = save_source(conn, "https://example.com/fake", "FAKE", NOW)
    return conn.execute(
        "INSERT INTO name_matches (researcher_id, outside_system, outside_id, outside_name,"
        " status, decided_at, source_id) VALUES (%s, 'openalex', %s, 'Fake Person', %s, %s, %s)"
        " RETURNING id",
        (researcher_id, outside_id, status, None if status == "suggested" else NOW, source),
    ).fetchone()[0]


def rows(conn, table):
    return conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()


def test_rebuild_abstract():
    assert rebuild_abstract({"b": [1, 3], "a": [0], "c": [2]}) == "a b c b"
    assert rebuild_abstract(None) is None
    assert rebuild_abstract({}) is None


# Candidates


def test_candidate_is_only_a_suggestion(db, api):
    api.records = [AUTHOR]
    person = add_researcher(db)
    summary = find_candidates(db, person)
    assert (summary.found, summary.new) == (1, 1)
    row = db.execute(
        "SELECT outside_id, outside_name, status, score, decided_at, evidence, url, license"
        " FROM name_matches JOIN sources ON sources.id = source_id"
    ).fetchone()
    assert row == (
        "A1", "Fake Person", "suggested", None, None,
        {
            "other_names": ["F. Person"], "orcid": None, "works_count": 3,
            "topics": ["FAKE Drones"], "schools": [{"name": "FAKE School", "years": [2020]}],
        },
        "https://openalex.org/A1", "CC0",
    )


def test_rerun_updates_evidence_but_keeps_a_persons_decision(db, api):
    api.records = [AUTHOR]
    person = add_researcher(db)
    find_candidates(db, person)
    db.execute("UPDATE name_matches SET status = 'rejected', decided_at = %s, score = 0.5", (NOW,))
    api.records = [{**AUTHOR, "display_name": "New Fake Name", "works_count": 4}]
    assert find_candidates(db, person, refresh=True).new == 0
    assert db.execute(
        "SELECT status, decided_at, score, outside_name, evidence->'works_count' FROM name_matches"
    ).fetchall() == [("rejected", NOW, 0.5, "New Fake Name", 4)]


@pytest.mark.parametrize(("name", "wide", "searched"), [
    ("Fake Person", False, "Fake Person"),
    ("Fake Person", True, "Person"),
    ("O'Fake-Pérson, Zoë", True, "O'Fake-Pérson"),
    ("Fake Person PhD", True, "Person"),
    ("Fake,Person|x!:\"(*)", False, "Fake Person x"),
    ("Fake OR Person", False, "Fake or Person"),
    ("Zoë O'Fake-Name", False, "Zoë O'Fake-Name"),
])
def test_a_name_cannot_change_the_filter(db, api, name, wide, searched):
    find_candidates(db, add_researcher(db, name), wide=wide)
    assert api.requests[0]["filter"] == (
        f"display_name.search:{searched},affiliations.institution.id:I35777872"
    )


def test_a_name_with_nothing_to_search_is_refused(db, api):
    with pytest.raises(LoaderError, match="no name"):
        find_candidates(db, add_researcher(db, "|,"))
    assert api.requests == []


# Papers


def test_papers_load_only_for_confirmed_matches(db, api):
    api.records = [fake_work(1)]
    for status, author in (("suggested", "A1"), ("rejected", "A2")):
        add_match(db, add_researcher(db, f"Fake {status}"), author, status)
    assert [item.confirmed for item in load_papers(db)] == [0, 0]
    assert api.requests == []
    assert rows(db, "papers") == []


def test_paper_topics_and_link_are_saved(db, api):
    api.records = [fake_work(1)]
    person = add_researcher(db)
    match = add_match(db, person)
    load_papers(db, person)
    assert api.requests[0]["sort"] == "publication_year:desc"
    assert db.execute(
        "SELECT openalex_id, title, year, abstract, url, license"
        " FROM papers JOIN sources ON sources.id = source_id"
    ).fetchall() == [("W1", "FAKE paper 1", 2020, "FAKE paper", "https://openalex.org/W1", "CC0")]
    assert db.execute(
        "SELECT name, score FROM paper_topics JOIN topics ON topics.id = topic_id"
    ).fetchall() == [("FAKE Drones", 0.9)]
    assert db.execute(
        "SELECT researcher_id, name_match_id, name_on_paper, school_on_paper FROM researcher_papers"
    ).fetchall() == [(person, match, "F. Person", "FAKE Dept; FAKE School")]


def test_school_falls_back_to_the_institution_name(db, api):
    work = fake_work(1)
    work["authorships"][1]["raw_affiliation_strings"] = []
    api.records = [work]
    add_match(db, add_researcher(db))
    load_papers(db)
    school = db.execute("SELECT school_on_paper FROM researcher_papers").fetchone()[0]
    assert school == "FAKE School"


def test_running_twice_changes_nothing(db, api):
    api.records = [fake_work(1), fake_work(2)]
    add_match(db, add_researcher(db))
    tables = ("sources", "papers", "topics", "paper_topics", "researcher_papers")
    load_papers(db)
    first = [rows(db, table) for table in tables]
    load_papers(db)
    assert [rows(db, table) for table in tables] == first
    assert len(api.requests) == 1


def test_topics_follow_the_latest_answer(db, api):
    api.records = [fake_work(1)]
    add_match(db, add_researcher(db))
    load_papers(db)
    api.records = [fake_work(1, topics=[{"id": "x", "display_name": "FAKE Bees", "score": 0.4}])]
    load_papers(db, refresh=True)
    assert db.execute(
        "SELECT name, score FROM paper_topics JOIN topics ON topics.id = topic_id"
    ).fetchall() == [("FAKE Bees", 0.4)]


def test_an_older_answer_does_not_replace_a_newer_paper(db, api):
    api.records = [fake_work(1)]
    add_match(db, add_researcher(db))
    load_papers(db)
    db.execute("UPDATE papers SET title = 'FAKE newer title'")
    db.execute("UPDATE sources SET fetched_at = fetched_at + interval '1 day'"
               " WHERE url = 'https://openalex.org/W1'")
    load_papers(db)
    assert db.execute("SELECT title FROM papers").fetchone()[0] == "FAKE newer title"


def test_a_paper_marked_wrong_does_not_come_back(db, api):
    api.records = [fake_work(1), fake_work(2)]
    person = add_researcher(db)
    add_match(db, person)
    load_papers(db)
    paper = db.execute("SELECT id FROM papers WHERE openalex_id = 'W1'").fetchone()[0]
    db.execute("INSERT INTO paper_checks (researcher_id, paper_id, verdict)"
               " VALUES (%s, %s, 'wrong')", (person, paper))
    db.execute("DELETE FROM researcher_papers WHERE paper_id = %s", (paper,))
    summary = load_papers(db, refresh=True)[0]
    assert (summary.linked, summary.marked_wrong) == (1, 1)
    assert len(rows(db, "researcher_papers")) == 1


def test_a_second_confirmed_record_keeps_the_first_link(db, api):
    api.records = [fake_work(1)]
    person = add_researcher(db)
    first = add_match(db, person)
    add_match(db, person, "A9")
    summary = load_papers(db)[0]
    assert (summary.linked, summary.other_record) == (1, 1)
    links = db.execute("SELECT name_match_id, name_on_paper FROM researcher_papers").fetchall()
    assert links == [(first, "F. Person")]


@pytest.mark.xfail(strict=True, reason="issue #8: the shared paper loses its link")
@pytest.mark.parametrize("status", ["rejected", "suggested"])
def test_a_shared_paper_stays_linked_through_the_other_record(db, api, status):
    api.records = [fake_work(1)]
    person = add_researcher(db)
    first, second = add_match(db, person), add_match(db, person, "A9")
    load_papers(db)
    decision = decide(db, [first], status)
    links = db.execute("SELECT name_match_id, name_on_paper FROM researcher_papers").fetchall()
    assert links == [(second, "Someone Else")]
    assert decision.papers_removed == 0
    # Without either record, nothing supports the link.
    assert decide(db, [second], status).papers_removed == 1
    assert list_papers(db, person) == []


def test_missing_title_abstract_and_author(db, api):
    api.records = [
        fake_work(1, title=None),
        fake_work(2, abstract_inverted_index=None),
        fake_work(3, authorships=[]),
    ]
    add_match(db, add_researcher(db))
    summary = load_papers(db)[0]
    assert (summary.linked, summary.no_title, summary.author_not_shown) == (2, 1, 1)
    papers = db.execute("SELECT openalex_id, abstract FROM papers ORDER BY 1").fetchall()
    assert papers == [("W2", None), ("W3", "FAKE paper")]


# Papers shown while labeling


def test_author_papers_share_the_saved_answer_with_load_papers(db, api):
    api.records = [fake_work(1, title=None), *(fake_work(number) for number in range(2, 9))]
    papers = fetch_author_papers("A1", limit=2)
    assert papers == [
        {"title": "FAKE paper 2", "year": 2020, "url": "https://openalex.org/W2"},
        {"title": "FAKE paper 3", "year": 2020, "url": "https://openalex.org/W3"},
    ]
    assert len(fetch_author_papers("A1")) == 5
    add_match(db, add_researcher(db))
    load_papers(db)
    assert len(api.requests) == 1


@pytest.mark.parametrize("author_id", ["", "A", "W1", "a1", "A1|A2", "A1,x:1", "A1\n", "A١"])
def test_author_papers_refuse_a_strange_id(api, author_id):
    with pytest.raises(ValueError, match="followed by digits"):
        fetch_author_papers(author_id)
    assert api.requests == []


# Paging, the key and spending


def test_a_key_added_later_gets_every_page_and_is_never_stored(db, api, monkeypatch):
    api.records = [fake_work(number) for number in range(5)]
    api.page_size = 2
    add_match(db, add_researcher(db))
    summary = load_papers(db)[0]
    assert (summary.loaded, summary.total) == (2, 5)
    assert "cursor" not in api.requests[0]
    assert "api_key" not in api.requests[0]

    monkeypatch.setenv("OPENALEX_API_KEY", "FAKE-KEY")
    summary = load_papers(db)[0]
    assert (summary.loaded, summary.total) == (5, 5)
    assert [item["cursor"] for item in api.requests[1:]] == ["*", "2", "4"]
    assert {item["api_key"] for item in api.requests[1:]} == {"FAKE-KEY"}

    files = list(data_dir().rglob("*.json"))
    assert len(files) == 4
    assert not any("FAKE-KEY" in file.name + file.read_text() for file in files)
    assert "FAKE-KEY" not in str(rows(db, "sources"))


def test_spending_stops_before_the_limit_and_copies_are_free(db, api):
    api.records = [AUTHOR]
    api.cost = 0.001
    people = [add_researcher(db, f"Fake {word}") for word in ("One", "Two", "Three")]
    first_run = Spending(limit=0.002)
    find_candidates(db, people[0], spending=first_run)
    find_candidates(db, people[1], spending=first_run)
    with pytest.raises(LoaderError, match="spending limit"):
        find_candidates(db, people[2], spending=first_run)
    assert len(api.requests) == 2

    second_run = Spending(limit=0.002)
    for person in people:
        find_candidates(db, person, spending=second_run)
    assert second_run.spent == pytest.approx(0.001)
    assert len(api.requests) == 3


# Command line


def test_commands_save_and_say_what_is_next(saved_db, api, capsys):
    api.records = [AUTHOR]
    add_researcher(saved_db)
    assert main(["candidates"]) == 0
    output = capsys.readouterr().out
    assert "Fake Person: author records found: 1, new: 1." in output
    assert ".venv/bin/python -m loaders.review list" in output

    saved_db.execute("UPDATE name_matches SET status = 'confirmed', decided_at = now()")
    api.records = [fake_work(1), fake_work(2), fake_work(3)]
    api.page_size = 2
    assert main(["papers"]) == 0
    output = capsys.readouterr().out
    assert "Fake Person: papers linked: 2." in output
    assert "Loaded 2 of 3 papers. Add a free OPENALEX_API_KEY to .env to get the rest." in output
    assert len(rows(saved_db, "researcher_papers")) == 2


def test_problems_end_with_one_line_and_exit_code_1(saved_db, monkeypatch, capsys):
    for command in ("candidates", "papers"):
        assert main([command, "--researcher", "999"]) == 1
        assert "no researcher with id 999" in capsys.readouterr().err

    def fail(*args, **kwargs):
        raise FetchError("FAKE failure")

    monkeypatch.setattr(openalex, "fetch_json", fail)
    add_researcher(saved_db)
    assert main(["candidates"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.count("\n") == 1
    assert "FAKE failure" in captured.err
