"""Save and read the answers people give. Nothing here ever makes up a label."""

import csv
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

ANSWERS = ("same", "different", "unsure")
COLUMNS = ["pair_id", "label", "labeled_by", "labeled_at"]


@dataclass(frozen=True)
class Label:
    pair_id: str
    label: str
    labeled_by: str
    labeled_at: str


def save_label(path: Path, pair_id: str, label: str, labeled_by: str) -> Label:
    """Add one row and make sure it reaches the disk before returning."""
    if label not in ANSWERS:
        raise ValueError(f"A label must be one of {ANSWERS}, not {label!r}")
    labeled_by = labeled_by.strip()
    if not labeled_by:
        raise ValueError("A label must say who made it")

    row = Label(pair_id, label, labeled_by, datetime.now(UTC).isoformat(timespec="seconds"))
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        if is_new:
            writer.writerow(COLUMNS)
        writer.writerow([row.pair_id, row.label, row.labeled_by, row.labeled_at])
        file.flush()
        os.fsync(file.fileno())
    return row


def read_labels(path: Path) -> dict[str, Label]:
    """Return the newest label for each pair. Older answers stay in the file."""
    if not path.exists() or path.stat().st_size == 0:
        return {}
    labels: dict[str, Label] = {}
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != COLUMNS:
            raise ValueError(f"{path} must have the columns {', '.join(COLUMNS)}")
        for row in reader:
            where = f"{path}, line {reader.line_num}"
            if None in row or None in row.values():
                raise ValueError(f"{where}: wrong number of columns")
            if row["label"] not in ANSWERS:
                raise ValueError(f"{where}: unknown label {row['label']!r}")
            labels[row["pair_id"]] = Label(**row)
    return labels
