"""Look at suggested matches and loaded records, and decide by eye.

python -m loaders.review list
python -m loaders.review confirm 3
python -m loaders.review papers 1

Add --help to see every command. This tool shows the evidence and saves what a
person decides. It never says which match looks right.
"""

import argparse
import re
import unicodedata
from dataclasses import dataclass

import psycopg
from psycopg.rows import dict_row

from db.connection import connect

RUN = ".venv/bin/python -m"
SHOW_AT_MOST = 8
# Color and window title codes, which start with the escape character.
ESCAPE_CODE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")


class ReviewError(Exception):
    """Something the person can fix, such as a wrong id. Shown as one line."""


@dataclass(frozen=True)
class Decision:
    matches: list[dict]  # id, system, outside_name, researcher_id, researcher
    papers_removed: int
    grants_removed: int


# Printing


def printable(text: str) -> str:
    """Remove hidden characters, which could change what the terminal shows."""
    text = re.sub(r"\s", " ", ESCAPE_CODE.sub("", text))
    return "".join(char for char in text if not unicodedata.category(char).startswith("C"))


def say(line: str = "") -> None:
    """Print one line. All output goes through here, so all of it is cleaned."""
    print(printable(line))


def join_some(items: list[str] | None, separator: str = ", ") -> str:
    """Join a list, showing only the first few if it is long."""
    if not items:
        return "not given"
    text = separator.join(items[:SHOW_AT_MOST])
    hidden = len(items) - SHOW_AT_MOST
    return f"{text}{separator}and {hidden} more" if hidden > 0 else text


def year_ranges(years: list[int]) -> str:
    """[2019, 2020, 2021, 2023] becomes "2023, 2019 to 2021"."""
    ranges = []
    for year in sorted(set(years), reverse=True):
        if ranges and ranges[-1][0] == year + 1:
            ranges[-1][0] = year
        else:
            ranges.append([year, year])
    return ", ".join(str(a) if a == b else f"{a} to {b}" for a, b in ranges)


def date_range(starts_on, ends_on) -> str:
    return f"{starts_on or 'not given'} to {ends_on or 'not given'}"


def evidence_lines(system: str, evidence: dict) -> list[str]:
    """Turn the evidence (shape: docs/INTERFACES.md) into lines to read."""
    if system == "nsf":
        dates = date_range(evidence.get("starts_on"), evidence.get("ends_on"))
        return [
            f"Award title: {evidence.get('award_title') or 'not given'}",
            f"Role: {evidence.get('role') or 'not given'}",
            f"School: {evidence.get('school') or 'not given'}",
            f"Dates: {dates}",
            f"Everyone on it: {', '.join(evidence.get('investigators') or []) or 'not given'}",
        ]
    count = evidence.get("works_count")
    schools = sorted(
        evidence.get("schools") or [],
        key=lambda school: max(school.get("years") or [0]),
        reverse=True,
    )
    lines = [
        f"Other names: {join_some(evidence.get('other_names'))}",
        f"ORCID: {evidence.get('orcid') or 'not given'}",
        f"Number of papers: {'not given' if count is None else count}",
        f"Topics: {join_some(evidence.get('topics'))}",
        "Schools, newest first:" if schools else "Schools: not given",
    ]
    for school in schools[:SHOW_AT_MOST]:
        years = year_ranges(school.get("years") or []) or "years not given"
        lines.append(f"  {school['name']} ({years})")
    if len(schools) > SHOW_AT_MOST:
        lines.append(f"  and {len(schools) - SHOW_AT_MOST} more")
    return lines


# Reading and changing the database


def get_researcher(conn: psycopg.Connection, researcher_id: int) -> dict:
    row = conn.cursor(row_factory=dict_row).execute(
        "SELECT id, name, department FROM researchers WHERE id = %s", (researcher_id,)
    ).fetchone()
    if row is None:
        raise ReviewError(f"There is no researcher with id {researcher_id}.")
    return row


def find_matches(
    conn: psycopg.Connection,
    researcher_id: int | None = None,
    status: str = "suggested",
    system: str | None = None,
) -> list[dict]:
    """Matches in id order for each researcher, never in order of likeness."""
    if researcher_id is not None:
        get_researcher(conn, researcher_id)
    return conn.cursor(row_factory=dict_row).execute(
        "SELECT m.id, m.outside_system AS system, m.outside_name, m.evidence, m.score,"
        " m.researcher_id, r.name AS researcher, r.department, s.url"
        " FROM name_matches m JOIN researchers r ON r.id = m.researcher_id"
        " JOIN sources s ON s.id = m.source_id"
        " WHERE m.status = %(status)s"
        " AND (%(researcher)s::integer IS NULL OR m.researcher_id = %(researcher)s)"
        " AND (%(system)s::text IS NULL OR m.outside_system = %(system)s)"
        " ORDER BY m.researcher_id, m.id",
        {"status": status, "researcher": researcher_id, "system": system},
    ).fetchall()


def decide(conn: psycopg.Connection, match_ids: list[int], status: str) -> Decision:
    """Save a person's decision. Changes nothing if any id is wrong.

    Papers and grants stay linked only while their match is confirmed.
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
        "UPDATE name_matches SET status = %(status)s,"
        " decided_at = CASE WHEN %(status)s = 'suggested' THEN NULL ELSE now() END"
        " WHERE id = ANY(%(ids)s) AND status <> %(status)s",
        {"status": status, "ids": ids},
    )
    if status == "confirmed":
        return Decision(matches, 0, 0)
    papers = conn.execute("DELETE FROM researcher_papers WHERE name_match_id = ANY(%s)", (ids,))
    grants = conn.execute("DELETE FROM researcher_grants WHERE name_match_id = ANY(%s)", (ids,))
    return Decision(matches, papers.rowcount, grants.rowcount)


def _refuse_missing(kind: str, wanted: list[int], found: list[int]) -> None:
    missing = [str(item) for item in wanted if item not in found]
    if missing:
        raise ReviewError(f"Nothing was changed. No {kind} with id: {', '.join(missing)}.")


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
    raise ReviewError(
        f"Nothing was changed. Match {match_id}: OpenAlex author {outside_name} {reason}"
    )


def researchers_to_reload(conn: psycopg.Connection, researcher_ids: list[int]) -> list[int]:
    """Those with another confirmed OpenAlex author. If both authors had the same
    paper, removing one author also removed that paper, so load again."""
    rows = conn.execute(
        "SELECT DISTINCT researcher_id FROM name_matches WHERE researcher_id = ANY(%s)"
        " AND outside_system = 'openalex' AND status = 'confirmed' ORDER BY researcher_id",
        (researcher_ids,),
    )
    return [row[0] for row in rows]


def find_papers(conn: psycopg.Connection, researcher_id: int, show_all: bool = False) -> list[dict]:
    """Papers not checked yet, or with show_all, every paper linked or checked."""
    return conn.cursor(row_factory=dict_row).execute(
        "SELECT p.id, p.year, p.title, l.id IS NOT NULL AS linked, l.name_on_paper,"
        " l.school_on_paper, c.verdict, c.note, s.url,"
        " ARRAY(SELECT t.name FROM paper_topics pt JOIN topics t ON t.id = pt.topic_id"
        "  WHERE pt.paper_id = p.id ORDER BY pt.score DESC NULLS LAST, t.name) AS topics"
        " FROM papers p JOIN sources s ON s.id = p.source_id"
        " LEFT JOIN researcher_papers l ON l.paper_id = p.id AND l.researcher_id = %(id)s"
        " LEFT JOIN paper_checks c ON c.paper_id = p.id AND c.researcher_id = %(id)s"
        " WHERE (l.id IS NOT NULL OR c.id IS NOT NULL) AND (%(all)s OR c.id IS NULL)"
        " ORDER BY p.year DESC NULLS LAST, p.id",
        {"id": researcher_id, "all": show_all},
    ).fetchall()


def check_papers(
    conn: psycopg.Connection,
    researcher_id: int,
    paper_ids: list[int],
    verdict: str,
    note: str | None = None,
) -> list[int]:
    """Save "correct" or "wrong" for papers. "wrong" also removes the link.

    Returns the papers that are not linked to the researcher afterwards.
    """
    get_researcher(conn, researcher_id)
    ids = sorted(set(paper_ids))
    known = [paper["id"] for paper in find_papers(conn, researcher_id, show_all=True)]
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
    if verdict == "wrong":
        conn.execute(
            "DELETE FROM researcher_papers WHERE researcher_id = %s AND paper_id = ANY(%s)",
            (researcher_id, ids),
        )
    linked = conn.execute(
        "SELECT paper_id FROM researcher_papers WHERE researcher_id = %s AND paper_id = ANY(%s)",
        (researcher_id, ids),
    ).fetchall()
    return [paper_id for paper_id in ids if (paper_id,) not in linked]


def find_grants(conn: psycopg.Connection, researcher_id: int) -> list[dict]:
    return conn.cursor(row_factory=dict_row).execute(
        "SELECT g.id, g.award_number, g.title, g.funder, g.starts_on, g.ends_on, l.role,"
        " l.name_match_id, s.url FROM researcher_grants l JOIN grants g ON g.id = l.grant_id"
        " JOIN sources s ON s.id = g.source_id WHERE l.researcher_id = %s"
        " ORDER BY g.starts_on DESC NULLS LAST, g.id",
        (researcher_id,),
    ).fetchall()


# What each command prints


def show_matches(matches: list[dict], status: str) -> None:
    if not matches:
        say(f"No {status} matches found.")
        return
    researcher_id = None
    for match in matches:
        if match["researcher_id"] != researcher_id:
            researcher_id = match["researcher_id"]
            say(f"=== Researcher {researcher_id}: {match['researcher']}, {match['department']} ===")
            say()
        say(f"Match {match['id']} ({status}): {match['outside_name']}")
        say(f"  From: {match['system']}")
        say(f"  Open: {match['url']}")
        if match["score"] is not None:
            say(f"  Score: {match['score']:.2f}")
        for line in evidence_lines(match["system"], match["evidence"]):
            say(f"  {line}")
        say()
    say(f"Matches shown: {len(matches)}. Open each link and decide.")
    say("Put the match number in place of ID:")
    say(f"  {RUN} loaders.review confirm ID")
    say(f"  {RUN} loaders.review reject ID")
    say(f"  {RUN} loaders.review undo ID")


def show_decision(conn: psycopg.Connection, decision: Decision, status: str) -> None:
    for match in decision.matches:
        say(
            f"Match {match['id']} is now {status}: {match['outside_name']} ({match['system']})"
            f" for {match['researcher']}."
        )
    if status == "confirmed":
        say("Next, load the records:")
        for system, researcher_id in sorted(
            {(match["system"], match["researcher_id"]) for match in decision.matches}
        ):
            records = "papers" if system == "openalex" else "grants"
            say(f"  {RUN} loaders.{system} {records} --researcher {researcher_id}")
        return
    say(f"Links removed. Papers: {decision.papers_removed}. Grants: {decision.grants_removed}.")
    if decision.papers_removed:
        ids = [match["researcher_id"] for match in decision.matches]
        for researcher_id in researchers_to_reload(conn, ids):
            say(f"Researcher {researcher_id} has another confirmed OpenAlex author.")
            say("Load again, in case both had the same paper:")
            say(f"  {RUN} loaders.openalex papers --researcher {researcher_id}")


def show_papers(researcher: dict, papers: list[dict], show_all: bool) -> None:
    say(f"=== Papers of researcher {researcher['id']}: {researcher['name']} ===")
    say()
    if not papers:
        say("No papers found." if show_all else "No papers left to check. Add --all to see all.")
        return
    for paper in papers:
        say(f"Paper {paper['id']} ({paper['year'] or 'year not given'}): {paper['title']}")
        if paper["linked"]:
            say(f"  Name on the paper: {paper['name_on_paper'] or 'not given'}")
            say(f"  School on the paper: {paper['school_on_paper'] or 'not given'}")
        else:
            say("  Not linked to this researcher now")
        say(f"  Topics: {join_some(paper['topics'])}")
        say(f"  Open: {paper['url']}")
        if show_all:
            say(f"  Checked: {paper['verdict'] or 'not yet'}")
        if paper["note"]:
            say(f"  Note: {paper['note']}")
        say()
    say(f"Papers shown: {len(papers)}. Put the paper number in place of ID:")
    say(f"  {RUN} loaders.review paper-correct {researcher['id']} ID")
    say(f'  {RUN} loaders.review paper-wrong {researcher["id"]} ID --note "why"')


def show_grants(researcher: dict, grants: list[dict]) -> None:
    say(f"=== Grants of researcher {researcher['id']}: {researcher['name']} ===")
    say()
    if not grants:
        say("No grants loaded.")
        return
    for grant in grants:
        say(f"Grant {grant['id']}: {grant['title']}")
        say(f"  Award number: {grant['award_number']} ({grant['funder']})")
        say(f"  Role: {grant['role']}")
        say(f"  Dates: {date_range(grant['starts_on'], grant['ends_on'])}")
        say(f"  Open: {grant['url']}")
        say(f"  Came from match: {grant['name_match_id']}")
        say()
    say(f"Grants shown: {len(grants)}. To remove one, reject the match it came from:")
    say(f"  {RUN} loaders.review reject ID")


# The command line


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m loaders.review", description="Check matches, papers and grants by eye."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("list", help="show matches and their evidence")
    command.add_argument("--researcher", type=int, metavar="ID")
    command.add_argument(
        "--status", choices=["suggested", "confirmed", "rejected"], default="suggested"
    )
    command.add_argument("--system", choices=["openalex", "nsf"])

    for name, text in (
        ("confirm", "yes, this record is our researcher"),
        ("reject", "no, this is someone else. Removes its papers and grants"),
        ("undo", "back to suggested. Removes its papers and grants"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("ids", type=int, nargs="+", metavar="ID")

    command = commands.add_parser("papers", help="show loaded papers that need a check")
    command.add_argument("researcher", type=int, metavar="RESEARCHER_ID")
    command.add_argument("--all", action="store_true", help="also show papers already checked")

    for name, text in (
        ("paper-correct", "this paper is theirs"),
        ("paper-wrong", "this paper is not theirs. Removes the link"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("researcher", type=int, metavar="RESEARCHER_ID")
        command.add_argument("ids", type=int, nargs="+", metavar="PAPER_ID")
        command.add_argument("--note", help="why you decided this")

    command = commands.add_parser("grants", help="show loaded grants")
    command.add_argument("researcher", type=int, metavar="RESEARCHER_ID")
    return parser


def _run(conn: psycopg.Connection, args: argparse.Namespace) -> None:
    statuses = {"confirm": "confirmed", "reject": "rejected", "undo": "suggested"}
    if args.command == "list":
        show_matches(find_matches(conn, args.researcher, args.status, args.system), args.status)
    elif args.command in statuses:
        status = statuses[args.command]
        show_decision(conn, decide(conn, args.ids, status), status)
    elif args.command == "papers":
        researcher = get_researcher(conn, args.researcher)
        show_papers(researcher, find_papers(conn, args.researcher, args.all), args.all)
    elif args.command == "grants":
        researcher = get_researcher(conn, args.researcher)
        show_grants(researcher, find_grants(conn, args.researcher))
    else:
        verdict = args.command.removeprefix("paper-")
        unlinked = check_papers(conn, args.researcher, args.ids, verdict, args.note)
        say(f"Marked {verdict}: {', '.join(str(item) for item in sorted(set(args.ids)))}.")
        if verdict == "wrong":
            say("They are no longer linked to this researcher.")
        elif unlinked:
            say(f"Not linked yet: {', '.join(str(item) for item in unlinked)}.")
            say("To bring the link back, run:")
            say(f"  {RUN} loaders.openalex papers --researcher {args.researcher}")


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    try:
        with connect() as conn:
            _run(conn, args)
    except ReviewError as error:
        raise SystemExit(printable(str(error))) from None


if __name__ == "__main__":
    main()
