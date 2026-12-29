"""Load open federal grants from Grants.gov into the opportunities table.

    python -m grants.load --limit 5     a small try
    python -m grants.load               everything, about 20 minutes the first time

Safe to run again. Saved answers are reused, a grant already in the table is
updated instead of added twice. If it stops halfway, run it again.
"""

import argparse
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

import psycopg

from db.connection import connect
from grants.client import GrantsGovError, get_details, list_open
from grants.deadlines import today_eastern
from grants.parse import clean_line, eligibility_text, html_to_text, parse_amount, parse_date
from loaders.fetch import FetchError
from loaders.sources import save_source

SOURCE_NAME = "Grants.gov"
# Stop if this many grants in a row fail, because then the site has a problem.
MAX_FAILURES_IN_A_ROW = 5


def official_url(grants_gov_id: str) -> str:
    return f"https://www.grants.gov/search-results-detail/{int(grants_gov_id)}"


@dataclass
class Report:
    listed: int = 0
    saved: int = 0
    withdrawn: int = 0
    problems: list[str] = field(default_factory=list)


def to_row(hit: dict, details: dict) -> dict:
    """One opportunities row from a list entry and its details."""
    synopsis = details.get("synopsis") or {}
    title = clean_line(hit["title"])
    if not title:
        raise ValueError("the title is empty")
    return {
        "grants_gov_id": str(int(hit["id"])),
        "opportunity_number": clean_line(hit["number"]),
        "title": title,
        "agency": clean_line(hit["agency"]) or clean_line(hit["agencyCode"]),
        "description": html_to_text(synopsis.get("synopsisDesc")) or None,
        "eligibility": eligibility_text(synopsis),
        "opens_on": parse_date(hit.get("openDate")),
        # From the list, which is fetched daily. Details can be 30 days old.
        "closes_on": parse_date(hit.get("closeDate")),
        "award_floor": parse_amount(synopsis.get("awardFloor")),
        "award_ceiling": parse_amount(synopsis.get("awardCeiling")),
    }


def save_opportunity(conn: psycopg.Connection, row: dict, source_id: int) -> None:
    conn.execute(
        """
        INSERT INTO opportunities (grants_gov_id, opportunity_number, title, agency,
            description, eligibility, opens_on, closes_on, award_floor, award_ceiling,
            source_id)
        VALUES (%(grants_gov_id)s, %(opportunity_number)s, %(title)s, %(agency)s,
            %(description)s, %(eligibility)s, %(opens_on)s, %(closes_on)s,
            %(award_floor)s, %(award_ceiling)s, %(source_id)s)
        ON CONFLICT (grants_gov_id) DO UPDATE SET
            opportunity_number = EXCLUDED.opportunity_number, title = EXCLUDED.title,
            agency = EXCLUDED.agency, description = EXCLUDED.description,
            eligibility = EXCLUDED.eligibility, opens_on = EXCLUDED.opens_on,
            closes_on = EXCLUDED.closes_on, award_floor = EXCLUDED.award_floor,
            award_ceiling = EXCLUDED.award_ceiling, source_id = EXCLUDED.source_id
        """,
        {**row, "source_id": source_id},
    )


def _deadline_changed(hit: dict):
    def changed(details: dict) -> bool:
        saved = (details.get("synopsis") or {}).get("responseDate")
        return parse_date(saved) != parse_date(hit.get("closeDate"))

    return changed


def remove_withdrawn(conn: psycopg.Connection, listed_ids: list[str], today: date) -> int:
    """Delete grants that left the list before their deadline.

    An agency can withdraw a grant early, and then it must not show. Grants whose
    deadline has passed also leave the list. Those stay in the table, hidden by
    the page, so that old ratings can still be looked up.
    """
    return conn.execute(
        "DELETE FROM opportunities WHERE NOT grants_gov_id = ANY(%s)"
        " AND (closes_on IS NULL OR closes_on >= %s)",
        (listed_ids, today),
    ).rowcount


def load(
    conn: psycopg.Connection,
    limit: int | None = None,
    refresh_list: bool = False,
    now: datetime | None = None,
) -> Report:
    """Does not commit. The caller does, as docs/INTERFACES.md asks."""
    now = now or datetime.now(UTC)
    hits = list_open(now, refresh=refresh_list)
    report = Report(listed=len(hits))

    # Ask Grants.gov first and write afterwards, so the database is not kept
    # waiting. Every answer is saved, so running again picks up where this stopped.
    ready = []
    in_a_row = 0
    for hit in hits[:limit]:
        try:
            details = get_details(hit["id"], now, changed=_deadline_changed(hit))
            ready.append((to_row(hit, details.data["data"]), details.fetched_at))
            in_a_row = 0
        except (FetchError, GrantsGovError, ValueError, KeyError) as error:
            report.problems.append(f"{hit.get('id')}: {type(error).__name__}: {error}")
            in_a_row += 1
            if in_a_row == MAX_FAILURES_IN_A_ROW:
                report.problems.append("Stopped early: too many failures in a row.")
                break

    for row, fetched_at in ready:
        url = official_url(row["grants_gov_id"])
        save_opportunity(conn, row, save_source(conn, url, SOURCE_NAME, fetched_at))
        report.saved += 1
    # list_open only returns a complete list, so a missing grant is really gone.
    report.withdrawn = remove_withdrawn(
        conn, [str(hit["id"]) for hit in hits], today_eastern(now)
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Load open grants from Grants.gov")
    parser.add_argument("--limit", type=int, help="load only the first N grants")
    parser.add_argument("--refresh-list", action="store_true", help="ask for the list again")
    options = parser.parse_args()
    if options.limit is not None and options.limit < 0:
        parser.error("--limit cannot be negative")
    with connect() as conn:
        report = load(conn, options.limit, options.refresh_list)
    print(f"Listed on Grants.gov: {report.listed}. Saved: {report.saved}. "
          f"Withdrawn and removed: {report.withdrawn}. Problems: {len(report.problems)}.")
    for problem in report.problems:
        print("  ", problem)
    raise SystemExit(1 if report.problems else 0)


if __name__ == "__main__":
    main()
