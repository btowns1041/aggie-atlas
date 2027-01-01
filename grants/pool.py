"""Make a page of open grants for a person to label, before any scores are seen.

    python -m grants.pool

It picks three professors by a fixed draw. Each gets the top ten of both ways of
matching and some random grants, shuffled. The page does not say where a grant came
from, because that could sway the answer. The first two professors are for practice and
the third is kept aside for the final test.
"""

import json
import random
from html import escape
from pathlib import Path

import psycopg

from db.connection import connect
from grants import queries
from grants.deadlines import today_eastern
from grants.evaluation import names_file
from grants.matching import match_by_meaning, match_by_words
from labeling.summary import STYLE, professor_card
from loaders.fetch import data_dir

PROFESSORS, RANDOM_GRANTS, TOP = 3, 6, 10
FEWEST_RECORDS = 10  # a person cannot judge fit from only a few titles
SEED = 16
TEXT_SHOWN = 600


def pick_professors(conn: psycopg.Connection) -> list[tuple[int, str]]:
    people = conn.execute(
        "SELECT r.id, r.name FROM researchers r WHERE"
        " (SELECT count(*) FROM researcher_papers p WHERE p.researcher_id = r.id)"
        " + (SELECT count(*) FROM researcher_grants g WHERE g.researcher_id = r.id) >= %s"
        " ORDER BY r.name",
        (FEWEST_RECORDS,),
    ).fetchall()
    return random.Random(SEED).sample(people, min(PROFESSORS, len(people)))


def pick_grants(conn: psycopg.Connection, researcher_id: int, open_ids: list[int]) -> list[int]:
    chosen = set()
    for match in (match_by_words, match_by_meaning):
        chosen |= {m.opportunity_id for m in match(conn, researcher_id, open_ids, TOP)}
    order = random.Random(SEED + researcher_id)
    rest = sorted(set(open_ids) - chosen)
    chosen |= set(order.sample(rest, min(RANDOM_GRANTS, len(rest))))
    mixed = sorted(chosen)
    order.shuffle(mixed)
    return mixed


def _grant(number: int, grant: dict) -> str:
    text = grant["description"] or "No description given."
    short = text[:TEXT_SHOWN] + ("..." if len(text) > TEXT_SHOWN else "")
    return (
        f'<section class="card"><h3>{number}. <a href="{escape(grant["source_url"])}"'
        f' target="_blank" rel="noopener">{escape(grant["title"])}</a></h3>'
        f'<p class="quiet">{escape(grant["agency"])}, read {grant["fetched_at"]:%Y-%m-%d}</p>'
        f"<p>{escape(short)}</p></section>"
    )


def build(conn: psycopg.Connection) -> tuple[str, list[dict]]:
    """The page, and what each number on it stands for."""
    grants = {g["id"]: g for g in queries.open_grants(conn, today_eastern())}
    parts, answers = [], []
    for place, (researcher_id, name) in enumerate(pick_professors(conn)):
        group = "practice" if place < PROFESSORS - 1 else "final"
        parts.append(f"<h2>Professor {place + 1}: {escape(name)}</h2>")
        parts.append(f"<details><summary>What {escape(name)} works on</summary>"
                     f"{professor_card(conn, researcher_id)}</details>")
        for number, grant_id in enumerate(pick_grants(conn, researcher_id, list(grants)), 1):
            grant = grants[grant_id]
            parts.append(_grant(number, grant))
            answers.append({"professor": f"Professor {place + 1}", "name": name,
                            "number": number, "group": group,
                            "grants_gov_id": grant["grants_gov_id"], "title": grant["title"]})
    page = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Grants to label</title><style>{STYLE.read_text(encoding='utf-8')}</style></head>"
        "<body><h1>Grants to label</h1><p>For each grant, ask: could this professor lead a"
        " project on this, using what they already work on?</p><p>The order is shuffled and"
        f" means nothing.</p>{''.join(parts)}</body></html>\n"
    )
    return page, answers


def main() -> None:
    folder: Path = data_dir() / "labeling"
    with connect() as conn:
        page, answers = build(conn)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "grants.html").write_text(page, encoding="utf-8")
    (folder / "grants_to_label.json").write_text(json.dumps(answers, indent=1), encoding="utf-8")
    names = {answer["professor"]: answer["name"] for answer in answers}
    names_file().write_text(json.dumps(names, indent=1), encoding="utf-8")
    print(f"Wrote {len(answers)} grants to {folder / 'grants.html'}")


if __name__ == "__main__":
    main()
