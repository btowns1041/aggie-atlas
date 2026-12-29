"""Grant finder pages: open grants, one grant, and matches for a professor.

The pages are fixed HTML. Outside text only leaves here as JSON, and the scripts
in web/static/grants/ put it on the page as plain text.
"""

from datetime import date  # noqa: I001 (sorted once web/__init__.py from Phase 4 is merged)
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from grant_matching.matching import match_grants
from grants import queries
from grants.deadlines import today_eastern
from grants.parse import eligibility_summary
from web.db import get_conn
from web.layout import render_page

router = APIRouter()

# Postgres integer ids stop here. A bigger number would be a database error.
MAX_ID = 2_147_483_647
SHOWN_MATCHES = 10


def get_today() -> date:
    """Worked out on every request, so a grant disappears once its day has passed."""
    return today_eastern()


Conn = Annotated[psycopg.Connection, Depends(get_conn)]
Today = Annotated[date, Depends(get_today)]


# Pages


@router.get("/grants", response_class=HTMLResponse)
def grants_page():
    return render_page("Find grants", "grants/page.html", script="grants/list.js",
                       active="/grants")


@router.get("/grants/matches", response_class=HTMLResponse)
def matches_page():
    return render_page("Grant matches", "grants/matches.html", script="grants/matches.js",
                       active="/grants")


@router.get("/grants/{grant_id:int}", response_class=HTMLResponse)
def grant_page(grant_id: int):
    # The script reads the id from the address and asks /api/grants/<id>.
    return render_page("Grant", "grants/detail.html", script="grants/detail.js",
                       active="/grants")


# Data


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


@router.get("/api/grants")
def list_grants(
    conn: Conn,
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


@router.get("/api/grants/researchers")
def list_researchers(conn: Conn):
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute("SELECT id, name, department FROM researchers"
                           " ORDER BY name, id").fetchall()


@router.get("/api/grants/matches")
def list_matches(conn: Conn, today: Today, researcher_id: Annotated[int, Query(ge=1, le=MAX_ID)]):
    """Brandon's matches, each with the professor's own records as the reason."""
    _need_researcher(conn, researcher_id)
    grants = {grant["id"]: grant for grant in queries.open_grants(conn, today)}
    try:
        matches = match_grants(conn, researcher_id, list(grants), SHOWN_MATCHES)
    except NotImplementedError:
        return {"built": False, "open_grants": len(grants), "matches": [], "without_reason": 0}

    shown, without_reason = [], 0
    for match in matches[:SHOWN_MATCHES]:
        grant = grants.get(match.opportunity_id)
        if grant is None:  # Not one of the open grants we handed over.
            continue
        reasons = _reasons(conn, researcher_id, match)
        if not reasons:
            without_reason += 1
            continue
        shown.append({**_summary(grant), "source": _source(grant), "reasons": reasons})
    return {"built": True, "open_grants": len(grants), "matches": shown,
            "without_reason": without_reason}


def _need_researcher(conn: psycopg.Connection, researcher_id: int) -> None:
    if not conn.execute("SELECT 1 FROM researchers WHERE id = %s", (researcher_id,)).fetchone():
        raise HTTPException(404, "That professor is not in the database.")


def _reasons(conn: psycopg.Connection, researcher_id: int, match) -> list[dict]:
    """The papers and past grants behind a match, with sources to check.

    Joining through researcher_papers and researcher_grants means a record that
    is not confirmed as this professor's can never be shown as a reason.
    """
    values = {"researcher": researcher_id, "papers": list(match.paper_ids),
              "grants": list(match.grant_ids)}
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            """
            SELECT 'paper' AS kind, p.title, s.url, s.name, s.fetched_at
            FROM papers p JOIN researcher_papers r ON r.paper_id = p.id
            JOIN sources s ON s.id = p.source_id
            WHERE r.researcher_id = %(researcher)s AND p.id = ANY(%(papers)s::integer[])
            UNION ALL
            SELECT 'grant', g.title, s.url, s.name, s.fetched_at
            FROM grants g JOIN researcher_grants r ON r.grant_id = g.id
            JOIN sources s ON s.id = g.source_id
            WHERE r.researcher_id = %(researcher)s AND g.id = ANY(%(grants)s::integer[])
            """,
            values,
        ).fetchall()
    return [
        {"kind": row["kind"], "title": row["title"],
         "source": {"url": row["url"], "name": row["name"], "fetched_at": row["fetched_at"]}}
        for row in rows
    ]


@router.get("/api/grants/{grant_id:int}")
def get_grant(conn: Conn, today: Today, grant_id: int):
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


class GrantRating(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opportunity_id: Annotated[int, Field(ge=1, le=MAX_ID)]
    rating: Literal["good", "bad"]


@router.post("/api/grants/ratings", status_code=201)
def save_rating(rating: GrantRating, conn: Conn):
    """Save good or bad. Nothing about who clicked or which professor was chosen."""
    if not conn.execute(
        "SELECT 1 FROM opportunities WHERE id = %s", (rating.opportunity_id,)
    ).fetchone():
        raise HTTPException(404, "That grant is not in the database.")
    conn.execute(
        "INSERT INTO result_ratings (tester_type, query, result_type, result_id, rating)"
        " VALUES ('professor', 'grant match', 'Opportunity', %s, %s)",
        (rating.opportunity_id, rating.rating),
    )
    return {"saved": True}
