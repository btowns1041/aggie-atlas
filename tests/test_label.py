from dataclasses import replace

import pytest

from labeling.label import run, show_pair
from labeling.labels import read_labels, save_label
from labeling.pairs import make_pairs
from labeling.records import Pair
from tests.labeling_fakes import fake_nsf, fake_openalex, fake_researcher

PAIRS = make_pairs(
    [fake_researcher("Zed Fakeman")],
    [fake_openalex(f"A{n}", "Z. Fakeman") for n in range(4)],
)


def answers(*keys):
    keys = iter(keys)
    return lambda prompt: next(keys)


def label(path, *keys, by="test-person"):
    return run(PAIRS, path, by, ask=answers(*keys), show=lambda text: None)


def test_saves_after_each_answer_and_resumes(tmp_path):
    path = tmp_path / "labels.csv"
    assert label(path, "s", "q") == 1
    first = dict(read_labels(path))
    assert label(path, "d", "u", "q") == 2

    labels = read_labels(path)
    assert len(labels) == 3
    assert first.items() <= labels.items()
    assert {row.label for row in labels.values()} == {"same", "different", "unsure"}
    row = next(iter(first.values()))
    assert row.labeled_by == "test-person"
    assert row.labeled_at.endswith("+00:00")


def test_an_empty_or_unknown_answer_saves_nothing(tmp_path):
    path = tmp_path / "labels.csv"
    assert label(path, "", "yes", "q") == 0
    assert not path.exists()


def test_control_c_stops_without_a_label(tmp_path):
    def interrupted(prompt):
        raise KeyboardInterrupt

    path = tmp_path / "labels.csv"
    assert run(PAIRS, path, "test-person", interrupted, lambda text: None) == 0
    assert not path.exists()


def test_going_back_replaces_the_answer_but_keeps_the_old_row(tmp_path):
    path = tmp_path / "labels.csv"
    label(path, "s", "b", "d", "q")
    labels = read_labels(path)
    assert [row.label for row in labels.values()] == ["different"]
    assert len(path.read_text().splitlines()) == 3  # the header and two answers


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


def test_a_label_needs_a_known_answer_and_a_person(tmp_path):
    path = tmp_path / "labels.csv"
    with pytest.raises(ValueError):
        save_label(path, "id", "probably", "test-person")
    with pytest.raises(ValueError):
        save_label(path, "id", "same", "  ")
    assert not path.exists()


def test_a_damaged_file_is_reported(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text("pair_id,label,labeled_by,labeled_at\nabc,maybe,x,2026\n")
    with pytest.raises(ValueError, match="line 2"):
        read_labels(path)


def test_shows_the_evidence_for_a_grant():
    outside = fake_nsf("123", "Z. Fakeman")
    text = show_pair(Pair("id", "train", "random", PAIRS[0].researcher, outside))
    for expected in ("A FAKE Grant", "2020-01-01 to 2022-12-31", "Another Fake", "lead"):
        assert expected in text


def test_missing_evidence_is_shown_as_not_given():
    outside = replace(fake_openalex("A1", "Z. Fakeman"), evidence={}, works=())
    text = show_pair(Pair("id", "train", "random", PAIRS[0].researcher, outside))
    assert "Affiliations: not given" in text and "none saved" in text
