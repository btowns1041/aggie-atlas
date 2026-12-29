"""Deciding on matches and papers. Every person, paper and grant here is FAKE."""

from datetime import UTC, datetime

import pytest
from psycopg.errors import LockNotAvailable

from db.connection import connect
from loaders.matches import (
    MatchError,
    check_papers,
    decide,
    link_papers,
    list_grants,
    list_matches,
    list_papers,
    list_progress,
    suggest,
)
from loaders.sources import save_source
from tests.fake_matches import (
    add_grant,
    add_match,
    add_paper,
    add_person,
    count,
    statuses,
)


def test_list_matches_filters_and_keeps_id_order(db):
    one, two = add_person(db), add_person(db, "FAKE Other")
    first = add_match(db, two, "A1")
    second = add_match(db, one, "A2")
    third = add_match(db, one, "5", system="nsf")
    # A high score must not move a match up.
    db.execute("UPDATE name_matches SET score = 0.9 WHERE id = %s", (third,))
    assert [match["id"] for match in list_matches(db)] == [second, third, first]
    assert [match["id"] for match in list_matches(db, one, system="nsf")] == [third]
    assert list_matches(db, status="confirmed") == []
    decide(db, [first], "rejected")
    shown = [(match["id"], match["status"]) for match in list_matches(db, status=None)]
    assert shown == [(second, "suggested"), (third, "suggested"), (first, "rejected")]


def test_an_older_answer_does_not_replace_newer_evidence(db):
    person = add_person(db)
    old, new = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 2, 1, tzinfo=UTC)

    def save(name, fetched_at):
        source = save_source(db, "https://example.org/A1", "FAKE source", fetched_at)
        return suggest(db, person, "openalex", "A1", name, {}, source, fetched_at)

    assert [save("New", new), save("Old", old), save("Newest", new)] == [True, False, False]
    assert [match["outside_name"] for match in list_matches(db)] == ["Newest"]


@pytest.mark.parametrize("read", [list_matches, list_papers, list_grants])
def test_an_unknown_researcher_is_an_error_and_not_an_empty_list(db, read):
    with pytest.raises(MatchError, match="no researcher with id 999"):
        read(db, 999)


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
def test_reject_and_undo_remove_only_what_nothing_else_supports(db, status):
    person = add_person(db)
    match = add_match(db, person, "A1", status="confirmed")
    kept = add_match(db, person, "A2", status="confirmed")
    award = add_match(db, person, "5", system="nsf", status="confirmed")
    alone = add_paper(db, match, "W1")
    kept_paper = add_paper(db, kept, "W2")
    shared = add_paper(db, match, "W3")
    link_papers(db, kept, {shared: ("K. Person", None)})
    grant = add_grant(db, person, "5")

    expected = {
        row["id"]: (row["papers_to_remove"], row["grants_to_remove"])
        for row in list_matches(db, status=None)
    }
    assert expected == {match: (1, 0), kept: (1, 0), award: (0, 1)}
    decision = decide(db, [match, award], status)
    assert (decision.papers_removed, decision.grants_removed) == (1, 1)
    assert statuses(db) == [status, "confirmed", status]
    papers = {paper["id"]: paper["name_on_paper"] for paper in list_papers(db, person)}
    assert papers == {kept_paper: "F. Person", shared: "K. Person"}
    assert list_grants(db, person) == []
    assert count(db, "papers") == 3

    # Changing your mind brings them back without loading again.
    decide(db, [match, award], "confirmed")
    assert [row["id"] for row in list_grants(db, person)] == [grant]
    assert {paper["id"] for paper in list_papers(db, person)} == {alone, kept_paper, shared}


def test_papers_of_an_undecided_match_wait_for_a_yes(db):
    person = add_person(db)
    match = add_match(db, person)
    paper = add_paper(db, match)
    assert list_papers(db, person) == []
    decide(db, [match], "confirmed")
    assert [row["id"] for row in list_papers(db, person)] == [paper]


def test_a_decision_waits_for_a_load_that_is_still_running(saved_db):
    person = add_person(saved_db)
    match = add_match(saved_db, person, status="confirmed")
    paper = add_paper(saved_db, match)
    with connect() as loading, connect() as deciding:
        link_papers(loading, match, {paper: ("F. Person", None)})
        deciding.execute("SET lock_timeout = '50ms'")
        with pytest.raises(LockNotAvailable):
            decide(deciding, [match], "rejected")


def test_nothing_is_saved_until_the_caller_commits(saved_db):
    person = add_person(saved_db)
    match = add_match(saved_db, person)
    paper = add_paper(saved_db, match)
    with connect() as conn:
        decide(conn, [match], "confirmed")
        conn.rollback()
        link_papers(conn, match, {paper: ("New Name", None)})
        conn.rollback()
    assert statuses(saved_db) == ["suggested"]
    names = saved_db.execute("SELECT name_on_paper FROM match_papers").fetchall()
    assert names == [("F. Person",)]


@pytest.mark.parametrize("status", ["confirmed", "rejected", "suggested"])
def test_one_wrong_id_changes_nothing(db, status):
    match = add_match(db, add_person(db))
    decide(db, [match], "confirmed" if status != "confirmed" else "rejected")
    before = statuses(db)
    with pytest.raises(MatchError, match="Nothing was changed. No match with id: 99999999999"):
        decide(db, [match, 99999999999], status)
    assert statuses(db) == before


def test_one_openalex_author_cannot_have_two_owners(db):
    one = add_match(db, add_person(db, "FAKE One"), "A1")
    two = add_match(db, add_person(db, "FAKE Two"), "A1")
    with pytest.raises(MatchError, match="Confirm only one"):
        decide(db, [one, two], "confirmed")
    decide(db, [one], "confirmed")
    with pytest.raises(MatchError, match=rf"already confirmed for FAKE One \(match {one}\)"):
        decide(db, [two], "confirmed")
    assert statuses(db) == ["confirmed", "suggested"]


def test_two_people_can_share_an_nsf_award(db):
    one = add_match(db, add_person(db, "FAKE One"), "5", system="nsf")
    two = add_match(db, add_person(db, "FAKE Two"), "5", system="nsf")
    decide(db, [one, two], "confirmed")
    assert statuses(db) == ["confirmed", "confirmed"]


# Checking papers


def test_wrong_paper_loses_its_link_and_correct_brings_it_back(db):
    person = add_person(db)
    match = add_match(db, person, status="confirmed")
    paper, other = add_paper(db, match, "W1"), add_paper(db, match, "W2")

    assert check_papers(db, person, [paper], "wrong", "not theirs") == [paper]
    assert [row["id"] for row in list_papers(db, person)] == [other]
    shown = {row["id"]: row for row in list_papers(db, person, show_all=True)}
    assert (shown[paper]["verdict"], shown[paper]["note"]) == ("wrong", "not theirs")
    assert not shown[paper]["linked"]

    # Same verdict keeps the note. The other verdict drops it.
    check_papers(db, person, [paper], "wrong")
    assert db.execute("SELECT note FROM paper_checks").fetchall() == [("not theirs",)]
    # Changing another decision must not bring a wrong paper back.
    decide(db, [match], "rejected")
    decide(db, [match], "confirmed")
    assert [row["id"] for row in list_papers(db, person)] == [other]

    assert check_papers(db, person, [paper, paper], "correct") == []
    assert db.execute("SELECT verdict, note FROM paper_checks").fetchall() == [("correct", None)]
    decide(db, [match], "rejected")
    assert check_papers(db, person, [paper], "correct") == [paper]


def test_progress_counts_the_papers_that_can_be_checked(db):
    person, new = add_person(db), add_person(db, "FAKE New")
    match = add_match(db, person, "A1", status="confirmed")
    add_match(db, person, "A2")
    paper = add_paper(db, match, "W1")
    add_paper(db, match, "W2")
    check_papers(db, person, [paper], "wrong")  # not linked now, but still counted

    names = ("researcher_id", "matches_decided", "matches_total", "papers_checked", "papers_total")
    progress = [tuple(row[name] for name in names) for row in list_progress(db)]
    assert progress == [(person, 1, 2, 1, 2), (new, 0, 0, 0, 0)]
    assert len(list_papers(db, person, show_all=True)) == 2


def test_wrong_paper_stays_with_the_other_researcher(db):
    one, two = add_person(db, "FAKE One"), add_person(db, "FAKE Two")
    paper = add_paper(db, add_match(db, one, "A1", status="confirmed"))
    link_papers(db, add_match(db, two, "A2", status="confirmed"), {paper: ("F. Person", None)})
    check_papers(db, one, [paper], "wrong")
    assert list_papers(db, one) == []
    assert [row["id"] for row in list_papers(db, two)] == [paper]


def test_only_papers_of_this_researcher_can_be_checked(db):
    one, two = add_person(db, "FAKE One"), add_person(db, "FAKE Two")
    mine = add_paper(db, add_match(db, one, "A1", status="confirmed"), "W1")
    not_mine = add_paper(db, add_match(db, two, "A2", status="confirmed"), "W2")
    with pytest.raises(MatchError, match=f"id: {not_mine}"):
        check_papers(db, one, [mine, not_mine], "wrong")
    assert count(db, "paper_checks") == 0
    assert count(db, "researcher_papers") == 2
