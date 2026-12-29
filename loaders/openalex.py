"""Load papers from OpenAlex, in two steps with a person in between.

    python -m loaders.openalex candidates   # suggest author records for our professors
    python -m loaders.review list           # a person confirms or rejects each one
    python -m loaders.openalex papers       # load papers of the confirmed records

Add --researcher ID to do one person, and --refresh to ask OpenAlex again
instead of using the saved answers.
"""

import argparse
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from datetime import datetime

import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

from db.connection import ENV_FILE, connect
from loaders.fetch import Fetched, FetchError, fetch_json
from loaders.sources import save_source

API = "https://api.openalex.org"
LICENSE = "CC0"
NCAT = "I35777872"
PER_PAGE = 100  # the most we ask for at once

# Dollars. The free allowance is 0.10 a day without a key.
SEARCH_COST = 0.001
LIST_COST = 0.0001
RUN_LIMIT = 0.05

NAME_ENDINGS = {"jr", "sr", "ii", "iii", "iv"}
REVIEW = ".venv/bin/python -m loaders.review"


class LoaderError(Exception):
    """Something the person running this can fix. The message says what."""


class Spending:
    """Adds up what one run costs, and stops it before the limit."""

    def __init__(self, limit: float = RUN_LIMIT):
        self.limit = limit
        self.spent = 0.0

    def check(self, next_cost: float) -> None:
        # Rounded, because adding small decimals leaves tiny errors.
        if round(self.spent + next_cost, 6) > self.limit:
            raise LoaderError(
                f"Stopped at the spending limit of ${self.limit} for one run."
                " Saved answers are free, so run it again without --refresh to go further."
            )


@dataclass
class CandidateSummary:
    name: str
    found: int = 0
    total: int = 0
    new: int = 0
    no_name: int = 0


@dataclass
class PaperSummary:
    name: str
    confirmed: int = 0  # author records a person confirmed
    loaded: int = 0
    total: int = 0
    linked: int = 0
    no_title: int = 0
    marked_wrong: int = 0
    other_record: int = 0  # already linked through another confirmed record
    author_not_shown: int = 0


def rebuild_abstract(index: dict | None) -> str | None:
    """Turn {word: [positions]} back into text."""
    if not index:
        return None
    placed = [(position, word) for word, positions in index.items() for position in positions]
    return " ".join(word for _, word in sorted(placed)) or None


def find_candidates(
    conn: psycopg.Connection,
    researcher_id: int,
    wide: bool = False,
    refresh: bool = False,
    spending: Spending | None = None,
) -> CandidateSummary:
    """Save every A&T author record OpenAlex finds for this name, as a suggestion.

    wide searches the last name only, which also finds records such as "K. Roy".
    Nothing is judged here. The score stays empty and a person decides.
    """
    name = _researcher_name(conn, researcher_id)
    text = _search_text(_last_name(name) if wide else name)
    if not text:
        raise LoaderError(f"Researcher {researcher_id} has no name that can be searched.")
    authors, total = _fetch_all(
        "authors",
        {"filter": f"display_name.search:{text},affiliations.institution.id:{NCAT}"},
        SEARCH_COST,
        refresh,
        spending or Spending(),
    )
    summary = CandidateSummary(name, found=len(authors), total=total)
    before = _count_suggestions(conn, researcher_id)
    for author, fetched_at in authors:
        if author.get("display_name"):
            _save_candidate(conn, researcher_id, author, fetched_at)
        else:
            summary.no_name += 1
    summary.new = _count_suggestions(conn, researcher_id) - before
    return summary


def fetch_author_papers(author_id: str, limit: int = 5) -> list[dict]:
    """The newest papers of one author record, to help a person label it.

    Returns [{"title", "year", "url"}]. Papers without a title are left out.
    Writes nothing to the database. Asks what load_papers asks without a key, so
    the two share a saved answer.
    """
    if not re.fullmatch(r"A[0-9]+", author_id):
        raise ValueError("author_id must be A followed by digits")
    page = _fetch_page("works", _works_question(author_id), LIST_COST, False, Spending())
    papers = [
        {
            "title": _title(work),
            "year": work.get("publication_year"),
            "url": f"https://openalex.org/{_short_id(work['id'])}",
        }
        for work in page.data.get("results") or []
        if _title(work)
    ]
    return papers[:limit]


def load_papers(
    conn: psycopg.Connection,
    researcher_id: int | None = None,
    refresh: bool = False,
    spending: Spending | None = None,
) -> list[PaperSummary]:
    """Load the papers of confirmed author records, for one researcher or everyone."""
    spending = spending or Spending()
    return [
        _load_papers_for(conn, one_id, refresh, spending)
        for one_id in _researcher_ids(conn, researcher_id)
    ]


def _load_papers_for(
    conn: psycopg.Connection, researcher_id: int, refresh: bool, spending: Spending
) -> PaperSummary:
    summary = PaperSummary(_researcher_name(conn, researcher_id))
    matches = conn.execute(
        "SELECT id, outside_id FROM name_matches WHERE researcher_id = %s"
        " AND outside_system = 'openalex' AND status = 'confirmed' ORDER BY id",
        (researcher_id,),
    ).fetchall()
    wrong = {
        row[0]
        for row in conn.execute(
            "SELECT paper_id FROM paper_checks WHERE researcher_id = %s AND verdict = 'wrong'",
            (researcher_id,),
        )
    }
    summary.confirmed = len(matches)
    for match_id, author_id in matches:
        works, total = _fetch_all(
            "works", _works_question(author_id), LIST_COST, refresh, spending
        )
        summary.loaded += len(works)
        summary.total += total
        for work, fetched_at in works:
            if not _title(work):
                summary.no_title += 1
                continue
            paper_id = _save_paper(conn, work, fetched_at)
            if paper_id in wrong:
                summary.marked_wrong += 1
                continue
            name, school = _author_on_paper(work, author_id)
            if name is None and school is None:
                summary.author_not_shown += 1
            if _link_paper(conn, researcher_id, paper_id, match_id, name, school):
                summary.linked += 1
            else:
                summary.other_record += 1
    return summary


def _api_key() -> str | None:
    load_dotenv(ENV_FILE)
    return os.getenv("OPENALEX_API_KEY") or None


def _works_question(author_id: str) -> dict:
    return {"filter": f"authorships.author.id:{author_id}", "sort": "publication_year:desc"}


def _fetch_page(
    kind: str, params: dict, cost: float, refresh: bool, spending: Spending
) -> Fetched:
    """Get one page, and count what it cost unless it came from a saved copy."""
    spending.check(cost)
    key = _api_key()
    page = fetch_json(
        "openalex",
        f"{API}/{kind}",
        {**params, "per_page": PER_PAGE},
        secret_params={"api_key": key} if key else None,
        refresh=refresh,
    )
    if not page.from_copy:
        reported = (page.data.get("meta") or {}).get("cost_usd")
        spending.spent += cost if reported is None else reported
    return page


def _fetch_all(
    kind: str, params: dict, cost: float, refresh: bool, spending: Spending
) -> tuple[list[tuple[dict, datetime]], int]:
    """Return ([(record, when it was fetched)], how many OpenAlex says there are).

    Only a key allows more than the first page. The two cases ask different
    questions (with and without "cursor"), so they never share a saved copy. A
    first page saved before there was a key cannot hide the other pages.
    """
    has_key = _api_key() is not None
    if has_key:
        params = {**params, "cursor": "*"}
    records = []
    total = None
    while True:
        page = _fetch_page(kind, params, cost, refresh, spending)
        meta = page.data.get("meta") or {}
        results = page.data.get("results") or []
        records += [(record, page.fetched_at) for record in results]
        if total is None:
            total = meta.get("count") or 0
        if not has_key or not results or not meta.get("next_cursor"):
            return records, total
        params = {**params, "cursor": meta["next_cursor"]}


def _search_text(name: str) -> str:
    """Keep only what belongs in a name.

    In an OpenAlex filter a comma starts a new filter, a pipe means "or", and
    AND, OR and NOT in capitals are commands.
    """
    text = re.sub(r"[^\w.'’-]|_", " ", unicodedata.normalize("NFC", name))
    words = [word for word in text.split() if any(letter.isalnum() for letter in word)]
    return " ".join(word.lower() if word in {"AND", "OR", "NOT"} else word for word in words)


def _last_name(name: str) -> str:
    """Handles "Fake Person", "Person, Fake" and "Fake Person, Jr."."""
    words = name.split(",")[0].split()
    while len(words) > 1 and words[-1].strip(".").lower() in NAME_ENDINGS:
        words.pop()
    return words[-1] if words else ""


def _short_id(address: str) -> str:
    """https://openalex.org/A123 becomes A123."""
    return address.rsplit("/", 1)[-1]


def _title(work: dict) -> str:
    return (work.get("title") or work.get("display_name") or "").strip()


def _researcher_name(conn: psycopg.Connection, researcher_id: int) -> str:
    row = conn.execute("SELECT name FROM researchers WHERE id = %s", (researcher_id,)).fetchone()
    if not row:
        raise LoaderError(f"There is no researcher with id {researcher_id}.")
    return row[0]


def _researcher_ids(conn: psycopg.Connection, researcher_id: int | None) -> list[int]:
    if researcher_id is not None:
        return [researcher_id]
    return [row[0] for row in conn.execute("SELECT id FROM researchers ORDER BY id")]


def _count_suggestions(conn: psycopg.Connection, researcher_id: int) -> int:
    return conn.execute(
        "SELECT count(*) FROM name_matches"
        " WHERE researcher_id = %s AND outside_system = 'openalex'",
        (researcher_id,),
    ).fetchone()[0]


def _save_candidate(
    conn: psycopg.Connection, researcher_id: int, author: dict, fetched_at: datetime
) -> None:
    author_id = _short_id(author["id"])
    evidence = {
        "other_names": author.get("display_name_alternatives") or [],
        "orcid": author.get("orcid"),
        "works_count": author.get("works_count"),
        "topics": [topic["display_name"] for topic in author.get("topics") or []],
        "schools": [
            {"name": item["institution"]["display_name"], "years": item.get("years") or []}
            for item in author.get("affiliations") or []
        ],
    }
    source_id = save_source(
        conn, f"https://openalex.org/{author_id}", "OpenAlex", fetched_at, LICENSE
    )
    # A rerun never touches status, score or decided_at. The last line keeps an
    # old saved answer from replacing newer evidence.
    conn.execute(
        "INSERT INTO name_matches"
        " (researcher_id, outside_system, outside_id, outside_name, evidence, source_id)"
        " VALUES (%s, 'openalex', %s, %s, %s, %s)"
        " ON CONFLICT (researcher_id, outside_system, outside_id) DO UPDATE SET"
        " outside_name = EXCLUDED.outside_name, evidence = EXCLUDED.evidence,"
        " source_id = EXCLUDED.source_id"
        " WHERE (SELECT fetched_at FROM sources WHERE id = EXCLUDED.source_id) <= %s",
        (researcher_id, author_id, author["display_name"], Jsonb(evidence), source_id, fetched_at),
    )


def _save_paper(conn: psycopg.Connection, work: dict, fetched_at: datetime) -> int:
    """Save the paper and its topics. Returns the paper's id."""
    openalex_id = _short_id(work["id"])
    # Two professors can share a paper, and one saved answer can be older.
    newer = conn.execute(
        "SELECT papers.id FROM papers JOIN sources ON sources.id = papers.source_id"
        " WHERE openalex_id = %s AND fetched_at > %s",
        (openalex_id, fetched_at),
    ).fetchone()
    if newer:
        return newer[0]
    source_id = save_source(
        conn, f"https://openalex.org/{openalex_id}", "OpenAlex", fetched_at, LICENSE
    )
    paper_id = conn.execute(
        "INSERT INTO papers (openalex_id, title, year, abstract, source_id)"
        " VALUES (%s, %s, %s, %s, %s)"
        " ON CONFLICT (openalex_id) DO UPDATE SET title = EXCLUDED.title, year = EXCLUDED.year,"
        " abstract = EXCLUDED.abstract, source_id = EXCLUDED.source_id RETURNING id",
        (
            openalex_id,
            _title(work),
            work.get("publication_year"),
            rebuild_abstract(work.get("abstract_inverted_index")),
            source_id,
        ),
    ).fetchone()[0]
    _save_topics(conn, paper_id, work.get("topics") or [])
    return paper_id


def _save_topics(conn: psycopg.Connection, paper_id: int, topics: list[dict]) -> None:
    """Make the paper's topics match the answer, removing ones it no longer has."""
    topic_ids = []
    for topic in topics:
        name = topic["display_name"]
        conn.execute("INSERT INTO topics (name) VALUES (%s) ON CONFLICT (name) DO NOTHING", (name,))
        topic_id = conn.execute("SELECT id FROM topics WHERE name = %s", (name,)).fetchone()[0]
        conn.execute(
            "INSERT INTO paper_topics (paper_id, topic_id, score) VALUES (%s, %s, %s)"
            " ON CONFLICT (paper_id, topic_id) DO UPDATE SET score = EXCLUDED.score",
            (paper_id, topic_id, topic.get("score")),
        )
        topic_ids.append(topic_id)
    conn.execute(
        "DELETE FROM paper_topics WHERE paper_id = %s AND NOT topic_id = ANY(%s::integer[])",
        (paper_id, topic_ids),
    )


def _author_on_paper(work: dict, author_id: str) -> tuple[str | None, str | None]:
    """The name and school printed on this paper for this author, if shown."""
    for item in work.get("authorships") or []:
        if _short_id((item.get("author") or {}).get("id") or "") == author_id:
            schools = item.get("raw_affiliation_strings") or [
                school["display_name"] for school in item.get("institutions") or []
            ]
            return item.get("raw_author_name"), "; ".join(filter(None, schools)) or None
    return None, None


def _link_paper(
    conn: psycopg.Connection,
    researcher_id: int,
    paper_id: int,
    match_id: int,
    name: str | None,
    school: str | None,
) -> bool:
    """Link the paper. False if another confirmed record already links it."""
    row = conn.execute(
        "INSERT INTO researcher_papers"
        " (researcher_id, paper_id, name_match_id, name_on_paper, school_on_paper)"
        " VALUES (%s, %s, %s, %s, %s)"
        " ON CONFLICT (researcher_id, paper_id) DO UPDATE SET"
        " name_on_paper = EXCLUDED.name_on_paper, school_on_paper = EXCLUDED.school_on_paper"
        " WHERE researcher_papers.name_match_id = EXCLUDED.name_match_id RETURNING id",
        (researcher_id, paper_id, match_id, name, school),
    ).fetchone()
    return row is not None


def _missing_warning(loaded: int, total: int, things: str) -> list[str]:
    if loaded >= total:
        return []
    fix = (
        "Run again with --refresh to try for the rest."
        if _api_key()
        else "Add a free OPENALEX_API_KEY to .env to get the rest."
    )
    return [f"  WARNING: Loaded {loaded} of {total} {things}. {fix}"]


def _describe_candidates(summary: CandidateSummary, wide: bool) -> list[str]:
    lines = [f"{summary.name}: author records found: {summary.found}, new: {summary.new}."]
    if summary.no_name:
        lines.append(f"  Skipped {summary.no_name} with no name.")
    if not summary.found and not wide:
        lines.append("  Try again with --wide to search the last name only.")
    return lines + _missing_warning(summary.found, summary.total, "author records")


def _describe_papers(summary: PaperSummary) -> list[str]:
    if not summary.confirmed:
        return [f"{summary.name}: no confirmed OpenAlex record yet, so no papers loaded."]
    lines = [f"{summary.name}: papers linked: {summary.linked}."]
    notes = [
        (summary.no_title, "Skipped, no title"),
        (summary.marked_wrong, "Skipped, a person marked it wrong"),
        (summary.other_record, "Already linked through another confirmed record"),
        (summary.author_not_shown, "OpenAlex does not show the author's name or school"),
    ]
    lines += [f"  {note}: {count}." for count, note in notes if count]
    return lines + _missing_warning(summary.loaded, summary.total, "papers")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m loaders.openalex",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    candidates = commands.add_parser("candidates", help="suggest author records")
    candidates.add_argument("--wide", action="store_true", help="search the last name only")
    papers = commands.add_parser("papers", help="load papers of confirmed records")
    for command in (candidates, papers):
        command.add_argument("--researcher", type=int, metavar="ID", help="default: everyone")
        command.add_argument("--refresh", action="store_true", help="ask OpenAlex again")
    args = parser.parse_args(argv)

    spending = Spending()
    lines = []
    try:
        with connect() as conn:
            if args.command == "candidates":
                for one_id in _researcher_ids(conn, args.researcher):
                    summary = find_candidates(conn, one_id, args.wide, args.refresh, spending)
                    lines += _describe_candidates(summary, args.wide)
            else:
                for summary in load_papers(conn, args.researcher, args.refresh, spending):
                    lines += _describe_papers(summary)
    except (FetchError, LoaderError) as error:
        # An error undoes the whole run, so do not print the summaries.
        print(
            f"Error: {error} (Nothing from this run was added to the database.)",
            file=sys.stderr,
        )
        return 1

    # Printed only now, when the changes are really saved.
    print("\n".join(lines or ["There are no researchers yet."]))
    if args.command == "papers":
        who = args.researcher or "RESEARCHER_ID"
        print(f"\nNext, check each paper by eye: {REVIEW} papers {who}")
    else:
        print(f"\nNext: {REVIEW} list")
    return 0


if __name__ == "__main__":
    sys.exit(main())
