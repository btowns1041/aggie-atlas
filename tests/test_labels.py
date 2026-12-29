import csv

import pytest

from labeling.dataset import load_labeled_pairs
from labeling.export_labels import export_labels
from labeling.labels import read_labels, save_label
from labeling.pairs import make_pair_id
from labeling.records import Pair
from tests.labeling_database import save_records
from tests.labeling_fakes import fake_nsf, fake_openalex, fake_researcher

ZED = fake_researcher("Zed Fakeman")


def pair(outside, group="train", person=ZED) -> Pair:
    return Pair(make_pair_id(person, outside), group, "random", person, outside)


@pytest.fixture
def pairs(db):
    pairs = [
        pair(fake_openalex("A1", "Z. Fakeman")),
        pair(fake_openalex("A2", "Zora Fakeman")),
        pair(fake_nsf("123", "Zed Fakeman")),
        pair(fake_openalex("A4", "=Q. Testley"), "test", fake_researcher("Quinn Testley")),
    ]
    save_records(db, pairs)
    return pairs


def test_labeling_adds_an_undecided_match_only_when_needed(db, pairs):
    save_label(db, pairs[0], "same", "test-person")
    save_label(db, pairs[0], "same", "test-person")
    rows = db.execute("SELECT outside_id, status, score, decided_at FROM name_matches").fetchall()
    assert rows == [("A1", "suggested", None, None)]


def test_labeling_never_changes_an_existing_match(db, pairs):
    save_label(db, pairs[0], "same", "test-person")
    db.execute("UPDATE name_matches SET status = 'rejected', decided_at = now(), score = 0.5")
    before = db.execute("SELECT * FROM name_matches").fetchall()
    save_label(db, pairs[0], "different", "other-person")
    assert db.execute("SELECT * FROM name_matches").fetchall() == before
    label = read_labels(db)[pairs[0].pair_id]
    assert (label.label, label.labeled_by, label.group) == ("different", "other-person", "train")


def test_a_label_cannot_land_on_another_person_of_the_same_award(db, pairs):
    save_label(db, pairs[2], "same", "test-person")
    with pytest.raises(ValueError, match="for this award"):
        save_label(db, pair(fake_nsf("123", "Ann Mockwell")), "different", "test-person")
    assert len(read_labels(db)) == 1


def test_a_label_needs_a_known_answer_a_person_and_a_saved_record(db, pairs):
    with pytest.raises(ValueError):
        save_label(db, pairs[0], "probably", "test-person")
    with pytest.raises(ValueError):
        save_label(db, pairs[0], "same", "  ")
    with pytest.raises(ValueError, match="no longer"):
        stranger = fake_researcher("Not Saved")
        save_label(db, pair(pairs[0].outside, person=stranger), "same", "test-person")
    assert read_labels(db) == {}


def test_loads_one_group_without_unsure_or_unlabeled_pairs(db, pairs):
    for item, answer in zip(pairs, ("same", "unsure", "different", "same")):
        save_label(db, item, answer, "test-person")
    train = load_labeled_pairs(db, "train")
    assert [(p.record.name, p.is_same) for p in train] == [
        ("Z. Fakeman", True),
        ("Zed Fakeman", False),
    ]
    assert train[0].person.name == "Zed Fakeman"
    assert train[0].record.evidence == pairs[0].outside.evidence
    assert [p.person.name for p in load_labeled_pairs(db, "test")] == ["Quinn Testley"]
    with pytest.raises(ValueError):
        load_labeled_pairs(db, "all")


def test_the_csv_copy_has_who_and_when_and_no_formulas(db, pairs, tmp_path):
    save_label(db, pairs[3], "unsure", "test-person")
    path = tmp_path / "labels.csv"
    assert export_labels(db, path) == 1
    row = next(csv.DictReader(path.open(newline="")))
    assert (row["label"], row["labeled_by"], row["set_aside"]) == ("unsure", "test-person", "True")
    assert row["labeled_at"]
    assert row["outside_name"] == "'=Q. Testley"
