"""Deciding on matches and papers. Every person, paper and grant here is FAKE."""

import pytest

from loaders.matches import (
    MatchError,
    check_papers,
    decide,
    list_grants,
    list_matches,
    list_papers,
)
from tests.fake_matches import (
    add_grant,
    add_match,
    add_paper,
    add_person,
    count,
    link_paper,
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
    with pytest.raises(MatchError, match="no researcher with id 999"):
        list_matches(db, 999)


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
    assert [paper["id"] for paper in list_papers(db, person)] == [kept_paper]
    assert list_grants(db, person) == []
    assert count(db, "papers") == 2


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


def test_wrong_paper_loses_its_link_and_correct_waits_for_a_reload(db):
    person = add_person(db)
    match = add_match(db, person)
    paper, other = add_paper(db, person, match, "W1"), add_paper(db, person, match, "W2")

    assert check_papers(db, person, [paper], "wrong", "not theirs") == [paper]
    assert [row["id"] for row in list_papers(db, person)] == [other]
    shown = {row["id"]: row for row in list_papers(db, person, show_all=True)}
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
    assert list_papers(db, one) == []
    assert [row["id"] for row in list_papers(db, two)] == [paper]


def test_only_papers_of_this_researcher_can_be_checked(db):
    one, two = add_person(db, "FAKE One"), add_person(db, "FAKE Two")
    mine = add_paper(db, one, add_match(db, one, "A1"), "W1")
    not_mine = add_paper(db, two, add_match(db, two, "A2"), "W2")
    with pytest.raises(MatchError, match=f"id: {not_mine}"):
        check_papers(db, one, [mine, not_mine], "wrong")
    assert count(db, "paper_checks") == 0
    assert count(db, "researcher_papers") == 2
