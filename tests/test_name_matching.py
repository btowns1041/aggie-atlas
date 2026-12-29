"""Brandon fills this in during Phase 3. The people are FAKE.

The skipped tests describe what goes in and what should come out. Remove a skip
when you are ready to work on that test.
"""

import pytest

from name_matching.scoring import OutsideRecord, Person, score_name_match

PERSON = Person(name="Zed Fakeman", department="Computer Science")
not_written = pytest.mark.skip(reason="Phase 3: Brandon writes score_name_match")


def author(name, **evidence):
    """A FAKE OpenAlex author. Missing evidence is None or [], as in real records."""
    empty = {"other_names": [], "orcid": None, "works_count": None, "topics": [], "schools": []}
    return OutsideRecord(system="openalex", name=name, evidence=empty | evidence)


def award(name, **evidence):
    """A FAKE person on an NSF award."""
    empty = {
        "role": "lead", "award_title": None, "school": None, "starts_on": None,
        "ends_on": None, "investigators": [name], "nsf_person_id": None,
    }
    return OutsideRecord(system="nsf", name=name, evidence=empty | evidence)


@not_written
@pytest.mark.parametrize("record", [author("Zed Fakeman"), award("Zed Fakeman"), author("")])
def test_score_is_between_0_and_1_even_with_no_evidence(record):
    assert 0 <= score_name_match(PERSON, record) <= 1


@not_written
def test_the_same_input_always_gives_the_same_score():
    record = author("Z. Fakeman")
    assert score_name_match(PERSON, record) == score_name_match(PERSON, record)


@not_written
def test_the_same_name_scores_above_an_unrelated_name():
    same = score_name_match(PERSON, author("Zed Fakeman"))
    unrelated = score_name_match(PERSON, author("Quinn Testley"))
    assert same > unrelated


@not_written
def test_capital_letters_do_not_change_the_score():
    normal = score_name_match(PERSON, author("Zed Fakeman"))
    assert score_name_match(PERSON, author("ZED FAKEMAN")) == normal
