"""The review page's data, under /api/review: a person decides which outside
records are our professors, and checks the papers those records brought in.

The rules live in loaders/matches.py. Scores and hand labels are never sent, so
the page cannot hint at an answer.
"""

from collections import Counter
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Path
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, StringConstraints

from loaders import matches
from loaders.review import RUN, evidence_lines
from web.database import Database
from web.guards import NoZeroByte

router = APIRouter()

Id = Annotated[int, Path(gt=0, lt=2**31)]
# What a person runs after confirming a record. Loading uses the network and the
# small free OpenAlex allowance, so the page shows the command and never runs it.
LOAD = {"openalex": ("papers", "loaders.openalex papers"), "nsf": ("grants", "loaders.nsf grants")}


class MatchDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["confirmed", "rejected", "suggested"]


class PaperCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Literal["correct", "wrong"]
    note: Annotated[str, StringConstraints(max_length=1000), NoZeroByte] = ""


def _all_matches(db: psycopg.Connection, researcher_id: int | None = None) -> list[dict]:
    """Decided and undecided together, in id order, so a card never moves."""
    found = [
        {**match, "status": status}
        for status in ("suggested", "confirmed", "rejected")
        for match in matches.list_matches(db, researcher_id, status)
    ]
    return sorted(found, key=lambda match: match["id"])


def _sources(db: psycopg.Connection, rows: list[dict]) -> dict[str, dict]:
    """The source of each row, by web address."""
    with db.cursor(row_factory=dict_row) as cursor:
        found = cursor.execute(
            "SELECT url, name, fetched_at FROM sources WHERE url = ANY(%s)",
            ([row["url"] for row in rows],),
        ).fetchall()
    return {source["url"]: source for source in found}


def _linked_through(db: psycopg.Connection, table: str, researcher_id: int) -> Counter:
    """How many papers or grants each match brought to this researcher.

    A rejection removes at most this many. A paper stays if another confirmed
    match lists it, which loaders/matches.py decides.
    """
    assert table in ("researcher_papers", "researcher_grants")
    rows = db.execute(
        f"SELECT name_match_id, count(*) FROM {table} WHERE researcher_id = %s"
        " GROUP BY name_match_id",
        (researcher_id,),
    )
    return Counter(dict(rows.fetchall()))


@router.get("/researchers")
def researchers(db: Database) -> list[dict]:
    """Every professor, by name, with how much is checked."""
    total, decided = Counter(), Counter()
    for match in _all_matches(db):
        total[match["researcher_id"]] += 1
        decided[match["researcher_id"]] += match["status"] != "suggested"
    with db.cursor(row_factory=dict_row) as cursor:
        people = cursor.execute(
            "SELECT id, name, department FROM researchers ORDER BY name, id"
        ).fetchall()
    for person in people:
        verdicts = [
            paper["verdict"] for paper in matches.list_papers(db, person["id"], show_all=True)
        ]
        person["matches"] = {"done": decided[person["id"]], "total": total[person["id"]]}
        person["papers"] = {
            "done": sum(verdict is not None for verdict in verdicts), "total": len(verdicts)
        }
    return people


@router.get("/researchers/{researcher_id}")
def one_researcher(researcher_id: Id, db: Database) -> dict:
    try:
        researcher = matches.get_researcher(db, researcher_id)
    except matches.MatchError as error:
        raise HTTPException(404, str(error)) from None
    found = _all_matches(db, researcher_id)
    papers = matches.list_papers(db, researcher_id, show_all=True)
    sources = _sources(db, [*found, *papers])
    paper_links = _linked_through(db, "researcher_papers", researcher_id)
    grant_links = _linked_through(db, "researcher_grants", researcher_id)
    confirmed = {match["system"] for match in found if match["status"] == "confirmed"}
    return {
        "researcher": researcher,
        # Named one by one, so a score can never slip through.
        "matches": [
            {
                "id": match["id"],
                "system": match["system"],
                "outside_name": match["outside_name"],
                "status": match["status"],
                "evidence": evidence_lines(match["system"], match["evidence"]),
                "papers_linked": paper_links[match["id"]],
                "grants_linked": grant_links[match["id"]],
                "source": sources[match["url"]],
            }
            for match in found
        ],
        "papers": [{**paper, "source": sources[paper["url"]]} for paper in papers],
        "load": [
            {"records": records, "command": f"{RUN} {command} --researcher {researcher_id}"}
            for system, (records, command) in LOAD.items() if system in confirmed
        ],
    }


@router.post("/matches/{match_id}")
def decide(match_id: Id, decision: MatchDecision, db: Database) -> dict:
    try:
        done = matches.decide(db, [match_id], decision.status)
    except matches.MatchError as error:
        raise HTTPException(409, str(error)) from None
    return {"papers_removed": done.papers_removed, "grants_removed": done.grants_removed}


@router.post("/researchers/{researcher_id}/papers/{paper_id}")
def check_paper(researcher_id: Id, paper_id: Id, check: PaperCheck, db: Database) -> dict:
    try:
        unlinked = matches.check_papers(db, researcher_id, [paper_id], check.verdict, check.note)
    except matches.MatchError as error:
        raise HTTPException(409, str(error)) from None
    return {"linked": not unlinked}
