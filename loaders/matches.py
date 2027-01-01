"""Matches between our professors and outside records, and what follows from them.

A person confirms or rejects each match and checks each paper. The links between
researchers and their papers and grants are never edited one by one. After every
change they are worked out again from what is saved, so doing something twice, or
in another order, ends the same way.

Functions take a connection, return plain data and do not commit. MatchError
means nothing was changed, and its text can be shown to the person.
"""

import functools
from dataclasses import dataclass
from datetime import datetime

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


class MatchError(Exception):
    """Something the person can fix, such as a wrong id."""


# The papers each researcher should be linked to: listed by a confirmed record,
# and not marked wrong. When two records list a paper, the older match counts.
_PAPERS_THAT_BELONG = """
    SELECT DISTINCT ON (m.researcher_id, mp.paper_id)
        m.researcher_id, mp.paper_id, m.id AS name_match_id, mp.name_on_paper, mp.school_on_paper
    FROM match_papers mp JOIN name_matches m ON m.id = mp.name_match_id
    WHERE m.researcher_id = ANY(%(people)s) AND m.status = 'confirmed'
    AND NOT EXISTS (
        SELECT 1 FROM paper_checks c WHERE c.researcher_id = m.researcher_id
        AND c.paper_id = mp.paper_id AND c.verdict = 'wrong'
    )
    ORDER BY m.researcher_id, mp.paper_id, m.id
"""


# An award number belongs to one grant, so the match itself says which grant.
_GRANTS_THAT_BELONG = """
    SELECT m.researcher_id, g.id AS grant_id, m.id AS name_match_id, m.evidence->>'role' AS role
    FROM name_matches m JOIN grants g ON g.award_number = m.outside_id
    WHERE m.researcher_id = ANY(%(people)s)
    AND m.outside_system = 'nsf' AND m.status = 'confirmed'
"""


# The papers a person can check. A checked paper stays here without its link, so
# the check can be changed.
_PAPERS_TO_CHECK = """
    SELECT researcher_id, paper_id FROM researcher_papers
    UNION SELECT researcher_id, paper_id FROM paper_checks
"""


@dataclass(frozen=True)
class Decision:
    matches: list[dict]  # id, system, outside_name, researcher_id, researcher
    papers_removed: int
    grants_removed: int


@dataclass(frozen=True)
class PaperLinks:
    """What happened to the papers one record lists."""

    linked: int
    marked_wrong: int
    other_record: int  # linked, but through an older confirmed match


def _one_change_at_a_time(change):
    """Run a change completely or not at all, after any other one has finished.

    Without the lock, a load running at the same time could link papers of a
    match that is being rejected. Reading is never blocked. The lock ends when
    the caller commits.
    """

    @functools.wraps(change)
    def run(conn: psycopg.Connection, *args, **kwargs):
        # Starts the caller's transaction if there is none yet. Without it, the
        # block below would be the whole transaction, and would commit.
        conn.execute("SELECT 1")
        with conn.transaction():
            conn.execute("LOCK TABLE researcher_papers IN SHARE ROW EXCLUSIVE MODE")
            return change(conn, *args, **kwargs)

    return run


def get_researcher(conn: psycopg.Connection, researcher_id: int) -> dict:
    row = conn.cursor(row_factory=dict_row).execute(
        "SELECT id, name, department FROM researchers WHERE id = %s", (researcher_id,)
    ).fetchone()
    if row is None:
        raise MatchError(f"There is no researcher with id {researcher_id}.")
    return row


def suggest(
    conn: psycopg.Connection,
    researcher_id: int,
    system: str,
    outside_id: str,
    outside_name: str,
    evidence: dict,
    source_id: int,
    fetched_at: datetime,
) -> bool:
    """Save an outside record that might be this researcher. True if it is new.

    A record suggested before gets the newer evidence. Its status, score and
    decision time never change here, and an older answer changes nothing.
    """
    row = conn.execute(
        "INSERT INTO name_matches"
        " (researcher_id, outside_system, outside_id, outside_name, evidence, source_id)"
        " VALUES (%s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (researcher_id, outside_system, outside_id) DO UPDATE SET"
        " outside_name = EXCLUDED.outside_name, evidence = EXCLUDED.evidence,"
        " source_id = EXCLUDED.source_id"
        " WHERE (SELECT s.fetched_at FROM sources s WHERE s.id = EXCLUDED.source_id) <= %s"
        # Postgres sets xmax only on a row that was there before.
        " RETURNING xmax = 0",
        (researcher_id, system, outside_id, outside_name, Jsonb(evidence), source_id, fetched_at),
    ).fetchone()
    return row is not None and row[0]


def list_matches(
    conn: psycopg.Connection,
    researcher_id: int | None = None,
    status: str | None = "suggested",
    system: str | None = None,
) -> list[dict]:
    """Matches in id order for each researcher, never in order of likeness.

    status None means every status. papers_to_remove and grants_to_remove are
    what decide() would remove if this match alone were rejected or undone now.
    """
    if researcher_id is not None:
        get_researcher(conn, researcher_id)
    return conn.cursor(row_factory=dict_row).execute(
        "SELECT m.id, m.outside_system AS system, m.outside_id, m.outside_name,"
        " m.status, m.decided_by, m.evidence, m.score, m.researcher_id,"
        " r.name AS researcher, r.department,"
        " s.url, s.name AS source_name, s.fetched_at,"
        " (SELECT count(*) FROM researcher_papers l WHERE l.name_match_id = m.id"
        "  AND NOT EXISTS (SELECT 1 FROM match_papers mp"
        "   JOIN name_matches other ON other.id = mp.name_match_id"
        "   WHERE mp.paper_id = l.paper_id AND other.researcher_id = m.researcher_id"
        "   AND other.status = 'confirmed' AND other.id <> m.id)) AS papers_to_remove,"
        " (SELECT count(*) FROM researcher_grants l WHERE l.name_match_id = m.id)"
        "  AS grants_to_remove"
        " FROM name_matches m JOIN researchers r ON r.id = m.researcher_id"
        " JOIN sources s ON s.id = m.source_id"
        " WHERE (%(status)s::text IS NULL OR m.status = %(status)s)"
        " AND (%(researcher)s::integer IS NULL OR m.researcher_id = %(researcher)s)"
        " AND (%(system)s::text IS NULL OR m.outside_system = %(system)s)"
        " ORDER BY m.researcher_id, m.id",
        {"status": status, "researcher": researcher_id, "system": system},
    ).fetchall()


@_one_change_at_a_time
def decide(
    conn: psycopg.Connection, match_ids: list[int], status: str, by: str | None = "person"
) -> Decision:
    """Save a decision. Changes nothing if any id is wrong.

    by is "person", "rule" for matching/clear.py, or None when the rule takes one back.

    Papers and grants stay linked only while a confirmed match supports them.
    """
    ids = sorted(set(match_ids))
    matches = conn.cursor(row_factory=dict_row).execute(
        "SELECT m.id, m.outside_system AS system, m.outside_name, m.researcher_id,"
        " r.name AS researcher FROM name_matches m JOIN researchers r ON r.id = m.researcher_id"
        " WHERE m.id = ANY(%s) ORDER BY m.id",
        (ids,),
    ).fetchall()
    _refuse_missing("match", ids, [match["id"] for match in matches])
    if status == "confirmed":
        _refuse_second_owner(conn, ids)

    # Repeating a decision keeps the time it was first made.
    conn.execute(
        "UPDATE name_matches SET status = %(status)s, decided_by = %(by)s,"
        " decided_at = CASE WHEN %(status)s = 'suggested' THEN NULL"
        "  WHEN status = %(status)s THEN decided_at ELSE now() END"
        " WHERE id = ANY(%(ids)s)"
        " AND (status <> %(status)s OR decided_by IS DISTINCT FROM %(by)s)",
        {"status": status, "ids": ids, "by": by},
    )
    people = [match["researcher_id"] for match in matches]
    return Decision(matches, _update_paper_links(conn, people), _update_grant_links(conn, people))


@_one_change_at_a_time
def link_papers(
    conn: psycopg.Connection, match_id: int, papers: dict[int, tuple[str | None, str | None]]
) -> PaperLinks:
    """Save which papers a record lists, and link the ones that belong.

    papers is {paper id: (name on the paper, school on the paper)}. Papers of a
    match that is not confirmed are remembered but not linked.
    """
    conn.cursor().executemany(
        "INSERT INTO match_papers (name_match_id, paper_id, name_on_paper, school_on_paper)"
        " VALUES (%s, %s, %s, %s) ON CONFLICT (name_match_id, paper_id) DO UPDATE SET"
        " name_on_paper = EXCLUDED.name_on_paper, school_on_paper = EXCLUDED.school_on_paper",
        [(match_id, paper_id, name, school) for paper_id, (name, school) in papers.items()],
    )
    researcher_id = conn.execute(
        "SELECT researcher_id FROM name_matches WHERE id = %s", (match_id,)
    ).fetchone()[0]
    _update_paper_links(conn, [researcher_id])
    counts = conn.execute(
        "SELECT count(*) FILTER (WHERE l.name_match_id = %(match)s),"
        " count(*) FILTER (WHERE c.verdict = 'wrong'),"
        " count(*) FILTER (WHERE l.name_match_id <> %(match)s)"
        " FROM unnest(%(papers)s::integer[]) AS p (id)"
        " LEFT JOIN researcher_papers l ON l.paper_id = p.id AND l.researcher_id = %(person)s"
        " LEFT JOIN paper_checks c ON c.paper_id = p.id AND c.researcher_id = %(person)s",
        {"match": match_id, "papers": list(papers), "person": researcher_id},
    ).fetchone()
    return PaperLinks(*counts)


@_one_change_at_a_time
def link_grants(conn: psycopg.Connection, researcher_id: int) -> None:
    """Link the saved grants that belong to this researcher. Call after saving grants."""
    _update_grant_links(conn, [researcher_id])


def _update_paper_links(conn: psycopg.Connection, researcher_ids: list[int]) -> int:
    """Make the links match what belongs now. Returns how many were removed."""
    people = {"people": researcher_ids}
    removed = conn.execute(
        "DELETE FROM researcher_papers l WHERE l.researcher_id = ANY(%(people)s)"
        f" AND NOT EXISTS (SELECT 1 FROM ({_PAPERS_THAT_BELONG}) b"
        "  WHERE b.researcher_id = l.researcher_id AND b.paper_id = l.paper_id)",
        people,
    )
    conn.execute(
        "INSERT INTO researcher_papers"
        " (researcher_id, paper_id, name_match_id, name_on_paper, school_on_paper)"
        f" {_PAPERS_THAT_BELONG}"
        " ON CONFLICT (researcher_id, paper_id) DO UPDATE SET"
        " name_match_id = EXCLUDED.name_match_id, name_on_paper = EXCLUDED.name_on_paper,"
        " school_on_paper = EXCLUDED.school_on_paper",
        people,
    )
    return removed.rowcount


def _update_grant_links(conn: psycopg.Connection, researcher_ids: list[int]) -> int:
    """The same for grants."""
    people = {"people": researcher_ids}
    removed = conn.execute(
        "DELETE FROM researcher_grants l WHERE l.researcher_id = ANY(%(people)s)"
        f" AND NOT EXISTS (SELECT 1 FROM ({_GRANTS_THAT_BELONG}) b"
        "  WHERE b.researcher_id = l.researcher_id AND b.grant_id = l.grant_id)",
        people,
    )
    conn.execute(
        "INSERT INTO researcher_grants (researcher_id, grant_id, name_match_id, role)"
        f" {_GRANTS_THAT_BELONG}"
        " ON CONFLICT (researcher_id, grant_id) DO UPDATE SET"
        " name_match_id = EXCLUDED.name_match_id, role = EXCLUDED.role",
        people,
    )
    return removed.rowcount


def _refuse_missing(kind: str, wanted: list[int], found: list[int]) -> None:
    missing = [str(item) for item in wanted if item not in found]
    if missing:
        raise MatchError(f"Nothing was changed. No {kind} with id: {', '.join(missing)}.")


def _refuse_second_owner(conn: psycopg.Connection, ids: list[int]) -> None:
    """One OpenAlex author cannot be two professors, even in the same command."""
    row = conn.execute(
        "SELECT this.id, this.outside_name, other.id, r.name, other.status"
        " FROM name_matches this JOIN name_matches other"
        " ON other.outside_id = this.outside_id AND other.id <> this.id"
        " JOIN researchers r ON r.id = other.researcher_id"
        " WHERE this.id = ANY(%(ids)s) AND this.outside_system = 'openalex'"
        " AND other.outside_system = 'openalex'"
        " AND (other.status = 'confirmed' OR other.id = ANY(%(ids)s))"
        " ORDER BY this.id, other.id LIMIT 1",
        {"ids": ids},
    ).fetchone()
    if row is None:
        return
    match_id, outside_name, other_id, other_name, other_status = row
    if other_status == "confirmed":
        reason = (
            f"is already confirmed for {other_name} (match {other_id})."
            f" If that was a mistake, undo match {other_id} first."
        )
    else:
        reason = f"is also match {other_id}, for {other_name}. Confirm only one of them."
    raise MatchError(
        f"Nothing was changed. Match {match_id}: OpenAlex author {outside_name} {reason}"
    )


def list_progress(conn: psycopg.Connection) -> list[dict]:
    """How much of each researcher's review is done, for every researcher."""
    return conn.cursor(row_factory=dict_row).execute(
        "SELECT r.id AS researcher_id, r.name AS researcher, r.department,"
        " (SELECT count(*) FROM name_matches m WHERE m.researcher_id = r.id"
        "  AND m.status <> 'suggested') AS matches_decided,"
        " (SELECT count(*) FROM name_matches m WHERE m.researcher_id = r.id) AS matches_total,"
        " (SELECT count(*) FROM paper_checks c WHERE c.researcher_id = r.id) AS papers_checked,"
        f" (SELECT count(*) FROM ({_PAPERS_TO_CHECK}) mine WHERE mine.researcher_id = r.id)"
        "  AS papers_total"
        " FROM researchers r ORDER BY r.id"
    ).fetchall()


def list_papers(conn: psycopg.Connection, researcher_id: int, show_all: bool = False) -> list[dict]:
    """Papers not checked yet, or with show_all, every paper linked or checked."""
    get_researcher(conn, researcher_id)
    return conn.cursor(row_factory=dict_row).execute(
        "SELECT p.id, p.year, p.title, l.id IS NOT NULL AS linked, l.name_on_paper,"
        " l.school_on_paper, c.verdict, c.note, s.url, s.name AS source_name, s.fetched_at,"
        " ARRAY(SELECT t.name FROM paper_topics pt JOIN topics t ON t.id = pt.topic_id"
        "  WHERE pt.paper_id = p.id ORDER BY pt.score DESC NULLS LAST, t.name) AS topics"
        f" FROM ({_PAPERS_TO_CHECK}) mine JOIN papers p ON p.id = mine.paper_id"
        " JOIN sources s ON s.id = p.source_id"
        " LEFT JOIN researcher_papers l ON l.paper_id = p.id AND l.researcher_id = %(id)s"
        " LEFT JOIN paper_checks c ON c.paper_id = p.id AND c.researcher_id = %(id)s"
        " WHERE mine.researcher_id = %(id)s AND (%(all)s OR c.id IS NULL)"
        " ORDER BY p.year DESC NULLS LAST, p.id",
        {"id": researcher_id, "all": show_all},
    ).fetchall()


@_one_change_at_a_time
def check_papers(
    conn: psycopg.Connection,
    researcher_id: int,
    paper_ids: list[int],
    verdict: str,
    note: str | None = None,
) -> list[int]:
    """Save "correct" or "wrong" for papers. "wrong" also removes the link, and
    "correct" brings it back if a confirmed match still lists the paper.

    Returns the papers that are not linked to the researcher afterwards.
    """
    ids = sorted(set(paper_ids))
    known = [paper["id"] for paper in list_papers(conn, researcher_id, show_all=True)]
    _refuse_missing(f"paper of researcher {researcher_id}", ids, known)
    # Without a new note, keep the old one, unless it explained the other verdict.
    conn.execute(
        "INSERT INTO paper_checks (researcher_id, paper_id, verdict, note)"
        " SELECT %s, unnest(%s::integer[]), %s, %s"
        " ON CONFLICT (researcher_id, paper_id) DO UPDATE SET verdict = EXCLUDED.verdict,"
        " checked_at = now(), note = CASE WHEN paper_checks.verdict = EXCLUDED.verdict"
        " THEN COALESCE(EXCLUDED.note, paper_checks.note) ELSE EXCLUDED.note END",
        (researcher_id, ids, verdict, (note or "").strip() or None),
    )
    _update_paper_links(conn, [researcher_id])
    linked = conn.execute(
        "SELECT paper_id FROM researcher_papers WHERE researcher_id = %s AND paper_id = ANY(%s)",
        (researcher_id, ids),
    ).fetchall()
    return [paper_id for paper_id in ids if (paper_id,) not in linked]


def list_grants(conn: psycopg.Connection, researcher_id: int) -> list[dict]:
    """The grants linked to a researcher, newest first."""
    get_researcher(conn, researcher_id)
    return conn.cursor(row_factory=dict_row).execute(
        "SELECT g.id, g.award_number, g.title, g.funder, g.starts_on, g.ends_on, l.role,"
        " l.name_match_id, s.url FROM researcher_grants l JOIN grants g ON g.id = l.grant_id"
        " JOIN sources s ON s.id = g.source_id WHERE l.researcher_id = %s"
        " ORDER BY g.starts_on DESC NULLS LAST, g.id",
        (researcher_id,),
    ).fetchall()
