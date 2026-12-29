"""The review command. Every person, paper and grant here is FAKE."""

import pytest

from loaders.matches import list_matches
from loaders.review import evidence_lines, main, printable, show_matches, year_ranges
from tests.fake_matches import (
    add_grant,
    add_match,
    add_paper,
    add_person,
    count,
    link_paper,
    statuses,
)

# Showing matches


def test_list_groups_by_researcher_and_shows_a_score_only_if_there_is_one(db, capsys):
    person = add_person(db)
    add_match(db, person, "A1")
    scored = add_match(db, person, "A2")
    db.execute("UPDATE name_matches SET score = 0.5 WHERE id = %s", (scored,))
    show_matches(list_matches(db), "suggested")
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
