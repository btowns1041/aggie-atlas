"""Score the search against the answers in search/test_set.csv.

    python -m search.measure           # practice searches, with every result
    python -m search.measure --final   # final searches. Run once, at the very end

Two simple stand-ins are scored too. A search that does not beat both is not worth
having: five random professors, and never finding anybody.
"""

import argparse
from collections.abc import Callable, Sequence

import psycopg

from db.connection import connect
from search.evaluation import random_score, score_results
from search.ranking import RankedResearcher, rank_researchers
from search.test_set import SearchCase, load_test_set

Search = Callable[[psycopg.Connection, str], list[RankedResearcher]]


def measure(
    conn: psycopg.Connection, cases: Sequence[SearchCase], search: Search
) -> list[dict]:
    """One row for every interest: who came up, and the scores."""
    names = dict(conn.execute("SELECT id, name FROM researchers"))
    ids = {name: person_id for person_id, name in names.items()}
    rows = []
    for case in cases:
        good = {ids[name] for name in case.good_professors}
        found = [item.researcher_id for item in search(conn, case.interest)]
        rows.append({
            "interest": case.interest,
            "score": score_results(found, good),
            "random": random_score(len(good), len(names)),
            "nobody": score_results([], good),
            "right": [names[i] for i in found if i in good],
            "wrong": [names[i] for i in found if i not in good],
            "good": len(good),
        })
    return rows


def average(rows: Sequence[dict], key: str) -> float:
    return sum(row[key] for row in rows) / len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the search.")
    parser.add_argument("--final", action="store_true", help="the final searches, once")
    group = "final" if parser.parse_args().final else "practice"
    cases = [case for case in load_test_set() if case.group == group]
    if not cases:
        parser.exit(1, f"No {group} searches are labeled yet.\n")
    with connect() as conn:
        rows = measure(conn, cases, rank_researchers)
    for row in rows:
        print(f"{row['score']:.2f} (random {row['random']:.2f})  {row['interest']}")
        print(f"     right: {', '.join(row['right']) or 'none'}. "
              f"wrong: {', '.join(row['wrong']) or 'none'}. {row['good']} fit")
    print(f"\n{len(rows)} {group} searches. Search {average(rows, 'score'):.2f},"
          f" random {average(rows, 'random'):.2f},"
          f" never finding anybody {average(rows, 'nobody'):.2f}")


if __name__ == "__main__":
    main()
