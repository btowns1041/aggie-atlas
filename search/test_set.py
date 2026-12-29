"""Read search/test_set.csv: real student interests with the professors that fit.

Brandon fills in the file by hand, before writing any search code. The columns:

  interest         a student's exact words, from an interview. No names of students.
  good_professors  names as written in the researchers table, separated by ";".
                   Write "none" if you looked and nobody fits.
  group            "practice" to look at while building, or
                   "final" to score once at the end

This only reads the file and catches typing mistakes. It scores nothing.

python -m search.test_set    checks the file against the database
"""

import csv
from dataclasses import dataclass
from pathlib import Path

import psycopg

TEST_SET_FILE = Path(__file__).resolve().parent / "test_set.csv"
COLUMNS = ["interest", "good_professors", "group"]
GROUPS = ("practice", "final")


@dataclass(frozen=True)
class SearchCase:
    interest: str
    good_professors: tuple[str, ...]  # empty when nobody fits
    group: str


def load_test_set(path: Path = TEST_SET_FILE) -> list[SearchCase]:
    """Every row, or a ValueError that names the line to fix."""
    cases, seen = [], set()
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file, restkey="extra")
        if rows.fieldnames != COLUMNS:
            raise ValueError(f"The first line must be: {','.join(COLUMNS)}")
        for row in rows:
            line = f"Line {rows.line_num}"
            if "extra" in row or None in row.values():
                raise ValueError(f'{line}: needs 3 columns. Put "quotes" around text with commas')
            interest, professors, group = (row[name].strip() for name in COLUMNS)
            if not interest:
                raise ValueError(f"{line}: the interest is empty")
            if interest.casefold() in seen:
                raise ValueError(f"{line}: this interest is already in the file")
            if group not in GROUPS:
                raise ValueError(f"{line}: group must be practice or final")
            names = [name.strip() for name in professors.split(";") if name.strip()]
            if not names:
                raise ValueError(f'{line}: no professors. Write "none" if nobody fits')
            if [name.casefold() for name in names] == ["none"]:
                names = []
            elif len(set(names)) != len(names):
                raise ValueError(f"{line}: a professor is listed twice")
            seen.add(interest.casefold())
            cases.append(SearchCase(interest, tuple(names), group))
    return cases


def unknown_professors(conn: psycopg.Connection, cases: list[SearchCase]) -> list[str]:
    """Names in the file that are not in the researchers table, often a typo."""
    known = {row[0] for row in conn.execute("SELECT name FROM researchers")}
    return sorted({name for case in cases for name in case.good_professors} - known)


if __name__ == "__main__":
    from db.connection import connect

    found = load_test_set()
    with connect() as connection:
        missing = unknown_professors(connection, found)
    print(f"{len(found)} interests: "
          + ", ".join(f"{sum(c.group == g for c in found)} {g}" for g in GROUPS))
    for name in missing:
        print(f"Not in the researchers table: {name}")
