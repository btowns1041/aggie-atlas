"""Saving, importing and linking. Every company, person and paper here is FAKE."""

from datetime import UTC, date, datetime

import pytest

from internships import import_csv, store
from internships.validate import CompanyEntry
from loaders.sources import save_source

TODAY = date(2026, 12, 29)
HEADER = "name,majors,topics,job_page_url,source_url,last_checked_on\n"
ROW = "FAKE Widgets,CS; Art,Robotics,https://w.example/jobs,https://fair.example/a,2026-12-01\n"


def entry(name="FAKE Widgets", **changes):
    values = {
        "majors": ("Computer Science",),
        "topics": ("Robotics",),
        "job_page_url": "https://widgets.example/jobs",
        "source_url": "https://fair.example/list",
        "last_checked_on": date(2026, 12, 1),
    }
    return CompanyEntry(name=name, **{**values, **changes})


def add_paper(conn, professor, title, topics, year=2025):
    """A FAKE paper by a FAKE professor, with everything the tables need."""
    now = datetime(2026, 12, 1, tzinfo=UTC)
    source = save_source(conn, f"https://papers.example/{title}", "FAKE papers", now)
    researcher = conn.execute(
        "INSERT INTO researchers (name, department, source_id) VALUES (%s, 'FAKE Dept', %s)"
        " ON CONFLICT (name, department) DO UPDATE SET name = EXCLUDED.name RETURNING id",
        (professor, source),
    ).fetchone()[0]
    match = conn.execute(
        "INSERT INTO name_matches (researcher_id, outside_system, outside_id, outside_name,"
        " status, decided_at, source_id) VALUES (%s, 'openalex', %s, %s, 'confirmed', now(), %s)"
        " ON CONFLICT (researcher_id, outside_system, outside_id)"
        " DO UPDATE SET outside_name = EXCLUDED.outside_name RETURNING id",
        (researcher, f"FAKE-{professor}", professor, source),
    ).fetchone()[0]
    paper = conn.execute(
        "INSERT INTO papers (openalex_id, title, year, source_id) VALUES (%s, %s, %s, %s)"
        " RETURNING id",
        (f"FAKE-{title}", title, year, source),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO researcher_papers (researcher_id, paper_id, name_match_id)"
        " VALUES (%s, %s, %s)",
        (researcher, paper, match),
    )
    for topic in topics:
        conn.execute("INSERT INTO topics (name) VALUES (%s) ON CONFLICT DO NOTHING", (topic,))
        conn.execute(
            "INSERT INTO paper_topics (paper_id, topic_id)"
            " SELECT %s, id FROM topics WHERE name = %s",
            (paper, topic),
        )


def write_csv(tmp_path, *rows):
    path = tmp_path / "fake.csv"
    path.write_text(HEADER + "".join(rows), encoding="utf-8")
    return path


def count(conn, table):
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_an_entry_is_stale_only_after_60_days():
    assert not store.is_stale(date(2026, 10, 30), TODAY)
    assert store.is_stale(date(2026, 10, 29), TODAY)


def test_importing_twice_changes_nothing(db, tmp_path, capsys):
    path = write_csv(tmp_path, ROW)

    assert import_csv.run(db, path, TODAY) == 0
    assert import_csv.run(db, path, TODAY) == 0

    assert "Unchanged: 1" in capsys.readouterr().out
    assert [count(db, t) for t in ("companies", "majors", "company_majors")] == [1, 2, 2]


def test_a_corrected_row_updates_the_entry(db, tmp_path, capsys):
    import_csv.run(db, write_csv(tmp_path, ROW), TODAY)
    import_csv.run(db, write_csv(tmp_path, ROW.replace("CS; Art", "Biology")), TODAY)

    assert "Updated: 1" in capsys.readouterr().out
    assert store.list_companies(db, TODAY)[0]["majors"] == ["Biology"]


def test_an_old_file_cannot_undo_a_newer_check(db, tmp_path, capsys):
    path = write_csv(tmp_path, ROW)
    import_csv.run(db, path, TODAY)
    store.mark_checked(db, store.list_companies(db, TODAY)[0]["id"], TODAY)

    import_csv.run(db, path, TODAY)

    assert "Skipped as older: 1" in capsys.readouterr().out
    assert store.list_companies(db, TODAY)[0]["last_checked_on"] == TODAY


def test_bad_rows_are_reported_and_good_ones_saved(db, tmp_path, capsys):
    path = write_csv(tmp_path, ROW, ROW.replace("https://w.example/jobs", "javascript:alert(1)"))

    assert import_csv.run(db, path, TODAY) == 1

    output = capsys.readouterr().out
    assert "Line 3" in output and "job_page_url must start with" in output
    assert count(db, "companies") == 1


def test_check_reports_topics_and_saves_nothing(db, tmp_path, capsys):
    add_paper(db, "FAKE Prof", "One", ["Robotics and Control"])
    path = write_csv(tmp_path, ROW.replace("Robotics", "robotics; Pottery"))

    import_csv.run(db, path, TODAY, check_only=True)

    output = capsys.readouterr().out
    assert "'robotics': did you mean Robotics and Control?" in output
    assert "'Pottery': matches nothing" in output
    assert count(db, "companies") == 0


def test_the_command_saves_and_reports_failure(saved_db, tmp_path, capsys):
    assert import_csv.main([str(write_csv(tmp_path, ROW))]) == 0
    assert count(saved_db, "companies") == 1
    assert import_csv.main([str(tmp_path / "missing.csv")]) == 1
    (tmp_path / "wrong.csv").write_text("a,b\n1,2\n")
    assert import_csv.main([str(tmp_path / "wrong.csv")]) == 1
    assert "Nothing was saved" in capsys.readouterr().err


def test_names_differing_only_in_capitals_are_the_same_company(db):
    first = store.save_company(db, entry())

    with pytest.raises(store.NameTaken):
        store.save_company(db, entry("fake widgets"))
    assert store.save_company(db, entry("fake WIDGETS"), first) == first


def test_editing_a_missing_company_fails(db):
    with pytest.raises(LookupError):
        store.save_company(db, entry(), 999)


def test_a_source_keeps_its_name_and_date_when_only_the_check_date_moves(db):
    save_source(db, "https://fair.example/list", "FAKE fair", datetime(2026, 11, 1, tzinfo=UTC))
    company = store.save_company(db, entry())
    store.save_company(db, entry(last_checked_on=TODAY), company)

    name, read_on = db.execute("SELECT name, fetched_at::date FROM sources").fetchone()
    assert (name, read_on) == ("FAKE fair", date(2026, 12, 1))


def test_a_mistyped_topic_never_becomes_a_suggestion(db):
    store.save_company(db, entry(topics=("Robotiks",)))

    assert store.paper_topic_names(db) == []


def test_a_typed_topic_uses_the_name_on_the_papers(db):
    # The company came first, so its own "robotics" row already exists.
    company = store.save_company(db, entry(topics=("robotics",)))
    add_paper(db, "FAKE Prof", "One", ["Robotics"])
    assert store.labs_sharing_a_topic(db, company) == []

    store.save_company(db, entry(topics=("robotics",)), company)

    assert len(store.labs_sharing_a_topic(db, company)) == 1


def test_filters(db):
    store.save_company(db, entry("FAKE B", majors=("Biology",), topics=("Cells",)))
    store.save_company(db, entry("FAKE A", majors=("Computer Science",)))
    store.save_company(db, entry("FAKE C", majors=("all majors",), topics=()))
    choices = store.filter_choices(db)
    major = {row["name"]: row["id"] for row in choices["majors"]}
    topic = {row["name"]: row["id"] for row in choices["topics"]}

    def names(**filters):
        return [row["name"] for row in store.list_companies(db, TODAY, **filters)]

    assert names() == ["FAKE A", "FAKE B", "FAKE C"]
    assert names(major_id=major["Biology"]) == ["FAKE B", "FAKE C"]
    assert names(topic_id=topic["Cells"]) == ["FAKE B"]
    assert names(major_id=major["Computer Science"], topic_id=topic["Cells"]) == []


def test_a_company_with_no_majors_listed_is_not_hidden_by_the_filter(db):
    store.save_company(db, entry("FAKE A", majors=("Biology",)))
    store.save_company(db, entry("FAKE B", majors=("Art",)))
    store.save_company(db, entry("FAKE C", majors=()))
    biology = next(m["id"] for m in store.filter_choices(db)["majors"] if m["name"] == "Biology")
    found = store.list_companies(db, TODAY, major_id=biology)
    assert [(c["name"], c["majors"]) for c in found] == [("FAKE A", ["Biology"]), ("FAKE C", [])]


def test_labs_come_with_the_shared_topic_and_papers(db):
    add_paper(db, "FAKE Zed", "Z1", ["Robotics", "Cells"])
    for number, year in enumerate((2020, 2024, None, 2022)):
        add_paper(db, "FAKE Amy", f"A{number}", ["Robotics"], year)
    add_paper(db, "FAKE Other", "O1", ["Pottery"])
    company = store.save_company(db, entry(topics=("Robotics", "Cells")))

    labs = store.labs_sharing_a_topic(db, company)

    assert [lab["name"] for lab in labs] == ["FAKE Amy", "FAKE Zed"]
    amy = labs[0]
    assert amy["takes_undergrads"] == "unknown"
    assert amy["shared_topics"][0]["paper_count"] == 4
    assert [paper["year"] for paper in amy["shared_topics"][0]["papers"]] == [2024, 2022, 2020]
    assert [topic["name"] for topic in labs[1]["shared_topics"]] == ["Cells", "Robotics"]
