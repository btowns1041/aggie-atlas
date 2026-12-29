"""Choose pairs to label.

    python -m labeling.make_pairs --search   # look people up first, then choose
    python -m labeling.make_pairs            # only use records already saved

Safe to run again after adding professors. Old pairs never change, so labels
stay valid.
"""

import argparse
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import psycopg

from db.connection import connect
from labeling import pairs_file
from labeling.labels import read_labels
from labeling.pairs import make_pairs, read_pairs, write_pairs
from labeling.records import Pair, Work
from labeling.saved_records import (
    PAPERS_SHOWN,
    read_award_names,
    read_outside_records,
    read_researchers,
)
from loaders import nsf, openalex
from loaders.fetch import FetchError


def search_everyone(conn: psycopg.Connection) -> None:
    """Save every A&T record that shares a last name with a researcher."""
    spending = openalex.Spending()  # one limit for the whole run
    for researcher_id, name in conn.execute("SELECT id, name FROM researchers ORDER BY id"):
        print(f"Looking up {name}")
        openalex.find_candidates(conn, researcher_id, wide=True, spending=spending)
        nsf.find_candidates(conn, researcher_id)


def add_papers(pairs: list[Pair], fetch_papers: Callable[..., list[dict]]) -> list[Pair]:
    """Add a few paper titles to each OpenAlex record, as evidence for the labeler."""
    papers: dict[str, tuple[Work, ...]] = {}
    result = []
    for pair in pairs:
        if pair.outside.system == "openalex":
            author_id = pair.outside.outside_id
            if author_id not in papers:
                papers[author_id] = tuple(
                    Work(paper["title"] or "no title", paper["year"], paper["url"])
                    for paper in fetch_papers(author_id, limit=PAPERS_SHOWN)
                )
            pair = replace(pair, outside=replace(pair.outside, works=papers[author_id]))
        result.append(pair)
    return result


def update_pairs_file(conn: psycopg.Connection, path: Path) -> tuple[int, list[Pair]]:
    """Add new pairs to the file. Returns how many were new, and all of them."""
    existing = read_pairs(path)
    pairs = make_pairs(
        read_researchers(conn),
        read_outside_records(conn),
        existing,
        known_groups={label.researcher_key: label.group for label in read_labels(conn).values()},
        award_names=read_award_names(conn),
    )
    new = add_papers(pairs[len(existing) :], openalex.fetch_author_papers)
    if new:
        write_pairs(path, existing + new)
    return len(new), existing + new


def main() -> None:
    parser = argparse.ArgumentParser(description="Choose pairs of records to label.")
    parser.add_argument("--search", action="store_true", help="look everyone up first")
    args = parser.parse_args()
    path = pairs_file()
    try:
        with connect() as conn:
            if args.search:
                search_everyone(conn)
                conn.commit()
            added, pairs = update_pairs_file(conn, path)
    except (FetchError, openalex.LoaderError) as error:
        parser.exit(1, f"Stopped: {error}\nRun it again later. Saved answers are reused.\n")

    print(f"{added} new pairs, {len(pairs)} in total, in {path}")
    for title, counts in (
        ("Picked by", Counter(pair.rule for pair in pairs)),
        ("Group", Counter(pair.group for pair in pairs)),
        ("Source", Counter(pair.outside.system for pair in pairs)),
    ):
        print(f"{title}: " + ", ".join(f"{name} {count}" for name, count in counts.items()))


if __name__ == "__main__":
    main()
