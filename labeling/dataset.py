"""Hand the labeled pairs to the name matching code, one group at a time.

pairs = load_labeled_pairs("train")   # look at these as often as you like
pairs = load_labeled_pairs("test")    # only for the final measurement
"""

from dataclasses import dataclass
from pathlib import Path

from labeling import LABELS_FILE, PAIRS_FILE
from labeling.labels import read_labels
from labeling.pairs import TEST, TRAIN, read_pairs
from name_matching.scoring import OutsideRecord, Person


@dataclass(frozen=True)
class LabeledPair:
    pair_id: str
    person: Person
    record: OutsideRecord
    is_same: bool


def load_labeled_pairs(
    group: str, pairs_path: Path = PAIRS_FILE, labels_path: Path = LABELS_FILE
) -> list[LabeledPair]:
    """Return the labeled pairs of one group. Pairs marked unsure are left out."""
    if group not in (TRAIN, TEST):
        raise ValueError(f"group must be {TRAIN!r} or {TEST!r}, not {group!r}")
    labels = read_labels(labels_path)
    pairs = read_pairs(pairs_path)
    unknown = labels.keys() - {pair.pair_id for pair in pairs}
    if unknown:
        raise ValueError(f"{len(unknown)} labels have no pair in {pairs_path}")

    return [
        LabeledPair(
            pair_id=pair.pair_id,
            person=Person(name=pair.researcher.name, department=pair.researcher.department),
            record=OutsideRecord(
                system=pair.outside.system, name=pair.outside.name, evidence=pair.outside.evidence
            ),
            is_same=labels[pair.pair_id].label == "same",
        )
        for pair in pairs
        if pair.group == group and pair.pair_id in labels and labels[pair.pair_id].label != "unsure"
    ]
