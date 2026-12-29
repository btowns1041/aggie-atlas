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

import psycopg

from db.connection import connect
from loaders.matches import (
    Decision,
    MatchError,
    check_papers,
    decide,
    get_researcher,
    list_grants,
    list_matches,
    list_papers,
    researchers_to_reload,
)

RUN = ".venv/bin/python -m"
SHOW_AT_MOST = 8
# Color and window title codes, which start with the escape character.
ESCAPE_CODE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")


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
        show_matches(list_matches(conn, args.researcher, args.status, args.system), args.status)
    elif args.command in statuses:
        status = statuses[args.command]
        show_decision(conn, decide(conn, args.ids, status), status)
    elif args.command == "papers":
        researcher = get_researcher(conn, args.researcher)
        show_papers(researcher, list_papers(conn, args.researcher, args.all), args.all)
    elif args.command == "grants":
        researcher = get_researcher(conn, args.researcher)
        show_grants(researcher, list_grants(conn, args.researcher))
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
    except MatchError as error:
        raise SystemExit(printable(str(error))) from None


if __name__ == "__main__":
    main()
