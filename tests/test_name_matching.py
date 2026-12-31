"""The name matching score. The people are FAKE."""

import pytest

from matching.scoring import OutsideRecord, Person, compare_names, score_name_match

PERSON = Person(name="Zed Fakeman", department="Computer Science")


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


@pytest.mark.parametrize("record", [author("Zed Fakeman"), award("Zed Fakeman"), author("")])
def test_score_is_between_0_and_1_even_with_no_evidence(record):
    assert 0 <= score_name_match(PERSON, record) <= 1


def test_the_same_input_always_gives_the_same_score():
    record = author("Z. Fakeman")
    assert score_name_match(PERSON, record) == score_name_match(PERSON, record)


def test_the_same_name_scores_above_an_unrelated_name():
    same = score_name_match(PERSON, author("Zed Fakeman"))
    unrelated = score_name_match(PERSON, author("Quinn Testley"))
    assert same > unrelated


def test_capital_letters_do_not_change_the_score():
    normal = score_name_match(PERSON, author("Zed Fakeman"))
    assert score_name_match(PERSON, author("ZED FAKEMAN")) == normal


@pytest.mark.parametrize(
    ("ours", "theirs"),
    [
        ("Zed Fakeman", "Fakeman, Zed"),
        ("Zed Fakeman", "Zed Q. Fakeman"),
        ("Zed Fakeman", "Zed Fakeman Jr."),
        ("Zed Fakeman", "Zed Fakeman, Ph.D."),
        ("Zed Q. Fakeman", "Zed Fakeman, M.D."),
        ("Zed Q. Fakeman", "Zed Quill Fakeman"),
        ("Zoe O'Fake", "Zo\u00eb O\u2019Fake"),
        ("Zedhong Fakeman", "Zed-Hong Fakeman"),
        ("Zedhong Fakeman", "Zed Hong Fakeman"),
    ],
)
def test_other_ways_to_write_the_same_name_get_full_marks(ours, theirs):
    assert compare_names(ours, theirs) == compare_names(theirs, ours) == 1


def test_less_certain_names_score_lower():
    names = [
        "Zed Fakeman",  # the same
        "Fakeman Zed",  # swapped, without a comma
        "Anna Zed Fakeman",  # one given name in common
        "Zedekiah Fakeman",  # may be a short form
        "Z. Fakeman",  # only an initial
        "Fakeman",  # no first name
        "Quinn Fakeman",  # another first name
        "Zed Testley",  # another last name
    ]
    scores = [compare_names("Zed Fakeman", name) for name in names]
    assert scores == sorted(scores, reverse=True)
    assert len(set(scores)) == len(scores)


@pytest.mark.parametrize(
    ("ours", "theirs"),
    [
        ("Zedhong Fakeman", "Zeddong Fakeman"),  # one letter apart is another name
        ("Zed A. Fakeman", "Zed B. Fakeman"),
        ("Zed A. Fakeman", "Quinn A. Fakeman"),  # a middle initial is not enough
        ("Zed Fakeman", "Q. Fakeman"),
    ],
)
def test_names_that_disagree_score_below_an_initial_that_fits(ours, theirs):
    assert compare_names(ours, theirs) < compare_names("Zed Fakeman", "Z. Fakeman")


def test_half_of_a_double_last_name_counts_for_less():
    assert 0 < compare_names("Zed Fakeman", "Zed Fakeman-Testley") < 1


def test_another_spelling_on_the_record_can_match():
    assert score_name_match(PERSON, author("Z. Fakeman", other_names=["Zed Fakeman"])) == 1


@pytest.mark.parametrize("name", ["", "-", "Jr", "Ph.D.", "\u674e", "Fakeman,"])
def test_odd_names_do_not_break_it(name):
    assert 0 <= compare_names("Zed Fakeman", name) <= 1
    assert 0 <= compare_names(name, name) <= 1
