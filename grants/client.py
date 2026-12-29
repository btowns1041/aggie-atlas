"""Ask Grants.gov for open grants. loaders/fetch.py saves every answer.

Guide: https://www.grants.gov/api/api-guide (no key needed).

Checked with live calls on 2026-12-29:
- Paging works with "startRecordNum" (counting from 0) and "rows". The guide does
  not explain this. Asking past the end gives an empty list.
- An unknown id answers with status 200 and a message in "errorMessages".
- The guide gives no rate limit, so this waits between calls.
"""

import time
from collections.abc import Callable
from datetime import datetime, timedelta

from grants.deadlines import EASTERN
from grants.parse import OTHERS, PUBLIC_COLLEGES, UNRESTRICTED
from loaders.fetch import Fetched, fetch_json

API = "https://api.grants.gov/v1/api"
FOLDER = "grants_gov"
# "06" alone finds none of NSF's open grants, because NSF marks them 25 or 99.
ELIGIBILITIES = "|".join([PUBLIC_COLLEGES, OTHERS, UNRESTRICTED])
ROWS = 250
PAUSE_SECONDS = 1.0
DETAILS_MAX_AGE = timedelta(days=30)


class GrantsGovError(RuntimeError):
    """Grants.gov answered with something we cannot use."""


def _check(answer: dict) -> dict:
    """Runs before an answer is saved, so an error is never kept as a copy.

    Also drops "token", a short-lived code we do not need.
    """
    data = answer.get("data")
    if answer.get("errorcode") != 0 or not isinstance(data, dict):
        raise GrantsGovError(f"Grants.gov refused: {answer.get('msg')!r}")
    problems = data.get("errorMsgs") or data.get("errorMessages")
    if problems:
        raise GrantsGovError(f"Grants.gov refused: {problems}")
    return {"data": data}


def _ask(endpoint: str, body: dict, refresh: bool = False) -> Fetched:
    page = fetch_json(
        FOLDER, f"{API}/{endpoint}", body=body, clean=_check, refresh=refresh
    )
    if not page.from_copy:
        time.sleep(PAUSE_SECONDS)
    return page


def list_open(now: datetime, refresh: bool = False) -> list[dict]:
    """Every posted grant A&T may be able to apply for.

    A saved list is reused only on the day it was fetched, because grants are
    added and removed daily.
    """
    found: dict[str, dict] = {}
    start = 0
    while True:
        body = {
            "rows": ROWS,
            "startRecordNum": start,
            "oppStatuses": "posted",
            "eligibilities": ELIGIBILITIES,
        }
        page = _ask("search2", body, refresh)
        if page.fetched_at.astimezone(EASTERN).date() != now.astimezone(EASTERN).date():
            page = _ask("search2", body, refresh=True)
        hits, total = page.data["data"]["oppHits"], page.data["data"]["hitCount"]
        found.update({str(hit["id"]): hit for hit in hits})
        start += len(hits)
        if start >= total or not hits:
            break
    # A half-read list would make real grants look withdrawn, so refuse it. This
    # also happens if a grant is added or removed while we are paging.
    if not found or len(found) != total:
        raise GrantsGovError(f"Expected {total} grants but got {len(found)}. Run again later, "
                             "or with --refresh-list.")
    return list(found.values())


def get_details(
    grants_gov_id: str, now: datetime, changed: Callable[[dict], bool] = lambda data: False
) -> Fetched:
    """Description, amounts and eligibility for one grant.

    A saved answer is reused unless it is over 30 days old, or changed(data) says
    that today's list disagrees with it.
    """
    body = {"opportunityId": int(grants_gov_id)}
    page = _ask("fetchOpportunity", body)
    if page.from_copy and (now - page.fetched_at > DETAILS_MAX_AGE or changed(page.data["data"])):
        page = _ask("fetchOpportunity", body, refresh=True)
    return page
