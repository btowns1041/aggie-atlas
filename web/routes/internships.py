"""Internship map routes, under /api/internships."""

from datetime import date
from typing import Annotated

import psycopg
from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from internships import store
from internships.topics import sort_typed_topics
from internships.validate import parse_entry, split_list
from web.database import Database
from web.guards import NoZeroByte

router = APIRouter()

Id = Annotated[int, Path(gt=0, lt=2**31)]
FilterId = Annotated[int | None, Query(gt=0, lt=2**31)]
MAX_LIST_TEXT = 8000
ListText = Annotated[str, NoZeroByte, Field(max_length=MAX_LIST_TEXT)]
TypedTopics = Annotated[str, NoZeroByte, Query(max_length=MAX_LIST_TEXT)]


class CompanyForm(BaseModel):
    """What the form sends. The real checks are in internships/validate.py."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, NoZeroByte, Field(max_length=1000)]
    majors: ListText
    topics: ListText
    job_page_url: Annotated[str, NoZeroByte, Field(max_length=4000)]
    source_url: Annotated[str, NoZeroByte, Field(max_length=4000)]
    last_checked_on: Annotated[str, NoZeroByte, Field(max_length=50)]


@router.get("/companies")
def companies(db: Database, major_id: FilterId = None, topic_id: FilterId = None) -> dict:
    return {
        "companies": store.list_companies(db, date.today(), major_id, topic_id),
        "choices": store.filter_choices(db),
        "stale_after_days": store.STALE_AFTER_DAYS,
    }


@router.get("/companies/{company_id}")
def company(company_id: Id, db: Database) -> dict:
    found = store.get_company(db, company_id, date.today())
    if found is None:
        raise HTTPException(404, "There is no company with this number.")
    return {
        "company": found,
        "labs": store.labs_sharing_a_topic(db, company_id),
        "stale_after_days": store.STALE_AFTER_DAYS,
    }


@router.get("/topic-check")
def topic_check(db: Database, typed: TypedTopics = "") -> dict:
    """Which typed topics match exactly, and suggestions for the others."""
    matched, unmatched = sort_typed_topics(split_list(typed), store.paper_topic_names(db))
    return {
        "matched": matched,
        "unmatched": [{"typed": name, "suggestions": found} for name, found in unmatched.items()],
    }


def _save(db: psycopg.Connection, form: CompanyForm, company_id: int | None = None) -> dict:
    entry, problems = parse_entry(form.model_dump(), date.today())
    if entry is None:
        raise HTTPException(422, "\n".join(problems))
    try:
        return {"id": store.save_company(db, entry, company_id)}
    except (store.NameTaken, psycopg.errors.UniqueViolation):
        raise HTTPException(409, "Another entry already has this company name.") from None
    except LookupError:
        raise HTTPException(404, "There is no company with this number.") from None


@router.post("/companies", status_code=201)
def add_company(form: CompanyForm, db: Database) -> dict:
    return _save(db, form)


@router.post("/companies/{company_id}")
def edit_company(company_id: Id, form: CompanyForm, db: Database) -> dict:
    return _save(db, form, company_id)


@router.post("/companies/{company_id}/checked")
def checked_today(company_id: Id, db: Database) -> dict:
    today = date.today()
    if not store.mark_checked(db, company_id, today):
        raise HTTPException(404, "There is no company with this number.")
    return {"last_checked_on": today}
