"""Adding a researcher by hand. Every person here is FAKE."""

from datetime import UTC, datetime, timedelta

import pytest

from loaders.add_researcher import add_researcher, main, read_time

READ_AT = datetime(2026, 1, 2, tzinfo=UTC)
PAGE = "https://example.edu/fake-faculty"


def add(db, name="FAKE Person", department="FAKE Science", url=PAGE, at=READ_AT, **more):
    return add_researcher(db, name, department, url, at, **more)


def test_saves_the_person_with_their_source(db):
    researcher_id = add(db, name="  FAKE \n  Person ", profile_url="https://example.edu/fake")
    row = db.execute(
        "SELECT r.name, r.department, r.profile_url, r.takes_undergrads, s.url, s.fetched_at"
        " FROM researchers r JOIN sources s ON s.id = r.source_id WHERE r.id = %s",
        (researcher_id,),
    ).fetchone()
    assert row == (
        "FAKE Person", "FAKE Science", "https://example.edu/fake", "unknown", PAGE, READ_AT
    )


def test_running_again_updates_the_same_row(db):
    first = add(db, profile_url="https://example.edu/fake")
    db.execute(
        "UPDATE researchers SET takes_undergrads = 'yes', takes_undergrads_source_id = source_id"
    )
    assert add(db, name="FAKE  Person", url="https://example.edu/fake-new") == first
    rows = db.execute(
        "SELECT r.profile_url, r.takes_undergrads, s.url"
        " FROM researchers r JOIN sources s ON s.id = r.source_id"
    ).fetchall()
    assert rows == [("https://example.edu/fake", "yes", "https://example.edu/fake-new")]

    add(db, profile_url="https://example.edu/fake-2")
    assert db.execute("SELECT profile_url FROM researchers").fetchall() == [
        ("https://example.edu/fake-2",)
    ]


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "  "},
        {"department": ""},
        {"name": "fake@example.edu"},
        {"department": "FAKE @ Science"},
        {"url": "ftp://example.edu"},
        {"url": "https://"},
        {"url": "https://example.edu/a b"},
        {"profile_url": "javascript:alert(1)"},
        {"profile_url": ""},
        {"source_name": " "},
        {"at": datetime(2026, 1, 2)},
        {"at": datetime.now(UTC) + timedelta(days=2)},
    ],
)
def test_refuses_bad_input(db, bad):
    with pytest.raises(ValueError):
        add(db, **bad)
    assert db.execute("SELECT count(*) FROM researchers").fetchone() == (0,)


def test_reads_dates():
    assert read_time("2026-01-02") == datetime(2026, 1, 2).astimezone()
    assert read_time("2026-01-02T03:04:05+00:00") == datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    with pytest.raises(ValueError, match="not a date"):
        read_time("yesterday")


def command(fetched_on: str) -> list[str]:
    return ["--name", "FAKE Person", "--department", "FAKE Science", "--source-url", PAGE,
            "--fetched-on", fetched_on]


def test_command_saves_and_prints_next_steps(saved_db, capsys):
    main(command("2026-01-02"))
    researcher_id = saved_db.execute("SELECT id FROM researchers").fetchone()[0]
    output = capsys.readouterr().out
    assert f"id is {researcher_id}." in output
    assert f"loaders.openalex candidates --researcher {researcher_id}" in output
    assert f"loaders.nsf candidates --researcher {researcher_id}" in output


def test_command_refuses_a_future_date_in_one_line(saved_db):
    with pytest.raises(SystemExit, match="in the future"):
        main(command("2999-01-01"))
    assert saved_db.execute("SELECT count(*) FROM sources").fetchone() == (0,)
