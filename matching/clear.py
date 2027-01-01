"""Accept the matches that are clear, and leave the rest to a person.

    python -m matching.clear            # show what it would accept. Saves nothing
    python -m matching.clear --save     # accept them
    python -m matching.clear --check    # compare the rule with the labels

Run it after the loaders have suggested records for a department. A match is clear only
when all of these are true:

1. The record has the same full first and last name. An initial is not enough.
2. For OpenAlex, A&T is the only school on the record's newest papers, and those are
   from the last few years. Our professors work here now.
3. Nobody else seems to have that name. If one record with the name belongs to another
   person, or looks like it, a person decides everything for that professor.
4. No other professor of ours could own the same record.
5. The OpenAlex record has at least 5 papers. A tiny record is often a paper that
   OpenAlex gave to the wrong person, and the name cannot show that.
6. Most papers in the OpenAlex record link up with the professor's papers at A&T. If not,
   the record may hold several people with one name. matching/links.py explains how.

Part 6 reads the papers of the records that pass the other parts. It uses saved copies
when there are any, and otherwise a little of the free OpenAlex allowance.

Records with a different first or last name are counted apart. They are very likely
somebody else, but a few are our own professor misspelled, so they are never rejected
here. The review page folds them away.

It only ever says yes. It never rejects, and it never changes what a person decided, not
even an undo. Running it again takes back an acceptance that is no longer clear, such as
after a new search finds somebody else with the name.
"""

import argparse
from collections import defaultdict
from dataclasses import dataclass, replace

import psycopg
from psycopg.rows import dict_row

from db.connection import connect
from loaders.fetch import FetchError
from loaders.matches import decide
from loaders.openalex import NCAT, LoaderError, Spending, fetch_all_papers
from matching.links import unlinked_share
from matching.scoring import (
    OTHER_FIRST,
    OutsideRecord,
    Person,
    compare_names,
    score_name_match,
)

SCHOOL = "North Carolina Agricultural and Technical State University"
RECENT_YEARS = 3  # a judgment: people do not publish every year
FEWEST_PAPERS = 5  # a judgment, after 3 wrong records in Biology with 1 paper each
MOST_UNLINKED = 1 / 3  # a judgment. Three mixed records had 46% or more
SAME = 1.0

_RECORDS = """
SELECT m.id, m.researcher_id, r.name AS researcher, r.department, m.outside_system AS system,
       m.outside_id, m.outside_name, m.evidence, m.status, m.decided_by,
       extract(year FROM s.fetched_at AT TIME ZONE 'UTC')::integer AS fetched_year,
       l.label, l.set_aside
FROM name_matches m JOIN researchers r ON r.id = m.researcher_id
JOIN sources s ON s.id = m.source_id
LEFT JOIN match_labels l ON l.name_match_id = m.id
ORDER BY m.researcher_id, m.id
"""


@dataclass(frozen=True)
class Record:
    """One suggested record, and what a person already said about it, if anything."""

    id: int
    person: Person
    researcher_id: int
    outside_id: str
    outside: OutsideRecord
    fetched_year: int
    answer: bool | None = None  # True: theirs. False: somebody else's. None: not said
    mixed: bool = False  # the papers may be from several people


def find_clear(records: list[Record]) -> set[int]:
    """The ids of the matches that are clear. Give it every record of every professor."""
    same_name = [r for r in records if score_name_match(r.person, r.outside) == SAME]
    owners = defaultdict(set)
    for record in same_name:
        if record.outside.system == "openalex":
            owners[record.outside_id].add(record.researcher_id)
    searched, shared = set(), set()
    for record in same_name:
        if record.outside.system == "openalex" and (
            record.answer or not (_is_tiny(record) or record.mixed)
        ):
            searched.add(record.researcher_id)
        if record.answer is False or (record.answer is None and not _works_here_now(record)):
            shared.add(record.researcher_id)
    return {
        record.id
        for record in same_name
        # Without a good OpenAlex record, we cannot tell whether the name is shared.
        if record.researcher_id in searched - shared
        and compare_names(record.person.name, record.outside.name) == SAME
        and _works_here_now(record)
        and not _is_tiny(record)
        and not record.mixed
        and (record.outside.system != "openalex" or len(owners[record.outside_id]) == 1)
    }


def _find_mixed(records: list[Record]) -> dict[int, float]:
    """{match id: share of papers that do not link up}, for records with too many.

    Only looks at records that are clear otherwise, so it asks OpenAlex for little.
    """
    clear, spending, mixed = find_clear(records), Spending(), {}
    for record in records:
        if record.id in clear and record.outside.system == "openalex":
            papers = fetch_all_papers(record.outside_id, spending)
            share = unlinked_share(record.outside_id, NCAT, papers)
            if share > MOST_UNLINKED:
                mixed[record.id] = share
    return mixed


def _find_clear_unmixed(records: list[Record]) -> tuple[set[int], dict[int, float]]:
    mixed = _find_mixed(records)
    return find_clear([replace(r, mixed=r.id in mixed) for r in records]), mixed


def has_other_name(name: str, outside_name: str, evidence: dict) -> bool:
    """True when the first or last name is a different one. An initial is not."""
    record = OutsideRecord("", outside_name, evidence)
    return score_name_match(Person(name, ""), record) <= OTHER_FIRST


def _works_here_now(record: Record) -> bool:
    if record.outside.system == "nsf":
        return True  # the loader only saves awards that A&T won
    schools = record.outside.evidence.get("schools") or []
    newest = max((year for school in schools for year in school["years"]), default=0)
    at_newest = [school["name"] for school in schools if newest in school["years"]]
    return at_newest == [SCHOOL] and newest >= record.fetched_year - RECENT_YEARS


def _is_tiny(record: Record) -> bool:
    if record.outside.system == "nsf":
        return False
    return (record.outside.evidence.get("works_count") or 0) < FEWEST_PAPERS


def _read(conn: psycopg.Connection) -> list[dict]:
    return conn.cursor(row_factory=dict_row).execute(_RECORDS).fetchall()


def _record(row: dict, answer: bool | None) -> Record:
    return Record(
        row["id"],
        Person(row["researcher"], row["department"]),
        row["researcher_id"],
        row["outside_id"],
        OutsideRecord(row["system"], row["outside_name"], row["evidence"]),
        row["fetched_year"],
        answer,
    )


def _answer(row: dict) -> bool | None:
    """What a person said. A decision counts before a label. Our own yes never counts."""
    if row["decided_by"] != "rule" and row["status"] != "suggested":
        return row["status"] == "confirmed"
    return {"same": True, "different": False}.get(row["label"])


@dataclass(frozen=True)
class Plan:
    accept: list[dict]
    take_back: list[dict]
    left: list[dict]  # for a person
    other_name: list[dict]  # very likely somebody else. Folded away on the review page
    mixed: dict[int, float]  # {match id: share of its papers that do not link up}


def plan(conn: psycopg.Connection) -> Plan:
    rows = _read(conn)
    clear, mixed = _find_clear_unmixed([_record(row, _answer(row)) for row in rows])
    accept, take_back, left, other_name = [], [], [], []
    for row in rows:
        ours = row["decided_by"] == "rule"
        # An undo leaves "person" on a suggested match, and "unsure" is an answer too.
        untouched = row["decided_by"] is None and row["label"] in (None, "same")
        if ours and row["id"] not in clear:
            take_back.append(row)
        elif row["status"] != "suggested":
            continue
        elif untouched and row["id"] in clear:
            accept.append(row)
        elif has_other_name(row["researcher"], row["outside_name"], row["evidence"]):
            other_name.append(row)
        else:
            left.append(row)
    return Plan(accept, take_back, left, other_name, mixed)


def accept_clear(conn: psycopg.Connection) -> Plan:
    """Save the plan. Does not commit."""
    result = plan(conn)
    if result.take_back:
        decide(conn, [row["id"] for row in result.take_back], "suggested", by=None)
    if result.accept:
        decide(conn, [row["id"] for row in result.accept], "confirmed", by="rule")
    return result


def check(conn: psycopg.Connection, set_aside: bool) -> dict[str, tuple[int, int, int]]:
    """For each system: right, wrong, and left to a person though theirs.

    It pretends that nobody has decided anything, as with a new department.
    """
    rows = _read(conn)
    clear, _ = _find_clear_unmixed([_record(row, None) for row in rows])
    counts = {}
    for system in ("openalex", "nsf"):
        labels = [(row["id"] in clear, row["label"]) for row in rows
                  if row["system"] == system and row["set_aside"] is set_aside]
        counts[system] = (labels.count((True, "same")), labels.count((True, "different")),
                          labels.count((False, "same")))
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Accept the matches that are clear.")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--save", action="store_true", help="accept them")
    choice.add_argument("--check", action="store_true", help="compare the rule with the labels")
    options = parser.parse_args()
    try:
        _run(options)
    except (FetchError, LoaderError) as error:
        raise SystemExit(f"{error}\nNothing was saved.") from None


def _run(options: argparse.Namespace) -> None:
    with connect() as conn:
        if options.check:
            for name, set_aside in (("Practice labels", False), ("Set aside labels", True)):
                for system, (right, wrong, left) in check(conn, set_aside).items():
                    print(f"{name}, {system}: {right} right, {wrong} wrong,"
                          f" {left} of theirs left to a person")
            return
        result = accept_clear(conn) if options.save else plan(conn)
    for title, rows in (
        ("Clear", result.accept),
        ("No longer clear", result.take_back),
        ("For a person to decide", result.left),
    ):
        print(f"{title}: {len(rows)}")
        for row in rows:
            share = result.mixed.get(row["id"])
            note = f" ({share:.0%} of its papers do not link up)" if share else ""
            print(f"  {row['id']} {row['researcher']}: {row['system']} {row['outside_name']}{note}")
    print(f"Different name, so probably somebody else: {len(result.other_name)}")
    if not options.save:
        print("Nothing was saved. Add --save to accept the clear ones.")


if __name__ == "__main__":
    main()
