"""Hand the labeled pairs to the name matching code, one group at a time.

    with connect() as conn:
        pairs = load_labeled_pairs(conn, "train")  # look at these as often as you like
        pairs = load_labeled_pairs(conn, "test")   # only for the final measurement
"""

from dataclasses import dataclass

import psycopg

from labeling.pairs import TEST, TRAIN
from matching.scoring import OutsideRecord, Person


@dataclass(frozen=True)
class LabeledPair:
    name_match_id: int
    person: Person
    record: OutsideRecord
    is_same: bool


def load_labeled_pairs(conn: psycopg.Connection, group: str) -> list[LabeledPair]:
    """Return the labeled pairs of one group. Pairs marked unsure are left out."""
    if group not in (TRAIN, TEST):
        raise ValueError(f"group must be {TRAIN!r} or {TEST!r}, not {group!r}")
    rows = conn.execute(
        "SELECT m.id, r.name, r.department, m.outside_system, m.outside_name, m.evidence, l.label"
        " FROM match_labels l JOIN name_matches m ON m.id = l.name_match_id"
        " JOIN researchers r ON r.id = m.researcher_id"
        " WHERE l.set_aside = %s AND l.label IN ('same', 'different') ORDER BY m.id",
        (group == TEST,),
    ).fetchall()
    return [
        LabeledPair(
            name_match_id=match_id,
            person=Person(name=name, department=department),
            record=OutsideRecord(system=system, name=outside_name, evidence=evidence),
            is_same=label == "same",
        )
        for match_id, name, department, system, outside_name, evidence, label in rows
    ]
