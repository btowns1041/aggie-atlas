from dataclasses import replace

import pytest

from db.connection import connect
from labeling.label import run, show_pair
from labeling.labels import read_labels
from labeling.pairs import make_pairs
from labeling.records import Pair
from tests.labeling_database import save_records
from tests.labeling_fakes import fake_nsf, fake_openalex, fake_researcher

PAIRS = make_pairs(
    [fake_researcher("Zed Fakeman")],
    [fake_openalex(f"A{n}", "Z. Fakeman") for n in range(4)],
)


@pytest.fixture
def label(saved_db):
    """Run the tool with these key presses. Returns how many answers it saved."""
    save_records(saved_db, PAIRS)

    def _label(*keys):
        presses = iter(keys)
        with connect() as conn:
            return run(conn, PAIRS, "test-person", lambda prompt: next(presses), lambda text: None)

    return _label


def test_saves_after_each_answer_and_resumes(saved_db, label):
    with pytest.raises(StopIteration):  # the tool dies without quitting properly
        label("s")
    first = read_labels(saved_db)
    assert [row.label for row in first.values()] == ["same"]
    assert label("d", "u", "q") == 2

    labels = read_labels(saved_db)
    assert len(labels) == 3
    assert first.items() <= labels.items()
    assert {row.label for row in labels.values()} == {"same", "different", "unsure"}
    assert {row.labeled_by for row in labels.values()} == {"test-person"}


def test_an_empty_or_unknown_answer_saves_nothing(saved_db, label):
    assert label("", "yes", "q") == 0
    assert read_labels(saved_db) == {}


def test_control_c_stops_without_a_label(saved_db):
    def interrupted(prompt):
        raise KeyboardInterrupt

    assert run(saved_db, PAIRS, "test-person", interrupted, lambda text: None) == 0
    assert read_labels(saved_db) == {}


def test_going_back_replaces_the_answer(saved_db, label):
    label("s", "b", "d", "q")
    assert [row.label for row in read_labels(saved_db).values()] == ["different"]


def test_shows_evidence_but_not_the_rule_or_group():
    text = show_pair(PAIRS[0])
    for expected in ("Zed Fakeman", "Z. Fakeman", "Fake University (2019 to 2021)"):
        assert expected in text
    assert "A FAKE Paper" in text and "2020" in text
    assert "https://example.test/paper" in text
    assert PAIRS[0].rule not in text and PAIRS[0].group not in text


def test_outside_text_cannot_send_terminal_codes():
    outside = fake_openalex("A1", "\x1b[2JZ. Fakeman\n  Affiliation: planted")
    text = show_pair(Pair("id", "train", "random", PAIRS[0].researcher, outside))
    assert "\x1b" not in text
    assert "\n  Affiliation: planted" not in text


def test_shows_the_evidence_for_a_grant():
    outside = fake_nsf("123", "Z. Fakeman")
    text = show_pair(Pair("id", "train", "random", PAIRS[0].researcher, outside))
    for expected in ("A FAKE Grant", "2020-01-01 to 2022-12-31", "Another Fake", "lead"):
        assert expected in text


def test_missing_evidence_is_shown_as_not_given():
    outside = replace(fake_openalex("A1", "Z. Fakeman"), evidence={}, works=())
    text = show_pair(Pair("id", "train", "random", PAIRS[0].researcher, outside))
    assert "Affiliations: not given" in text and "none saved" in text
