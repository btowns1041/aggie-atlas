import pytest

from labeling.dataset import load_labeled_pairs
from labeling.labels import save_label
from labeling.pairs import write_pairs
from labeling.records import Pair
from tests.labeling_fakes import fake_openalex, fake_researcher


@pytest.fixture
def files(tmp_path):
    person = fake_researcher("Zed Fakeman")
    groups = {"p1": "train", "p2": "train", "p3": "train", "p4": "train", "p5": "test"}
    pairs = [
        Pair(pair_id, group, "random", person, fake_openalex(pair_id, "Z. Fakeman"))
        for pair_id, group in groups.items()
    ]
    write_pairs(tmp_path / "pairs.jsonl", pairs)
    answers = {"p1": "same", "p2": "different", "p3": "unsure", "p5": "same"}
    for pair_id, label in answers.items():
        save_label(tmp_path / "labels.csv", pair_id, label, "test-person")
    return tmp_path / "pairs.jsonl", tmp_path / "labels.csv"


def test_gives_one_group_without_unsure_or_unlabeled_pairs(files):
    train = load_labeled_pairs("train", *files)
    assert [(pair.pair_id, pair.is_same) for pair in train] == [("p1", True), ("p2", False)]
    assert train[0].person.name == "Zed Fakeman"
    assert train[0].record.evidence["works_count"] == 3
    assert [pair.pair_id for pair in load_labeled_pairs("test", *files)] == ["p5"]


def test_the_group_must_be_named(files):
    with pytest.raises(ValueError):
        load_labeled_pairs("all", *files)


def test_a_label_without_its_pair_is_an_error(files):
    save_label(files[1], "missing", "same", "test-person")
    with pytest.raises(ValueError, match="1 labels have no pair"):
        load_labeled_pairs("train", *files)
