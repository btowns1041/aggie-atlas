"""Write one page about every professor, to read while labeling searches.

    python -m labeling.summary

Everyone is listed by last name and shown the same way. It never says who fits a
search, because that would give away the answers a person has to choose.
"""

from html import escape
from pathlib import Path

import psycopg

from db.connection import connect
from loaders.fetch import data_dir
from loaders.names import read_name

TOPICS, GRANTS, PAPERS = 8, 6, 6  # the most shown of each
STYLE = Path(__file__).resolve().parent.parent / "web" / "static" / "style.css"


def _link(url: str | None, text: str) -> str:
    if not url or not url.startswith(("https://", "http://")):
        return escape(text)
    return f'<a href="{escape(url)}" target="_blank" rel="noopener">{escape(text)}</a>'


def _section(title: str, total: int, items: list[str]) -> str:
    if not items:
        return f'<h3>{title}</h3><p class="quiet">None loaded.</p>'
    count = f"{len(items)} of {total}" if total > len(items) else str(total)
    rows = "".join(f"<li>{item}</li>" for item in items)
    return f'<h3>{title} <span class="quiet">({count})</span></h3><ul>{rows}</ul>'


def _card(conn: psycopg.Connection, person_id: int, name: str, url: str | None) -> str:
    topics = conn.execute(
        "SELECT t.name, count(*) FROM researcher_papers rp"
        " JOIN paper_topics pt ON pt.paper_id = rp.paper_id JOIN topics t ON t.id = pt.topic_id"
        " WHERE rp.researcher_id = %s GROUP BY t.name ORDER BY 2 DESC, 1",
        (person_id,),
    ).fetchall()
    grants = conn.execute(
        "SELECT g.title, g.starts_on, g.ends_on, s.url, s.fetched_at FROM researcher_grants rg"
        " JOIN grants g ON g.id = rg.grant_id JOIN sources s ON s.id = g.source_id"
        " WHERE rg.researcher_id = %s ORDER BY g.starts_on DESC NULLS LAST, g.id",
        (person_id,),
    ).fetchall()
    papers = conn.execute(
        "SELECT p.title, p.year, s.url, s.fetched_at FROM researcher_papers rp"
        " JOIN papers p ON p.id = rp.paper_id JOIN sources s ON s.id = p.source_id"
        " WHERE rp.researcher_id = %s ORDER BY p.year DESC NULLS LAST, p.id",
        (person_id,),
    ).fetchall()
    few = ""
    if len(papers) < 5:
        few = "<p><strong>Few papers loaded.</strong> Check the profile before you decide.</p>"
    return "".join(
        [
            f'<section class="card" id="p{person_id}"><h2>{_link(url, name)}</h2>',
            few,
            _section(
                "Topics, by number of papers",
                len(topics),
                [f"{escape(topic)}: {count}" for topic, count in topics[:TOPICS]],
            ),
            _section(
                "Newest grants",
                len(grants),
                [
                    f"{_link(source, title)} <span class='quiet'>{_years(start, end)},"
                    f" read {read:%Y-%m-%d}</span>"
                    for title, start, end, source, read in grants[:GRANTS]
                ],
            ),
            _section(
                "Newest papers",
                len(papers),
                [
                    f"{_link(source, title)} <span class='quiet'>{year or 'no year'},"
                    f" read {read:%Y-%m-%d}</span>"
                    for title, year, source, read in papers[:PAPERS]
                ],
            ),
            "</section>",
        ]
    )


def professor_card(conn: psycopg.Connection, person_id: int) -> str:
    """One professor's topics, newest grants and newest papers, as HTML."""
    row = conn.execute(
        "SELECT id, name, profile_url FROM researchers WHERE id = %s", (person_id,)
    ).fetchone()
    return _card(conn, *row)


def _years(start, end) -> str:
    return f"{start.year if start else '?'} to {end.year if end else '?'}"


def build_page(conn: psycopg.Connection) -> str:
    people = conn.execute("SELECT id, name, profile_url FROM researchers").fetchall()
    people.sort(key=lambda row: (read_name(row[1]).last.casefold(), row[1].casefold()))
    names = "".join(f'<li><a href="#p{i}">{escape(name)}</a></li>' for i, name, _ in people)
    cards = "".join(_card(conn, *row) for row in people)
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Professors to label from</title><style>{STYLE.read_text(encoding='utf-8')}"
        "</style></head><body><h1>Professors to label from</h1>"
        "<p>For each student search, ask: would I send this student to this professor?"
        " Everyone is listed by last name, and the order means nothing.</p>"
        "<p>Topics come from OpenAlex and are sometimes wrong. Trust the titles more.</p>"
        f"<ul>{names}</ul>{cards}</body></html>\n"
    )


def main() -> None:
    path = data_dir() / "labeling" / "professors.html"
    with connect() as conn:
        page = build_page(conn)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
