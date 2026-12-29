"""Internship map: pages under /internships and data under /api/internships.

Handlers open the connection themselves, not through a "yield" dependency.
FastAPI finishes those after the answer is sent, so a page could hear "saved"
before the change was really saved.
"""

from datetime import date
from typing import Annotated
from urllib.parse import urlsplit

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from db.connection import connect
from internships import store
from internships.topics import sort_typed_topics
from internships.validate import parse_entry, split_list

router = APIRouter()

Id = Annotated[int, Path(gt=0, lt=2**31)]
FilterId = Annotated[int | None, Query(gt=0, lt=2**31)]
MAX_LIST_TEXT = 8000
ListText = Annotated[str, Field(max_length=MAX_LIST_TEXT)]


def only_from_this_app(request: Request) -> None:
    """Refuse a change that another website tries to send through the browser.

    A browser always adds Origin, the site a request came from, to a POST, and a
    page cannot fake it. It must be this same app. The host must also be this
    computer, so a site that points its own domain at 127.0.0.1 is refused.
    """
    host = request.headers.get("host", "")
    try:
        name = urlsplit(f"//{host}").hostname
    except ValueError:
        name = None
    if name not in ("localhost", "127.0.0.1") or request.headers.get("origin") != f"http://{host}":
        raise HTTPException(403, "Changes are only accepted from this app's own pages.")
    # Plain HTML forms on other sites cannot send JSON.
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(415, "Send JSON.")


class CompanyForm(BaseModel):
    """What the form sends. The real checks are in internships/validate.py."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(max_length=1000)]
    majors: ListText
    topics: ListText
    job_page_url: Annotated[str, Field(max_length=4000)]
    source_url: Annotated[str, Field(max_length=4000)]
    last_checked_on: Annotated[str, Field(max_length=50)]


# Pages


def _page(title: str, fragment: str, script: str) -> str:
    # Imported here because web/layout.py is written in Phase 4.
    from web.layout import render_page

    return render_page(
        title, f"internships/{fragment}", script=f"internships/{script}", active="/internships"
    )


@router.get("/internships", response_class=HTMLResponse)
def list_page():
    return _page("Find companies", "page.html", "list.js")


@router.get("/internships/new", response_class=HTMLResponse)
def new_page():
    return _page("Add a company", "form.html", "form.js")


@router.get("/internships/{company_id}", response_class=HTMLResponse)
def company_page(company_id: Id):
    return _page("Company", "company.html", "company.js")


@router.get("/internships/{company_id}/edit", response_class=HTMLResponse)
def edit_page(company_id: Id):
    return _page("Edit a company", "form.html", "form.js")


# Data


@router.get("/api/internships/companies")
def companies(major_id: FilterId = None, topic_id: FilterId = None) -> dict:
    with connect() as conn:
        return {
            "companies": store.list_companies(conn, date.today(), major_id, topic_id),
            "choices": store.filter_choices(conn),
            "stale_after_days": store.STALE_AFTER_DAYS,
        }


@router.get("/api/internships/companies/{company_id}")
def company(company_id: Id) -> dict:
    with connect() as conn:
        found = store.get_company(conn, company_id, date.today())
        if found is None:
            raise HTTPException(404, "There is no company with this number.")
        return {
            "company": found,
            "labs": store.labs_sharing_a_topic(conn, company_id),
            "stale_after_days": store.STALE_AFTER_DAYS,
        }


@router.get("/api/internships/topic-check")
def topic_check(typed: Annotated[str, Query(max_length=MAX_LIST_TEXT)] = "") -> dict:
    """Which typed topics match exactly, and suggestions for the others."""
    with connect() as conn:
        matched, unmatched = sort_typed_topics(split_list(typed), store.paper_topic_names(conn))
    return {
        "matched": matched,
        "unmatched": [{"typed": name, "suggestions": found} for name, found in unmatched.items()],
    }


def _save(form: CompanyForm, company_id: int | None) -> dict:
    entry, problems = parse_entry(form.model_dump(), date.today())
    if entry is None:
        raise HTTPException(422, "\n".join(problems))
    try:
        with connect() as conn:
            return {"id": store.save_company(conn, entry, company_id)}
    except (store.NameTaken, psycopg.errors.UniqueViolation):
        raise HTTPException(409, "Another entry already has this company name.") from None
    except LookupError:
        raise HTTPException(404, "There is no company with this number.") from None


@router.post(
    "/api/internships/companies", status_code=201, dependencies=[Depends(only_from_this_app)]
)
def add_company(form: CompanyForm) -> dict:
    return _save(form, None)


@router.post("/api/internships/companies/{company_id}", dependencies=[Depends(only_from_this_app)])
def edit_company(company_id: Id, form: CompanyForm) -> dict:
    return _save(form, company_id)


@router.post(
    "/api/internships/companies/{company_id}/checked", dependencies=[Depends(only_from_this_app)]
)
def checked_today(company_id: Id) -> dict:
    today = date.today()
    with connect() as conn:
        if not store.mark_checked(conn, company_id, today):
            raise HTTPException(404, "There is no company with this number.")
    return {"last_checked_on": today}
