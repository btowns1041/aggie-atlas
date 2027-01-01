"""Phase 5: how good are the grant matches?

    python -m grants.evaluation           # practice professors, with every mistake
    python -m grants.evaluation --final   # the professor kept aside. Run once

The measure is the share of the ten grants shown that a person said fit. A grant that
nobody labeled is counted apart and never guessed. The labels are in grants/test_set.csv,
and grants/pool.py makes the list to label from.

The labels say "Professor 1" and not a name, because this repository is public. Who that
is stays in data/labeling/grant_professors.json, which is never committed.
"""

import argparse
import csv
import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from db.connection import connect
from grants.matching import match_by_meaning, match_by_words
from loaders.fetch import data_dir

TEST_SET_FILE = Path(__file__).resolve().parent / "test_set.csv"
COLUMNS = ["professor", "grants_gov_id", "title", "fits", "group"]
SHOWN = 10


@dataclass(frozen=True)
class Label:
    professor: str
    grants_gov_id: str
    title: str
    fits: bool
    group: str  # "practice" or "final"


@dataclass(frozen=True)
class Result:
    good: int
    bad: int
    not_labeled: int

    def __str__(self) -> str:
        rated = self.good + self.bad
        share = f"{self.good / rated:.0%}" if rated else "unknown"
        more = f", {self.not_labeled} not labeled" if self.not_labeled else ""
        return f"{share} fit ({self.good} of {rated}{more})"


def read_labels(path: Path = TEST_SET_FILE) -> list[Label]:
    with path.open(encoding="utf-8", newline="") as file:
        rows = csv.DictReader(file)
        if rows.fieldnames != COLUMNS:
            raise ValueError(f"The first line must be: {','.join(COLUMNS)}")
        labels = []
        for row in rows:
            if row["fits"] not in ("yes", "no") or row["group"] not in ("practice", "final"):
                raise ValueError(f"Line {rows.line_num}: fits is yes or no, group is practice"
                                 " or final")
            labels.append(Label(row["professor"], row["grants_gov_id"], row["title"],
                                row["fits"] == "yes", row["group"]))
    return labels


def names_file() -> Path:
    return data_dir() / "labeling" / "grant_professors.json"


def score_matches(shown: Sequence[str], good: Collection[str], bad: Collection[str]) -> Result:
    """Count the grants shown that fit, that do not, and that nobody labeled."""
    return Result(
        good=sum(item in good for item in shown),
        bad=sum(item in bad for item in shown),
        not_labeled=sum(item not in good and item not in bad for item in shown),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the grant matches.")
    parser.add_argument("--final", action="store_true", help="the professor kept aside, once")
    group = "final" if parser.parse_args().final else "practice"
    labels = [label for label in read_labels() if label.group == group]
    if not labels:
        parser.exit(1, f"No {group} labels yet.\n")
    if not names_file().exists():
        parser.exit(1, f"{names_file()} is missing. It says who Professor 1 is.\n")
    names = json.loads(names_file().read_text(encoding="utf-8"))
    with connect() as conn:
        ids = dict(conn.execute("SELECT grants_gov_id, id FROM opportunities"))
        numbers = {i: number for number, i in ids.items()}
        people = dict(conn.execute("SELECT name, id FROM researchers"))
        for professor in dict.fromkeys(label.professor for label in labels):
            mine = {x.grants_gov_id: x for x in labels if x.professor == professor}
            good = {number for number, label in mine.items() if label.fits}
            print(f"\n{professor}: {len(good)} of {len(mine)} labeled grants fit")
            for name, match in (("By words", match_by_words), ("By meaning", match_by_meaning)):
                found = match(conn, people[names[professor]], list(ids.values()), SHOWN)
                shown = [numbers[item.opportunity_id] for item in found]
                print(f"  {name}: {score_matches(shown, good, set(mine) - good)}")
                for number in shown:
                    if number in mine and number not in good:
                        print(f"      wrong: {mine[number].title}")


if __name__ == "__main__":
    main()
