"""Research map routes, under /api/research: search, one professor, link graph."""

import logging
from typing import Annotated

import psycopg
from fastapi import APIRouter, HTTPException, Path, Query
from psycopg.rows import dict_row
from pydantic import StringConstraints

from ontology.loader import load_ontology
from search import ranking
from web.database import Database
from web.graph import expand, fetch_object
from web.guards import NoZeroByte
from web.reasons import build_reason, linked_grants, linked_papers

router = APIRouter()
log = logging.getLogger(__name__)
ONTOLOGY = load_ontology()
MAX_RESULTS = 5

ObjectId = Annotated[int, Path(gt=0, lt=2**31)]
# 500 is also the longest query that a rating can store.
Interest = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500), NoZeroByte, Query()
]


def load_researcher(conn: psycopg.Connection, researcher_id: int) -> dict | None:
    """Who they are, with a source for each fact."""
    with conn.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            "SELECT r.id, r.name, r.department, r.profile_url, r.takes_undergrads,"
            " json_build_object('url', s.url, 'name', s.name, 'fetched_at', s.fetched_at)"
            " AS source,"
            " CASE WHEN u.id IS NOT NULL THEN"
            " json_build_object('url', u.url, 'name', u.name, 'fetched_at', u.fetched_at)"
            " END AS takes_undergrads_source"
            " FROM researchers r JOIN sources s ON s.id = r.source_id"
            " LEFT JOIN sources u ON u.id = r.takes_undergrads_source_id WHERE r.id = %s",
            (researcher_id,),
        ).fetchone()


@router.get("/search")
def search(q: Interest, db: Database) -> dict:
    """Up to five professors for an interest, each with papers or grants as the reason."""
    try:
        ranked = ranking.rank_researchers(db, q, limit=MAX_RESULTS)
    except NotImplementedError:
        # Say so. Never fall back to an ordinary list that looks like results.
        return {"built": False, "query": q, "results": [], "without_reason": 0}

    results, without_reason = [], 0
    for item in ranked[:MAX_RESULTS]:
        researcher = load_researcher(db, item.researcher_id)
        reason = build_reason(db, item.researcher_id, item.paper_ids, item.grant_ids)
        if researcher is None or reason is None:
            # Every match must show a reason, so this one cannot be shown.
            log.warning("Search result %s has no paper or grant to show", item.researcher_id)
            without_reason += 1
            continue
        results.append({"researcher": researcher, "reason": reason})
    return {"built": True, "query": q, "results": results, "without_reason": without_reason}


@router.get("/researchers/{researcher_id}")
def researcher_page(researcher_id: ObjectId, db: Database) -> dict:
    researcher = load_researcher(db, researcher_id)
    if researcher is None:
        raise HTTPException(404, "No such professor")
    with db.cursor(row_factory=dict_row) as cursor:
        topics = cursor.execute(
            "SELECT t.id, t.name, count(*) AS papers FROM researcher_papers rp"
            " JOIN paper_topics pt ON pt.paper_id = rp.paper_id"
            " JOIN topics t ON t.id = pt.topic_id"
            " WHERE rp.researcher_id = %s GROUP BY t.id, t.name ORDER BY papers DESC, t.name",
            (researcher_id,),
        ).fetchall()
    return {
        "researcher": researcher,
        "papers": linked_papers(db, researcher_id),
        "grants": linked_grants(db, researcher_id),
        "topics": topics,
    }


@router.get("/graph/{type_name}/{key}")
def graph(type_name: str, key: ObjectId, db: Database) -> dict:
    """One object and everything linked to it, for any type in the ontology."""
    if type_name not in ONTOLOGY.active_objects:
        raise HTTPException(404, "No such kind of record")
    picture = expand(db, ONTOLOGY, type_name, key)
    if picture is None:
        raise HTTPException(404, "No such record")
    source_id = fetch_object(db, ONTOLOGY, type_name, key).get("source_id")
    picture["source"] = fetch_object(db, ONTOLOGY, "Source", source_id) if source_id else None
    return picture
