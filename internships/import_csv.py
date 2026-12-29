"""Load a CSV of companies. Safe to run again.

python -m internships.import_csv companies.csv           save the good rows
python -m internships.import_csv companies.csv --check   only report, save nothing
"""

import argparse
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import psycopg

from db.connection import connect
from internships.csv_file import BadFile, ReadResult, read_companies
from internships.store import import_company, paper_topic_names
from internships.topics import sort_typed_topics


def topic_report(result: ReadResult, existing: list[str]) -> list[str]:
    """One line for each typed topic that no A&T paper has under that exact name."""
    typed: dict[str, str] = {}
    for _, entry in result.good:
        for topic in entry.topics:
            typed.setdefault(topic.casefold(), topic)
    _, unmatched = sort_typed_topics(list(typed.values()), existing)
    lines = []
    for topic, suggestions in sorted(unmatched.items()):
        if suggestions:
            lines.append(f"  {topic!r}: did you mean " + "; ".join(suggestions) + "?")
        else:
            lines.append(f"  {topic!r}: matches nothing")
    return lines


def run(conn: psycopg.Connection, path: Path, today: date, check_only: bool = False) -> int:
    """Import the file and print a report. Returns how many rows were bad."""
    # utf-8-sig also reads the hidden mark Excel puts at the start of a file.
    with path.open(encoding="utf-8-sig", newline="") as file:
        result = read_companies(file, today)

    # repr (!r) shows hidden characters instead of sending them to the terminal.
    for line, name, problems in result.bad:
        print(f"Line {line} ({name!r}) was not saved:")
        for problem in problems:
            print(f"  - {problem}")

    unmatched = topic_report(result, paper_topic_names(conn))
    if unmatched:
        print("Topics that no loaded A&T paper has, so they lead to no labs yet:")
        print("\n".join(unmatched))

    if check_only:
        print(f"Check only, nothing saved. Good: {len(result.good)}. Bad: {len(result.bad)}.")
        return len(result.bad)

    counts: Counter[str] = Counter()
    for line, entry in result.good:
        outcome = import_company(conn, entry)
        counts[outcome] += 1
        if outcome == "kept":
            print(f"Line {line} ({entry.name!r}) was skipped: the saved entry was checked later.")
    print(
        f"Added: {counts['added']}. Updated: {counts['updated']}."
        f" Unchanged: {counts['unchanged']}. Skipped as older: {counts['kept']}."
        f" Bad: {len(result.bad)}."
    )
    return len(result.bad)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load a CSV of companies.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--check", action="store_true", help="report problems, save nothing")
    options = parser.parse_args(arguments)
    try:
        with connect() as conn:
            bad = run(conn, options.file, date.today(), options.check)
    except (BadFile, OSError) as error:
        print(f"Nothing was saved. {error}", file=sys.stderr)
        return 1
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
