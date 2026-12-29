"""Checking matches and papers by eye. Every person, paper and grant here is FAKE."""

from datetime import UTC, datetime

import pytest
from psycopg.types.json import Jsonb

from loaders.review import (
    ReviewError,
    check_papers,
    decide,
    evidence_lines,
    find_grants,
    find_matches,
    find_papers,
    main,
    printable,
    show_matches,
    year_ranges,
)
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


# Showing matches


def test_find_matches_filters_and_keeps_id_order(db):
    one, two = add_person(db), add_person(db, "FAKE Other")
    first = add_match(db, two, "A1")
    second = add_match(db, one, "A2")
    third = add_match(db, one, "5", system="nsf")
    # A high score must not move a match up.
    db.execute("UPDATE name_matches SET score = 0.9 WHERE id = %s", (third,))
    assert [match["id"] for match in find_matches(db)] == [second, third, first]
    assert [match["id"] for match in find_matches(db, one, system="nsf")] == [third]
    assert find_matches(db, status="confirmed") == []
    with pytest.raises(ReviewError, match="no researcher with id 999"):
        find_matches(db, 999)


def test_list_groups_by_researcher_and_shows_a_score_only_if_there_is_one(db, capsys):
    person = add_person(db)
    add_match(db, person, "A1")
    scored = add_match(db, person, "A2")
    db.execute("UPDATE name_matches SET score = 0.5 WHERE id = %s", (scored,))
    show_matches(find_matches(db), "suggested")
    output = capsys.readouterr().out
    assert output.count("=== Researcher") == 1
    assert output.count("Score:") == 1
    assert "https://example.org/A1" in output
    assert "loaders.review confirm ID" in output


def test_openalex_evidence_is_readable():
    schools = [{"name": f"FAKE School {year}", "years": [year]} for year in range(2001, 2011)]
    lines = evidence_lines(
        "openalex",
        {"other_names": ["F. P."], "orcid": None, "works_count": 0, "topics": ["FAKE topic"],
         "schools": [{"name": "FAKE Undated", "years": []}, *schools]},
    )
    assert lines[:4] == [
        "Other names: F. P.", "ORCID: not given", "Number of papers: 0", "Topics: FAKE topic"
    ]
    assert lines[5] == "  FAKE School 2010 (2010)"
    assert lines[-1] == "  and 3 more"
    assert evidence_lines("openalex", {})[-1] == "Schools: not given"


def test_nsf_evidence_names_everyone():
    people = [f"FAKE {number}" for number in range(10)]
    lines = evidence_lines(
        "nsf",
        {"role": "co-lead", "award_title": "FAKE award", "school": "FAKE University",
         "starts_on": "2020-01-01", "ends_on": None, "investigators": people},
    )
    assert lines == [
        "Award title: FAKE award", "Role: co-lead", "School: FAKE University",
        "Dates: 2020-01-01 to not given", f"Everyone on it: {', '.join(people)}",
    ]


def test_year_ranges():
    assert year_ranges([2019, 2023, 2020, 2021, 2020]) == "2023, 2019 to 2021"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("\x1b[31mFAKE\x1b[0m", "FAKE"),
        ("\x1b]0;new title\x07FAKE", "FAKE"),
        ("FA\x9b\x08\u202eKE", "FAKE"),
        ("FAKE\nMatch 9\r\tline", "FAKE Match 9  line"),
        ("  José 中文 A&T", "  José 中文 A&T"),
    ],
)
def test_hidden_characters_are_removed(text, expected):
    assert printable(text) == expected


# Deciding on matches


def test_confirm_and_undo(db):
    match = add_match(db, add_person(db))
    decide(db, [match], "confirmed")
    query = "SELECT status, decided_at IS NULL FROM name_matches"
    assert db.execute(query).fetchone() == ("confirmed", False)
    decide(db, [match, match], "confirmed")  # repeating is fine
    decide(db, [match], "suggested")
    assert db.execute(query).fetchone() == ("suggested", True)


@pytest.mark.parametrize("status", ["rejected", "suggested"])
def test_reject_and_undo_remove_only_links_from_that_match(db, status):
    person = add_person(db)
    match, kept = add_match(db, person, "A1"), add_match(db, person, "A2")
    award = add_match(db, person, "5", system="nsf")
    decide(db, [match, kept, award], "confirmed")
    add_paper(db, person, match, "W1")
    kept_paper = add_paper(db, person, kept, "W2")
    add_grant(db, person, award)

    decision = decide(db, [match, award], status)
    assert (decision.papers_removed, decision.grants_removed) == (1, 1)
    assert statuses(db) == [status, "confirmed", status]
    assert [paper["id"] for paper in find_papers(db, person)] == [kept_paper]
    assert find_grants(db, person) == []
    assert count(db, "papers") == 2


@pytest.mark.parametrize("status", ["confirmed", "rejected", "suggested"])
def test_one_wrong_id_changes_nothing(db, status):
    match = add_match(db, add_person(db))
    decide(db, [match], "confirmed" if status != "confirmed" else "rejected")
    before = statuses(db)
    with pytest.raises(ReviewError, match="Nothing was changed. No match with id: 99999999999"):
        decide(db, [match, 99999999999], status)
    assert statuses(db) == before


def test_one_openalex_author_cannot_have_two_owners(db):
    one = add_match(db, add_person(db, "FAKE One"), "A1")
    two = add_match(db, add_person(db, "FAKE Two"), "A1")
    with pytest.raises(ReviewError, match="Confirm only one"):
        decide(db, [one, two], "confirmed")
    decide(db, [one], "confirmed")
    with pytest.raises(ReviewError, match=rf"already confirmed for FAKE One \(match {one}\)"):
        decide(db, [two], "confirmed")
    assert statuses(db) == ["confirmed", "suggested"]


def test_two_people_can_share_an_nsf_award(db):
    one = add_match(db, add_person(db, "FAKE One"), "5", system="nsf")
    two = add_match(db, add_person(db, "FAKE Two"), "5", system="nsf")
    decide(db, [one, two], "confirmed")
    assert statuses(db) == ["confirmed", "confirmed"]


# Checking papers


def test_wrong_paper_loses_its_link_and_correct_waits_for_a_reload(db):
    person = add_person(db)
    match = add_match(db, person)
    paper, other = add_paper(db, person, match, "W1"), add_paper(db, person, match, "W2")

    assert check_papers(db, person, [paper], "wrong", "not theirs") == [paper]
    assert [row["id"] for row in find_papers(db, person)] == [other]
    shown = {row["id"]: row for row in find_papers(db, person, show_all=True)}
    assert (shown[paper]["verdict"], shown[paper]["note"]) == ("wrong", "not theirs")
    assert not shown[paper]["linked"]

    # Same verdict keeps the note. The other verdict drops it.
    check_papers(db, person, [paper], "wrong")
    assert db.execute("SELECT note FROM paper_checks").fetchall() == [("not theirs",)]
    assert check_papers(db, person, [paper], "correct") == [paper]
    assert db.execute("SELECT verdict, note FROM paper_checks").fetchall() == [("correct", None)]
    link_paper(db, person, match, paper)
    assert check_papers(db, person, [paper, paper], "correct") == []


def test_wrong_paper_stays_with_the_other_researcher(db):
    one, two = add_person(db, "FAKE One"), add_person(db, "FAKE Two")
    paper = add_paper(db, one, add_match(db, one, "A1"))
    link_paper(db, two, add_match(db, two, "A2"), paper)
    check_papers(db, one, [paper], "wrong")
    assert find_papers(db, one) == []
    assert [row["id"] for row in find_papers(db, two)] == [paper]


def test_only_papers_of_this_researcher_can_be_checked(db):
    one, two = add_person(db, "FAKE One"), add_person(db, "FAKE Two")
    mine = add_paper(db, one, add_match(db, one, "A1"), "W1")
    not_mine = add_paper(db, two, add_match(db, two, "A2"), "W2")
    with pytest.raises(ReviewError, match=f"id: {not_mine}"):
        check_papers(db, one, [mine, not_mine], "wrong")
    assert count(db, "paper_checks") == 0
    assert count(db, "researcher_papers") == 2


# The command line


def test_commands_from_list_to_reject(saved_db, capsys):
    person = add_person(saved_db)
    match = add_match(saved_db, person, name="\x1b[2JF. Person")
    main(["list"])
    output = capsys.readouterr().out
    assert f"Match {match} (suggested): F. Person" in output
    assert "\x1b" not in output

    main(["confirm", str(match)])
    assert f"loaders.openalex papers --researcher {person}" in capsys.readouterr().out
    paper = add_paper(saved_db, person, match, title="FAKE \x1b[31mpaper")
    main(["papers", str(person)])
    output = capsys.readouterr().out
    assert f"Paper {paper} (2020): FAKE paper" in output
    assert "School on the paper: FAKE University" in output

    main(["paper-wrong", str(person), str(paper), "--note", "FAKE note"])
    main(["papers", str(person), "--all"])
    output = capsys.readouterr().out
    assert "Checked: wrong" in output and "Note: FAKE note" in output
    main(["paper-correct", str(person), str(paper)])
    assert f"loaders.openalex papers --researcher {person}" in capsys.readouterr().out

    link_paper(saved_db, person, match, paper)
    main(["reject", str(match)])
    assert "Links removed. Papers: 1. Grants: 0." in capsys.readouterr().out
    assert statuses(saved_db) == ["rejected"]
    assert count(saved_db, "researcher_papers") == 0


def test_grants_command_and_shared_paper_reminder(saved_db, capsys):
    person = add_person(saved_db)
    award = add_match(saved_db, person, "5", system="nsf")
    main(["confirm", str(award)])
    assert f"loaders.nsf grants --researcher {person}" in capsys.readouterr().out
    add_grant(saved_db, person, award)
    main(["grants", str(person)])
    output = capsys.readouterr().out
    assert "FAKE grant" in output and "Role: lead" in output
    assert "Dates: 2020-01-01 to not given" in output

    one, two = add_match(saved_db, person, "A1"), add_match(saved_db, person, "A2")
    main(["confirm", str(one), str(two)])
    add_paper(saved_db, person, one)
    capsys.readouterr()
    main(["undo", str(one)])
    assert "another confirmed OpenAlex author" in capsys.readouterr().out


@pytest.mark.parametrize(
    "command",
    [["confirm", "999"], ["undo", "999"], ["list", "--researcher", "999"], ["papers", "999"],
     ["grants", "999"], ["paper-wrong", "999", "1"]],
)
def test_unknown_ids_end_with_one_line(saved_db, command):
    # Python prints a text exit code as one line and ends with code 1.
    with pytest.raises(SystemExit) as stopped:
        main(command)
    assert "999" in stopped.value.code and "\n" not in stopped.value.code


def test_every_id_must_be_typed(capsys):
    for command in (["confirm"], ["confirm", "all"], ["confirm", "--all"]):
        with pytest.raises(SystemExit):
            main(command)
