"""Copy the labels to a CSV file, as a backup or to look at in a spreadsheet.

    python -m labeling.export_labels labels.csv

The database is the real copy. Changing the CSV changes nothing.
"""

import argparse
import csv
from pathlib import Path

import psycopg

from db.connection import connect

COLUMNS = [
    "researcher", "department", "outside_system", "outside_id", "outside_name",
    "label", "set_aside", "labeled_by", "labeled_at",
]  # fmt: skip


def export_labels(conn: psycopg.Connection, path: Path) -> int:
    """Write every label. Returns how many."""
    rows = conn.execute(
        "SELECT r.name, r.department, m.outside_system, m.outside_id, m.outside_name,"
        " l.label, l.set_aside, l.labeled_by, l.labeled_at"
        " FROM match_labels l JOIN name_matches m ON m.id = l.name_match_id"
        " JOIN researchers r ON r.id = m.researcher_id ORDER BY l.id"
    ).fetchall()
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows([_cell(value) for value in row] for row in rows)
    return len(rows)


def _cell(value: object) -> str:
    """A spreadsheet runs text that starts with these signs, so add a quote mark."""
    text = str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy the labels to a CSV file.")
    parser.add_argument("csv_file", type=Path)
    path = parser.parse_args().csv_file
    if path.exists():
        parser.exit(1, f"{path} already exists. Choose another name.\n")
    with connect() as conn:
        print(f"Copied {export_labels(conn, path)} labels to {path}.")


if __name__ == "__main__":
    main()
