"""Grant finder data, under /api/grants: open grants, one grant, and matches.

Everything leaves here as JSON. The scripts in web/static/grants/ put it on the
page as plain text. Ratings go to web/routes/ratings.py.
"""

from datetime import date
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg.rows import dict_row

from grants import queries
from grants.deadlines import today_eastern
from grants.matching import match_grants
from grants.parse import eligibility_summary
from web.database import Database
from web.reasons import with_reasons

router = APIRouter()

# Postgres integer ids stop here. A bigger number would be a database error.
MAX_ID = 2_147_483_647
SHOWN_MATCHES = 10


def get_today() -> date:
    """Worked out on every request, so a grant disappears once its day has passed."""
    return today_eastern()


Today = Annotated[date, Depends(get_today)]


def _summary(grant: dict) -> dict:
    return {
        "id": grant["id"],
        "title": grant["title"],
        "agency": grant["agency"],
        "closes_on": grant["closes_on"],
        "award_floor": grant["award_floor"],
        "award_ceiling": grant["award_ceiling"],
        "public_university": eligibility_summary(grant["eligibility"]),
    }


def _source(grant: dict) -> dict:
    return {"url": grant["source_url"], "name": grant["source_name"],
            "fetched_at": grant["fetched_at"]}


@router.get("")
def list_grants(
    conn: Database,
    today: Today,
    agency: Annotated[str, Query(max_length=300)] = "",
    title: Annotated[str, Query(max_length=200)] = "",
    deadline: Literal["", "30", "90", "365", "none"] = "",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
):
    # Postgres refuses text with a zero byte.
    if "\x00" in agency or "\x00" in title:
        raise HTTPException(422, "That search contains a character that is not allowed.")
    filters = queries.Filters(agency=agency, title=title.strip(), deadline=deadline)
    found = queries.list_grants(conn, today, filters, page)
    return {
        "today": today,
        "total": found["total"],
        "page": page,
        "page_size": queries.PAGE_SIZE,
        "grants": [_summary(grant) for grant in found["grants"]],
        "agencies": queries.list_agencies(conn, today),
    }


@router.get("/researchers")
def list_researchers(conn: Database):
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute("SELECT id, name, department FROM researchers"
                           " ORDER BY name, id").fetchall()


@router.get("/matches")
def list_matches(
    conn: Database, today: Today, researcher_id: Annotated[int, Query(ge=1, le=MAX_ID)]
):
    """Brandon's matches, each with the professor's own records as the reason."""
    _need_researcher(conn, researcher_id)
    grants = {grant["id"]: grant for grant in queries.open_grants(conn, today)}
    try:
        matches = match_grants(conn, researcher_id, list(grants), SHOWN_MATCHES)
    except NotImplementedError:
        return {"built": False, "open_grants": len(grants), "matches": [], "without_reason": 0}

    # Leave out any that is not one of the open grants we handed over.
    still_open = [match for match in matches[:SHOWN_MATCHES] if match.opportunity_id in grants]
    explained, without_reason = with_reasons(conn, [(researcher_id, m) for m in still_open])
    shown = []
    for match, reason in explained:
        grant = grants[match.opportunity_id]
        shown.append({**_summary(grant), "source": _source(grant), "reasons": _as_list(reason)})
    return {"built": True, "open_grants": len(grants), "matches": shown,
            "without_reason": without_reason}


def _as_list(reason: dict) -> list[dict]:
    """The page shows one list, papers first."""
    records = [("paper", paper) for paper in reason["papers"]]
    records += [("grant", grant) for grant in reason["grants"]]
    return [{"kind": kind, "title": record["title"], "source": record["source"]}
            for kind, record in records]


def _need_researcher(conn: psycopg.Connection, researcher_id: int) -> None:
    if not conn.execute("SELECT 1 FROM researchers WHERE id = %s", (researcher_id,)).fetchone():
        raise HTTPException(404, "That professor is not in the database.")


@router.get("/{grant_id:int}")
def get_grant(conn: Database, today: Today, grant_id: int):
    found = queries.open_grants(conn, today, [grant_id]) if 1 <= grant_id <= MAX_ID else []
    if not found:
        raise HTTPException(404, "This grant has closed, was withdrawn, or does not exist.")
    grant = found[0]
    return {
        **_summary(grant),
        "opportunity_number": grant["opportunity_number"],
        "opens_on": grant["opens_on"],
        "description": grant["description"],
        "eligibility": grant["eligibility"],
        "source": _source(grant),
    }
