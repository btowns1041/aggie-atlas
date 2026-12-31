"""Precision and recall, checked against answers worked out by hand. All FAKE."""

import sys

import pytest

from labeling.dataset import LabeledPair
from matching import evaluate
from matching.evaluate import Scored, describe, measure, mistakes, pick_cutoff, report
from matching.scoring import OutsideRecord, Person


def scored(score, is_same, system="openalex"):
    person = Person("Zed Fakeman", "Fake Department")
    record = OutsideRecord(system, "Z. Fakeman", {})
    return Scored(LabeledPair(1, person, record, is_same), score)


# At 0.6: two right, one wrong, one missed, one refused.
FIVE = [
    scored(1.0, True),
    scored(0.9, True, "nsf"),
    scored(0.6, False),
    scored(0.3, True),
    scored(0.1, False),
]


def test_five_pairs_worked_out_by_hand():
    result = measure(FIVE, 0.6)
    assert (result.right, result.wrong, result.missed, result.refused) == (2, 1, 1, 1)
    assert result.precision == pytest.approx(2 / 3)
    assert result.recall == pytest.approx(2 / 3)
    assert result.f_score == pytest.approx(2 / 3)  # equal, so any mix is the same


def test_precision_is_unknown_when_nothing_is_called_a_match():
    result = measure(FIVE, 2)
    assert result.precision is None
    assert result.recall == 0
    assert result.f_score == 0
    assert "precision unknown (0 of 0)" in describe("All", result)


def test_the_cutoff_avoids_the_wrong_match():
    # 0.9 gives 2 right and 1 missed. 0.3 gives 3 right and 1 wrong.
    assert pick_cutoff(FIVE) == 0.9


def test_the_cutoff_follows_the_labels_even_when_the_score_is_bad():
    # The only real match has the lowest score, so nothing higher finds it.
    assert pick_cutoff([scored(0.9, False), scored(0.5, False), scored(0.1, True)]) == 0.1


@pytest.mark.parametrize("pairs", [[], [scored(1, True)], [scored(1, False)]])
def test_no_cutoff_without_both_kinds_of_label(pairs):
    with pytest.raises(ValueError, match="Label both kinds"):
        pick_cutoff(pairs)


def test_each_source_is_also_measured_alone():
    lines = report(FIVE, 0.6)
    assert [line.split(":")[0] for line in lines] == ["All", "nsf", "openalex"]
    assert "precision 100% (1 of 1)" in lines[1]


def test_every_mistake_is_listed():
    lines = mistakes(FIVE, 0.6)
    assert len(lines) == 2
    assert "wrong match" in lines[0]
    assert "missed" in lines[1]


def run_main(monkeypatch, db_groups, *arguments):
    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

    loaded = []

    def load(_conn, group):
        loaded.append(group)
        return db_groups[group]

    monkeypatch.setattr(evaluate, "connect", FakeConnection)
    monkeypatch.setattr(evaluate, "load_labeled_pairs", load)
    monkeypatch.setattr(sys, "argv", ["evaluate", *arguments])
    evaluate.main()
    return loaded


def labeled(name, is_same):
    record = OutsideRecord("openalex", name, {})
    return LabeledPair(1, Person("Zed Fakeman", "Fake Department"), record, is_same)


GROUPS = {
    "train": [labeled("Zed Fakeman", True), labeled("Quinn Fakeman", False)],
    "test": [labeled("Zed Fakeman", False)],
}


def test_the_normal_run_never_reads_the_test_pairs(monkeypatch, capsys):
    assert run_main(monkeypatch, GROUPS) == ["train"]
    assert "Mistakes:\n  none" in capsys.readouterr().out


def test_the_final_run_hides_which_test_pairs_were_wrong(monkeypatch, capsys):
    run_main(monkeypatch, GROUPS, "--final")
    shown = capsys.readouterr().out
    assert "precision 0% (0 of 1)" in shown
    assert "Mistakes" not in shown


def test_it_says_when_there_are_no_labels(monkeypatch, capsys):
    with pytest.raises(SystemExit) as stopped:
        run_main(monkeypatch, {"train": [], "test": []})
    assert stopped.value.code == 1
    assert "Label both kinds" in capsys.readouterr().err
