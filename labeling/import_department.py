"""Save a department's professors from a CSV that a person typed.

    python -m labeling.import_department labeling/files/computer_science.csv

Copy labeling/files/department_template.csv to start. Columns:

    name         as the department page writes it, without "Dr."
    department   such as Computer Science, spelled the same in every row
    profile_url  the professor's own page, or empty
    source_url   the page the name was read from
    fetched_on   the day you read it, as YYYY-MM-DD

Safe to run twice. If any row has a problem, nothing is saved.
"""

import argparse
import csv
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path

import psycopg

from db.connection import connect
from loaders.add_researcher import add_researcher

COLUMNS = ["name", "department", "profile_url", "source_url", "fetched_on"]


@dataclass(frozen=True)
class Professor:
    name: str
    department: str
    profile_url: str | None
    source_url: str
    fetched_on: date


class BadFile(Exception):
    """The CSV has problems. The message lists every one of them."""


def read_professors(path: Path) -> list[Professor]:
    # "utf-8-sig" also reads files saved by Excel, which start with a hidden mark.
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != COLUMNS:
            raise BadFile(f"The first line must be exactly: {','.join(COLUMNS)}")
        professors, problems, seen = [], [], set()
        for row in reader:
            if None in row or None in row.values():
                problems.append(f"line {reader.line_num}: wrong number of columns")
                continue
            row = {column: " ".join(value.split()) for column, value in row.items()}
            if not any(row.values()):
                continue
            found = _problems(row)
            same_person = (row["name"], row["department"])
            if same_person in seen:
                found.append(f"{row['name']} is listed twice")
            seen.add(same_person)
            problems += [f"line {reader.line_num}: {problem}" for problem in found]
            if not found:
                professors.append(
                    Professor(
                        name=row["name"],
                        department=row["department"],
                        profile_url=row["profile_url"] or None,
                        source_url=row["source_url"],
                        fetched_on=date.fromisoformat(row["fetched_on"]),
                    )
                )
    if problems:
        raise BadFile("\n".join(problems))
    return professors


def _problems(row: dict[str, str]) -> list[str]:
    problems = [
        f"{column} is empty" for column in COLUMNS if not row[column] and column != "profile_url"
    ]
    for column in ("profile_url", "source_url"):
        if row[column] and not re.fullmatch(r"https?://[^\s/]+\S*", row[column]):
            problems.append(f"{column} must start with https:// or http://")
    if any("@" in value for value in row.values()):
        problems.append("contains an @. Leave emails out")
    if row["fetched_on"]:
        try:
            if date.fromisoformat(row["fetched_on"]) > date.today():
                problems.append("fetched_on is in the future")
        except ValueError:
            problems.append("fetched_on must look like 2026-12-29")
    return problems


def import_department(conn: psycopg.Connection, professors: list[Professor]) -> list[int]:
    """Save everyone and return their researcher ids. Does not commit."""
    return [
        add_researcher(
            conn,
            name=person.name,
            department=person.department,
            source_url=person.source_url,
            fetched_at=datetime.combine(person.fetched_on, time()).astimezone(),
            profile_url=person.profile_url,
            source_name=f"NC A&T {person.department} faculty page",
        )
        for person in professors
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Save professors from a CSV file.")
    parser.add_argument("csv_file", type=Path)
    path = parser.parse_args().csv_file
    try:
        professors = read_professors(path)
    except (BadFile, OSError, UnicodeDecodeError) as error:
        parser.exit(1, f"Nothing was saved. Fix {path}:\n{error}\n")
    if not professors:
        parser.exit(1, f"{path} has no professors yet.\n")
    with connect() as conn:
        import_department(conn, professors)
    print(f"Saved {len(professors)} professors.")


if __name__ == "__main__":
    main()
