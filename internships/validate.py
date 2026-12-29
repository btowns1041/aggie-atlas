"""Check one company entry before it is saved.

The CSV importer and the web form both use parse_entry, so the same rules apply
however a company is typed in. Nothing here touches the database.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

FIELDS = ("name", "majors", "topics", "job_page_url", "source_url", "last_checked_on")

# Type this as the major when a company says it takes everybody.
ALL_MAJORS = "All majors"

MAX_NAME = 200
MAX_ITEM = 200
MAX_ITEMS = 30
MAX_URL = 2000

# The link must be the company's own page. This short list catches the common
# mistakes. It cannot catch every job board, so a person still has to look.
JOB_BOARDS = (
    "glassdoor.com",
    "handshake.com",
    "indeed.com",
    "joinhandshake.com",
    "linkedin.com",
    "monster.com",
    "simplyhired.com",
    "ziprecruiter.com",
)


@dataclass(frozen=True)
class CompanyEntry:
    name: str
    majors: tuple[str, ...]
    topics: tuple[str, ...]
    job_page_url: str
    source_url: str
    last_checked_on: date


def clean_text(value: str | None) -> str:
    """Trim the ends and turn any run of spaces or line breaks into one space."""
    return " ".join((value or "").split())


def split_list(value: str | None) -> tuple[str, ...]:
    """Split "A; B; a" into ("A", "B"). Capital letters do not make a new item."""
    items: dict[str, str] = {}
    for part in (value or "").split(";"):
        item = clean_text(part)
        if item:
            items.setdefault(item.casefold(), item)
    return tuple(items.values())


def _has_hidden_characters(text: str) -> bool:
    # Cc is control characters. Cf includes marks that reverse text on screen,
    # which can make one name or link look like another.
    return any(unicodedata.category(char) in ("Cc", "Cf") for char in text)


def url_problem(url: str) -> str | None:
    """Say what is wrong with a link, or return None when it is fine."""
    if not url:
        return "is missing"
    if len(url) > MAX_URL:
        return f"is longer than {MAX_URL} characters"
    if any(char.isspace() for char in url) or _has_hidden_characters(url):
        return "contains a space or a hidden character"
    try:
        parts = urlsplit(url)
        host = parts.hostname
        _ = parts.port  # reading it raises ValueError when the port is not a number
    except ValueError:
        return "is not a valid link"
    if parts.scheme not in ("http", "https"):
        return "must start with http:// or https://"
    if not host or "." not in host.strip("."):
        return "needs a full site name, such as https://www.example.com"
    if "\\" in url or parts.username is not None or parts.password is not None:
        return "must not contain a sign-in name or a backslash"
    return None


def _is_job_board(url: str) -> bool:
    host = (urlsplit(url).hostname or "").rstrip(".")
    return any(host == board or host.endswith("." + board) for board in JOB_BOARDS)


def parse_entry(
    raw: Mapping[str, str | None], today: date
) -> tuple[CompanyEntry | None, list[str]]:
    """Return (entry, []) when the entry is good, or (None, problems) when not.

    Every problem is reported at once, so one fix-up pass is enough.
    """
    problems: list[str] = []

    name = clean_text(raw.get("name"))
    if not name:
        problems.append("name is missing")
    elif len(name) > MAX_NAME:
        problems.append(f"name is longer than {MAX_NAME} characters")
    elif _has_hidden_characters(name):
        problems.append("name contains a hidden character")

    lists = {}
    for field in ("majors", "topics"):
        items = lists[field] = split_list(raw.get(field))
        if len(items) > MAX_ITEMS:
            problems.append(f"{field} has more than {MAX_ITEMS} items")
        if any(len(item) > MAX_ITEM for item in items):
            problems.append(f"{field} has an item longer than {MAX_ITEM} characters")
        if any(_has_hidden_characters(item) for item in items):
            problems.append(f"{field} contains a hidden character")
    if not lists["majors"]:
        problems.append(f'majors is missing (type "{ALL_MAJORS}" if it takes everyone)')

    urls = {}
    for field in ("job_page_url", "source_url"):
        url = urls[field] = (raw.get(field) or "").strip()
        problem = url_problem(url)
        if problem:
            problems.append(f"{field} {problem}")
        elif field == "job_page_url" and _is_job_board(url):
            problems.append("job_page_url is a job board. Use the company's own job page")

    checked_text = (raw.get("last_checked_on") or "").strip()
    checked = None
    if not checked_text:
        problems.append("last_checked_on is missing")
    elif not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", checked_text):
        problems.append("last_checked_on must look like 2027-01-31")
    else:
        try:
            checked = date.fromisoformat(checked_text)
        except ValueError:
            problems.append("last_checked_on is not a real date")
        else:
            if checked > today:
                problems.append("last_checked_on is in the future")

    if problems or checked is None:
        return None, problems
    return (
        CompanyEntry(
            name=name,
            majors=lists["majors"],
            topics=lists["topics"],
            job_page_url=urls["job_page_url"],
            source_url=urls["source_url"],
            last_checked_on=checked,
        ),
        [],
    )
