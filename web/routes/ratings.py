"""A tester marks one result good or bad. Used by the pages of phases 4 to 6.

Only the kind of tester is stored, never who they are.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from web.database import Database
from web.guards import NoZeroByte, only_from_this_app

router = APIRouter()


class Rating(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tester_type: Literal["student", "professor"]
    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500), NoZeroByte
    ]
    result_type: Literal["Researcher", "Opportunity", "Company"]
    result_id: int = Field(gt=0, lt=2**31)
    rating: Literal["good", "bad"]


@router.post("", status_code=201, dependencies=[Depends(only_from_this_app)])
def save_rating(rating: Rating, db: Database) -> dict:
    row = db.execute(
        "INSERT INTO result_ratings (tester_type, query, result_type, result_id, rating)"
        " VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (rating.tester_type, rating.query, rating.result_type, rating.result_id, rating.rating),
    ).fetchone()
    return {"id": row[0]}
