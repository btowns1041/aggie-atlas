"""The review page's data, under /api/review: a person decides which outside
records are our professors, and checks the papers those records brought in.

The rules live in loaders/matches.py. Scores and hand labels are never sent, so
the page cannot hint at an answer. It is only told which records have a different
name, because there are too many of those to read one by one.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, ConfigDict, StringConstraints

from loaders import matches
from loaders.review import RUN, evidence_lines
from matching.clear import has_other_name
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


def _source(row: dict) -> dict:
    return {"url": row["url"], "name": row["source_name"], "fetched_at": row["fetched_at"]}


@router.get("/researchers")
def researchers(db: Database) -> list[dict]:
    """Every professor, with how much is checked."""
    return matches.list_progress(db)


@router.get("/researchers/{researcher_id}")
def one_researcher(researcher_id: Id, db: Database) -> dict:
    try:
        researcher = matches.get_researcher(db, researcher_id)
    except matches.MatchError as error:
        raise HTTPException(404, str(error)) from None
    found = matches.list_matches(db, researcher_id, status=None)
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
                "automatic": match["decided_by"] == "rule",
                "other_name": has_other_name(
                    match["researcher"], match["outside_name"], match["evidence"]
                ),
                "evidence": evidence_lines(match["system"], match["evidence"]),
                "papers_to_remove": match["papers_to_remove"],
                "grants_to_remove": match["grants_to_remove"],
                "source": _source(match),
            }
            for match in found
        ],
        "papers": [
            {**paper, "source": _source(paper)}
            for paper in matches.list_papers(db, researcher_id, show_all=True)
        ],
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
