"""Save and read the answers people give, in the match_labels table.

Nothing here ever makes up a label. Functions do not commit.
"""

from dataclasses import dataclass
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from labeling.pairs import TEST, TRAIN, pair_id_from_keys
from labeling.records import Pair, outside_key, researcher_key

ANSWERS = ("same", "different", "unsure")


@dataclass(frozen=True)
class Label:
    pair_id: str
    researcher_key: str
    group: str
    label: str
    labeled_by: str
    labeled_at: datetime


def save_label(conn: psycopg.Connection, pair: Pair, label: str, labeled_by: str) -> None:
    """Save one answer. A new answer for the same pair replaces the old one."""
    if label not in ANSWERS:
        raise ValueError(f"A label must be one of {ANSWERS}, not {label!r}")
    labeled_by = labeled_by.strip()
    if not labeled_by:
        raise ValueError("A label must say who made it")
    conn.execute(
        "INSERT INTO match_labels (name_match_id, label, set_aside, labeled_by)"
        " VALUES (%s, %s, %s, %s)"
        " ON CONFLICT (name_match_id) DO UPDATE SET label = EXCLUDED.label,"
        " labeled_by = EXCLUDED.labeled_by, labeled_at = now()",
        (_name_match_id(conn, pair), label, pair.group == TEST, labeled_by),
    )


def _name_match_id(conn: psycopg.Connection, pair: Pair) -> int:
    """Find the name_matches row for this pair, or add it.

    A pair of a researcher with somebody else's record has no row yet. The new
    row is an undecided suggestion. An existing row is never changed.
    """
    person, other = pair.researcher, pair.outside
    conn.execute(
        "INSERT INTO name_matches"
        " (researcher_id, outside_system, outside_id, outside_name, evidence, source_id)"
        " SELECT r.id, %s, %s, %s, %s, s.id FROM researchers r, sources s"
        " WHERE r.name = %s AND r.department = %s AND s.url = %s"
        " ON CONFLICT (researcher_id, outside_system, outside_id) DO NOTHING",
        (
            other.system,
            other.outside_id,
            other.name,
            Jsonb(other.evidence),
            person.name,
            person.department,
            other.source_url,
        ),
    )
    row = conn.execute(
        "SELECT m.id, m.outside_name FROM name_matches m"
        " JOIN researchers r ON r.id = m.researcher_id"
        " WHERE r.name = %s AND r.department = %s AND m.outside_system = %s AND m.outside_id = %s",
        (person.name, person.department, other.system, other.outside_id),
    ).fetchone()
    if row is None:
        raise ValueError(f"{person.name} or this record is no longer in the database")
    match_id, saved_name = row
    # One NSF award covers several people. Never label one of them as another.
    if outside_key(other.system, other.outside_id, saved_name) != other.key:
        raise ValueError(f"The database has {saved_name!r} for this award, not {other.name!r}")
    return match_id


def read_labels(conn: psycopg.Connection) -> dict[str, Label]:
    """Return {pair_id: label} for every answer."""
    labels = {}
    for name, department, system, outside_id, outside_name, *answer in conn.execute(
        "SELECT r.name, r.department, m.outside_system, m.outside_id, m.outside_name,"
        " l.set_aside, l.label, l.labeled_by, l.labeled_at"
        " FROM match_labels l JOIN name_matches m ON m.id = l.name_match_id"
        " JOIN researchers r ON r.id = m.researcher_id ORDER BY l.id"
    ):
        set_aside, label, labeled_by, labeled_at = answer
        person = researcher_key(name, department)
        pair_id = pair_id_from_keys(person, outside_key(system, outside_id, outside_name))
        group = TEST if set_aside else TRAIN
        labels[pair_id] = Label(pair_id, person, group, label, labeled_by, labeled_at)
    return labels
