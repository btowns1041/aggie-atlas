"""Label pairs in the terminal: python -m labeling.label --by YOUR_INITIALS

Each answer is saved right away. Quit at any time and run it again to go on.
"""

import argparse
import unicodedata
from collections.abc import Callable
from pathlib import Path

from labeling import LABELS_FILE, PAIRS_FILE
from labeling.labels import read_labels, save_label
from labeling.pairs import read_pairs
from labeling.records import Outside, Pair, Researcher, Work

ITEMS_SHOWN = 8
KEYS = {"s": "same", "d": "different", "u": "unsure"}
HELP = "s = same person, d = different, u = unsure, b = back one, q = quit"


def clean(text: object) -> str:
    """Drop control characters, because outside text could contain terminal codes."""
    return "".join(c if unicodedata.category(c)[0] != "C" else " " for c in str(text)).strip()


def show_researcher(person: Researcher) -> str:
    lines = [
        "OUR RESEARCHER",
        f"  Name:         {clean(person.name)}",
        f"  Affiliation:  {clean(person.department)}, NC A&T",
        f"  Profile:      {clean(person.profile_url or 'not given')}",
        _source_line(person),
    ]
    return "\n".join(lines + _work_lines("Confirmed papers", person.works))


def show_outside(record: Outside) -> str:
    facts = record.evidence
    lines = [
        f"OUTSIDE RECORD ({clean(record.system)} {clean(record.outside_id)})",
        f"  Name:         {clean(record.name)}",
    ]
    if record.system == "nsf":
        dates = f"{facts.get('starts_on') or '?'} to {facts.get('ends_on') or '?'}"
        lines += [
            f"  Affiliation:  {clean(facts.get('school') or 'not given')}",
            f"  Grant:        {clean(facts.get('award_title') or 'no title')}",
            f"  Dates:        {clean(dates)}",
            f"  Role:         {clean(facts.get('role') or 'not given')}",
            f"  All people:   {_join(facts.get('investigators'))}",
            _source_line(record),
        ]
        return "\n".join(lines)

    schools = [_school(school) for school in facts.get("schools") or []]
    lines += [
        f"  Affiliations: {_join(schools)}",
        f"  Other names:  {_join(facts.get('other_names'))}",
        f"  Topics:       {_join(facts.get('topics'))}",
        f"  ORCID:        {clean(facts.get('orcid') or 'not given')}",
        f"  Paper count:  {clean(facts.get('works_count') or 'not given')}",
        _source_line(record),
    ]
    return "\n".join(lines + _work_lines("Some papers", record.works))


def _join(items: list | None) -> str:
    """List a few items, and say how many are hidden."""
    items = items or []
    shown = "; ".join(clean(item) for item in items[:ITEMS_SHOWN])
    if len(items) > ITEMS_SHOWN:
        shown += f" ({ITEMS_SHOWN} of {len(items)})"
    return shown or "not given"


def _school(school: dict) -> str:
    years = school.get("years") or []
    when = f" ({min(years)} to {max(years)})" if years else ""
    return f"{school.get('name')}{when}"


def _source_line(record: Researcher | Outside) -> str:
    return f"  Source:       {clean(record.source_url)} (read {clean(record.fetched_at)[:10]})"


def _work_lines(heading: str, works: tuple[Work, ...]) -> list[str]:
    if not works:
        return [f"  {heading}: none saved"]
    lines = [f"  {heading}:"]
    for work in works[:ITEMS_SHOWN]:
        lines.append(f"    {work.year or 'no year'}  {clean(work.title)}")
        lines.append(f"             {clean(work.url)}")
    return lines


def show_pair(pair: Pair) -> str:
    """The rule and group are left out, because they could sway the answer."""
    return f"{show_researcher(pair.researcher)}\n\n{show_outside(pair.outside)}"


def run(
    pairs: list[Pair],
    labels_path: Path,
    labeled_by: str,
    ask: Callable[[str], str] = input,
    show: Callable[[str], None] = print,
) -> int:
    """Ask about every pair without a label. Returns how many answers were saved."""
    done = read_labels(labels_path)
    # Pair IDs are hashes, so this order mixes easy and hard pairs.
    todo = sorted((p for p in pairs if p.pair_id not in done), key=lambda p: p.pair_id)
    show(f"{len(pairs) - len(todo)} of {len(pairs)} pairs are labeled. {HELP}")

    saved = position = 0
    while position < len(todo):
        pair = todo[position]
        show(f"\n{'=' * 72}\nPair {position + 1} of {len(todo)} left to label\n")
        show(show_pair(pair))
        try:
            answer = ask("\nSame person? [s/d/u/b/q] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = "q"
        if answer == "q":
            break
        if answer == "b":
            if position == 0:
                show("This is the first pair of this session.")
            position = max(0, position - 1)
        elif answer in KEYS:
            save_label(labels_path, pair.pair_id, KEYS[answer], labeled_by)
            saved += 1
            position += 1
        else:
            show(f"Not saved. {HELP}")

    show(f"\nSaved {saved} answers in {labels_path}.")
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description="Label pairs of records by hand.")
    parser.add_argument("--by", required=True, help="who is labeling, such as initials")
    parser.add_argument("--pairs", type=Path, default=PAIRS_FILE)
    parser.add_argument("--labels", type=Path, default=LABELS_FILE)
    args = parser.parse_args()

    if not args.by.strip():
        parser.error("--by cannot be empty")
    pairs = read_pairs(args.pairs)
    if not pairs:
        parser.exit(1, "There are no pairs yet. Run: python -m labeling.make_pairs\n")
    run(pairs, args.labels, args.by)


if __name__ == "__main__":
    main()
