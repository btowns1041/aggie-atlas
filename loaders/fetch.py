"""Get JSON from a public API once, and keep a copy in the data folder.

    page = fetch_json("openalex", "https://api.openalex.org/works", {"per_page": 100})
    page.data        # the answer
    page.fetched_at  # when it was really fetched, even if read from the copy

Emails are removed before anything is saved or returned.
"""

import hashlib
import json
import os
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

from db.connection import ENV_FILE

# The main folder, not a phase's worktree, so copies outlive the worktree.
DEFAULT_DATA_DIR = Path.home() / "AI_Projects" / "aggie-atlas" / "data"
TIMEOUT_SECONDS = 30
# Sent to outside services, so it must not name the project or a person.
USER_AGENT = "python-research-client/1.0"
EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


class FetchError(Exception):
    """The API could not be reached or refused. Never contains a secret."""


@dataclass(frozen=True)
class Fetched:
    data: dict
    url: str  # without secrets, safe to store
    fetched_at: datetime
    from_copy: bool


def data_dir() -> Path:
    load_dotenv(ENV_FILE)
    return Path(os.getenv("DATA_DIR") or DEFAULT_DATA_DIR).expanduser()


def remove_emails(value):
    """Drop fields named like an email, and cut addresses out of other text."""
    if isinstance(value, dict):
        return {
            key: remove_emails(item)
            for key, item in value.items()
            if "email" not in key.lower() and not EMAIL.search(key)
        }
    if isinstance(value, list):
        return [remove_emails(item) for item in value]
    if isinstance(value, str):
        return EMAIL.sub("", value).strip() if EMAIL.search(value) else value
    return value


def fetch_json(
    api: str,
    url: str,
    params: dict | None = None,
    *,
    body: dict | None = None,
    secret_params: dict | None = None,
    clean: Callable[[dict], dict] | None = None,
    refresh: bool = False,
) -> Fetched:
    """Return the saved copy if there is one, otherwise ask the API and save it.

    api:           folder name for the copy, such as "openalex"
    body:          sent as JSON with POST instead of GET
    secret_params: sent, but never saved, returned or shown in an error
    clean:         extra cleaning before saving, such as dropping unused fields
    refresh:       ask the API again even if there is a copy
    """
    if not url.startswith("https://"):
        raise ValueError("only https addresses are allowed")
    if not re.fullmatch(r"[a-z0-9_]+", api):
        raise ValueError("api must be a plain lowercase name")

    public_url = f"{url}?{urllib.parse.urlencode(params)}" if params else url
    request_text = public_url + (json.dumps(body, sort_keys=True) if body is not None else "")
    path = data_dir() / api / f"{hashlib.sha256(request_text.encode()).hexdigest()[:32]}.json"

    if path.exists() and not refresh:
        saved = json.loads(path.read_text(encoding="utf-8"))
        fetched_at = datetime.fromisoformat(saved["fetched_at"])
        return Fetched(saved["data"], public_url, fetched_at, from_copy=True)

    data = remove_emails(_ask(url, params, body, secret_params))
    if clean:
        data = clean(data)
    fetched_at = datetime.now(UTC)
    _save(path, {"url": public_url, "body": body, "fetched_at": fetched_at.isoformat(),
                 "data": data})
    return Fetched(data, public_url, fetched_at, from_copy=False)


def _ask(url: str, params: dict | None, body: dict | None, secret_params: dict | None) -> dict:
    query = urllib.parse.urlencode({**(params or {}), **(secret_params or {})})
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        f"{url}?{query}" if query else url,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers,
    )
    # "from None" keeps the full address, which may hold a key, out of the error.
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        raise FetchError(f"{url} answered with error {error.code}") from None
    except (OSError, ValueError) as error:
        raise FetchError(f"{url} could not be read ({type(error).__name__})") from None
    if not isinstance(data, dict):
        raise FetchError(f"{url} did not answer with a JSON object")
    return data


def _save(path: Path, content: dict) -> None:
    """Write to a temporary file first, so a crash never leaves half a copy."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
    ) as file:
        json.dump(content, file, ensure_ascii=False)
    Path(file.name).replace(path)
