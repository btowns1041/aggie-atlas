"""Load NSF grants that N.C. A&T has already won.

    python -m loaders.nsf candidates [--researcher ID] [--refresh]
    python -m loaders.nsf grants     [--researcher ID] [--refresh]

"candidates" suggests awards that might belong to a professor. A person then
confirms or rejects each one with loaders.review. "grants" loads the confirmed
ones and nothing else.
"""

import argparse
import sys
import time
import unicodedata
import warnings
from datetime import date, datetime

import psycopg
from psycopg.types.json import Jsonb

from db.connection import connect
from loaders.fetch import FetchError, fetch_json
from loaders.names import read_name
from loaders.sources import save_source

API_URL = "https://api.nsf.gov/services/v1/awards.json"
AWARD_PAGE = "https://www.nsf.gov/awardsearch/showAward?AWD_ID="
# Keep the quotes and the "&". Spelled with "and", NSF finds nothing.
SCHOOL = '"North Carolina Agricultural & Technical State University"'
PAGE_SIZE = 100
PAUSE_SECONDS = 1  # NSF states no rate limit, so be polite
NEXT_COMMAND = ".venv/bin/python -m loaders.review list"

# NSF sends every field, including phone numbers. Only these are kept, plus the
# co-leads' names.
KEPT_FIELDS = (
    "id", "title", "abstractText", "startDate", "expDate", "awardeeName", "pdPIName", "piId",
)


def clean(data: dict) -> dict:
    """Keep only the fields we use. This runs before the answer is saved.

    An answer that does not look like a list of awards is an error, so it is
    never saved or mistaken for "no grants".
    """
    response = data.get("response")
    if not isinstance(response, dict):
        raise FetchError("NSF sent an answer without a response part")
    if response.get("serviceNotification"):
        raise FetchError(f"NSF sent a notice: {str(response['serviceNotification'])[:200]}")
    metadata, awards = response.get("metadata"), response.get("award")
    total = metadata.get("totalCount") if isinstance(metadata, dict) else None
    if not isinstance(awards, list) or not isinstance(total, int):
        raise FetchError("NSF sent an answer without a list of awards and a total")
    if total == 0:
        raise FetchError("NSF found no awards for the school. Its name may have changed there")
    return {
        "response": {
            "metadata": {"totalCount": total},
            "award": [_clean_award(award) for award in awards],
        }
    }


def _clean_award(award) -> dict:
    # Award numbers from the 1960s can hold letters, such as 66Y1979.
    if not isinstance(award, dict) or not str(award.get("id") or "").isalnum():
        raise FetchError("NSF sent an award without a number")
    # Some old awards have an empty title and no investigator. Empty becomes None.
    kept = {field: award.get(field) or None for field in KEPT_FIELDS}
    kept["id"] = str(award["id"])
    # Each co-lead is a name followed by an email. fetch_json already cuts normal
    # addresses. This also drops a broken one, such as "someone@".
    names = [
        " ".join(word for word in person.split() if "@" not in word)
        for person in award.get("coPDPI") or []
    ]
    kept["coPDPI"] = [name for name in names if name]
    return kept


def parse_date(text: str | None) -> date | None:
    """Turn "10/01/2019" (month first) into a date. Empty gives None."""
    if not text:
        return None
    try:
        return datetime.strptime(text, "%m/%d/%Y").date()
    except ValueError:
        raise ValueError(f"NSF sent a date that cannot be read: {text!r}") from None


def fetch_school_awards(refresh: bool = False) -> list[dict]:
    """Every award for the school, once each, with "fetched_at" added.

    Warns when the number collected is not the number NSF says it has.
    """
    awards: dict[str, dict] = {}
    offset, total = 0, None
    while total is None or offset < total:
        page = fetch_json(
            "nsf",
            API_URL,
            {"awardeeName": SCHOOL, "rpp": PAGE_SIZE, "offset": offset},
            clean=clean,
            refresh=refresh,
        )
        found = page.data["response"]["award"]
        if total is None:
            total = page.data["response"]["metadata"]["totalCount"]
        count_before = len(awards)
        for award in found:
            awards.setdefault(award["id"], {**award, "fetched_at": page.fetched_at})
        if len(awards) == count_before:
            break  # nothing new, so asking again could go on forever
        offset += len(found)
        if offset < total and not page.from_copy:
            time.sleep(PAUSE_SECONDS)

    if len(awards) != total:
        warnings.warn(
            f"NSF says it has {total} awards for the school, but {len(awards)} were collected."
            " Some may be missing. Try again with --refresh.",
            stacklevel=2,
        )
    return list(awards.values())


def find_candidates(conn: psycopg.Connection, researcher_id: int, refresh: bool = False) -> int:
    """Suggest every award with an investigator who has the same last name.

    This is a wide net for a person to look through, not a judgement. Running it
    again never changes a person's decision. Returns how many awards were found.
    """
    last_name = _last_name(_researcher_name(conn, researcher_id))
    saved_names = dict(
        conn.execute(
            "SELECT outside_id, outside_name FROM name_matches"
            " WHERE researcher_id = %s AND outside_system = 'nsf'",
            (researcher_id,),
        ).fetchall()
    )
    count = 0
    for award in fetch_school_awards(refresh):
        people = _investigators(award)
        same_last_name = [person for person in people if _last_name(person[0]) == last_name]
        if not same_last_name:
            continue
        # The table has one row per award. Keep the person it is already about,
        # because decisions and labels belong to that name. Otherwise take the
        # first. The lead is first.
        saved = saved_names.get(award["id"])
        name, role = next(
            (person for person in same_last_name if person[0] == saved), same_last_name[0]
        )
        starts_on, ends_on = parse_date(award["startDate"]), parse_date(award["expDate"])
        evidence = {
            "role": role,
            "award_title": award["title"],
            "school": award["awardeeName"],
            "starts_on": starts_on.isoformat() if starts_on else None,
            "ends_on": ends_on.isoformat() if ends_on else None,
            "investigators": [person for person, _ in people],
            "nsf_person_id": award["piId"] if role == "lead" else None,
        }
        conn.execute(
            "INSERT INTO name_matches"
            " (researcher_id, outside_system, outside_id, outside_name, evidence, source_id)"
            " VALUES (%s, 'nsf', %s, %s, %s, %s)"
            " ON CONFLICT (researcher_id, outside_system, outside_id) DO UPDATE SET"
            " outside_name = EXCLUDED.outside_name, evidence = EXCLUDED.evidence,"
            " source_id = EXCLUDED.source_id",
            (researcher_id, award["id"], name, Jsonb(evidence), _save_award_source(conn, award)),
        )
        count += 1
    return count


def load_grants(
    conn: psycopg.Connection, researcher_id: int | None = None, refresh: bool = False
) -> int:
    """Load the awards a person confirmed, for one researcher or for everyone.

    Returns how many links between a researcher and a grant were loaded.
    """
    if researcher_id is not None:
        _researcher_name(conn, researcher_id)  # stops if there is no such person
    matches = conn.execute(
        "SELECT id, researcher_id, outside_id, evidence->>'role' FROM name_matches"
        " WHERE outside_system = 'nsf' AND status = 'confirmed'"
        " AND (%(id)s::integer IS NULL OR researcher_id = %(id)s) ORDER BY id",
        {"id": researcher_id},
    ).fetchall()
    if not matches:
        return 0

    awards = {award["id"]: award for award in fetch_school_awards(refresh)}
    count = 0
    for match_id, person_id, award_number, role in matches:
        award = awards.get(award_number)
        if award is None:
            warnings.warn(
                f"Confirmed award {award_number} is not in the saved NSF answers, so it was"
                " not loaded. Try again with --refresh.",
                stacklevel=2,
            )
            continue
        if not award["title"]:
            warnings.warn(f"Award {award_number} has no title, so it was not loaded.", stacklevel=2)
            continue
        grant_id = conn.execute(
            "INSERT INTO grants"
            " (award_number, title, abstract, funder, starts_on, ends_on, source_id)"
            " VALUES (%s, %s, %s, 'NSF', %s, %s, %s)"
            " ON CONFLICT (award_number) DO UPDATE SET title = EXCLUDED.title,"
            " abstract = EXCLUDED.abstract, funder = EXCLUDED.funder,"
            " starts_on = EXCLUDED.starts_on, ends_on = EXCLUDED.ends_on,"
            " source_id = EXCLUDED.source_id RETURNING id",
            (
                award_number,
                award["title"],
                award["abstractText"],
                parse_date(award["startDate"]),
                parse_date(award["expDate"]),
                _save_award_source(conn, award),
            ),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO researcher_grants (researcher_id, grant_id, name_match_id, role)"
            " VALUES (%s, %s, %s, %s)"
            " ON CONFLICT (researcher_id, grant_id) DO UPDATE SET"
            " name_match_id = EXCLUDED.name_match_id, role = EXCLUDED.role",
            (person_id, grant_id, match_id, role),
        )
        count += 1
    return count


def _investigators(award: dict) -> list[tuple[str, str]]:
    """[(name, role)], lead first."""
    lead = [(award["pdPIName"], "lead")] if award["pdPIName"] else []
    return lead + [(name, "co-lead") for name in award["coPDPI"]]


def _last_name(name: str) -> str:
    """Without accents or capital letters, which NSF often leaves out."""
    letters = unicodedata.normalize("NFKD", read_name(name).last)
    return "".join(c for c in letters if not unicodedata.combining(c)).casefold()


def _researcher_name(conn: psycopg.Connection, researcher_id: int) -> str:
    row = conn.execute("SELECT name FROM researchers WHERE id = %s", (researcher_id,)).fetchone()
    if row is None:
        raise ValueError(f"There is no researcher with id {researcher_id}")
    return row[0]


def _save_award_source(conn: psycopg.Connection, award: dict) -> int:
    return save_source(conn, AWARD_PAGE + award["id"], "NSF Award Search", award["fetched_at"])


def _run(conn: psycopg.Connection, command: str, researcher_id: int | None, refresh: bool) -> None:
    if researcher_id is None:
        people = conn.execute("SELECT id, name FROM researchers ORDER BY id").fetchall()
    else:
        people = [(researcher_id, _researcher_name(conn, researcher_id))]
    if not people:
        print("There are no researchers yet.")
        return
    if refresh:
        fetch_school_awards(refresh=True)  # once, not again for each researcher
    for person_id, name in people:
        if command == "candidates":
            count = find_candidates(conn, person_id)
            print(f"{name} (id {person_id}): {count} NSF awards share this last name.")
        else:
            count = load_grants(conn, person_id)
            print(f"{name} (id {person_id}): {count} confirmed NSF grants loaded.")


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load NSF grants for N.C. A&T researchers.")
    parser.add_argument("command", choices=["candidates", "grants"])
    parser.add_argument("--researcher", type=int, metavar="ID", help="only this researcher")
    parser.add_argument("--refresh", action="store_true", help="ask NSF again")
    options = parser.parse_args(arguments)
    try:
        with connect() as conn:
            _run(conn, options.command, options.researcher, options.refresh)
    except (FetchError, ValueError) as error:
        sys.exit(f"Stopped, nothing was changed in the database: {error}")
    print(f"To see and decide matches, run: {NEXT_COMMAND}")


if __name__ == "__main__":
    main()
