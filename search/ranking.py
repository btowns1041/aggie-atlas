"""Phase 4: which researchers fit a student's interest?

There are two searches, and both give each professor the average of their best five
papers and grants. Adding them all up would only find whoever published the most.

By meaning, the one the app uses:
  A small AI model gives the interest and every paper and grant a list of numbers.
  Similar numbers mean a similar meaning, so the words do not have to match.

By words, used when the model is not running:
  1. Split the interest into topics: "drones, c++ and AI" becomes three.
  2. Find the papers and grants that contain every word of a topic. Postgres ignores
     endings, so "network" also finds "networks".
  3. A topic in the title or OpenAlex topics is worth 1, and less in the abstract.
"""

import logging
import re
from collections import defaultdict
from dataclasses import dataclass

import psycopg

from search.index import read_vectors
from search.model import ModelNotReady, embed, similarity

log = logging.getLogger(__name__)

BEST = 5  # how many records count. Fewer than this lowers the average
ABSTRACT_ONLY = 0.4
# Below this nobody is shown. It is the rule used to label the test: two titles that fit.
ENOUGH = 2 / BEST
# The same for meaning. On the practice searches, the best professor scored at most
# 0.26 when nobody fits, and at least 0.36 when somebody does.
ENOUGH_ALIKE = 0.28

# Words students put around their topic. They would match papers about research.
_FILLER = re.compile(
    r"\b(?:i|i'm|im|like|love|want|know|to|a|an|the|do|in|on|about|with|into|some|something"
    r"|interested|undergraduate|undergrad|research|opportunit(?:y|ies)|labs?|professors?)\b",
    re.IGNORECASE,
)
_BETWEEN_TOPICS = re.compile(r"[,;/\n]|\band\b|\bor\b", re.IGNORECASE)

# Postgres drops + and #, so "C++" would find every "vitamin C". Only used with the
# fixed column names below, never with outside text.
_KEEP_SIGNS = "replace(replace(lower({}), 'c++', 'cplusplus'), 'c#', 'csharp')"

_LINKS = """
SELECT researcher_id, 'paper' AS kind, paper_id AS id FROM researcher_papers
UNION ALL SELECT researcher_id, 'grant', grant_id FROM researcher_grants
"""

_MATCHES = """
WITH asked AS (
    SELECT number, plainto_tsquery('english', {words}) AS wanted
    FROM unnest(%(topics)s::text[]) WITH ORDINALITY AS t (words, number)
), records AS (
    SELECT 'paper' AS kind, p.id, to_tsvector('english', {title} || ' ' || coalesce(
               (SELECT string_agg(t.name, ' . ') FROM paper_topics pt
                JOIN topics t ON t.id = pt.topic_id WHERE pt.paper_id = p.id), '')) AS main,
           to_tsvector('english', {abstract}) AS abstract
    FROM papers p
    UNION ALL
    SELECT 'grant', p.id, to_tsvector('english', {title}), to_tsvector('english', {abstract})
    FROM grants p
), found AS (
    SELECT r.kind, r.id, max(CASE WHEN r.main @@ t.wanted THEN 1 ELSE %(abstract)s END) AS points
    FROM records r JOIN asked t ON (r.main || r.abstract) @@ t.wanted
    GROUP BY r.kind, r.id
)
SELECT l.researcher_id, f.kind, f.id, f.points::float
FROM found f JOIN ({links}) l USING (kind, id)
""".format(
    links=_LINKS,
    words=_KEEP_SIGNS.format("words"),
    title=_KEEP_SIGNS.format("p.title"),
    abstract=_KEEP_SIGNS.format("coalesce(p.abstract, '')"),
)


@dataclass(frozen=True)
class RankedResearcher:
    researcher_id: int
    score: float  # higher is better
    # The records that made this person fit. The page builds the reason from them.
    paper_ids: tuple[int, ...]
    grant_ids: tuple[int, ...]


def split_topics(query: str) -> list[str]:
    """The separate things a student asked for, without the words around them."""
    parts = (_FILLER.sub(" ", part) for part in _BETWEEN_TOPICS.split(query))
    return [" ".join(part.split()) for part in parts if re.search(r"\w", part)]


def rank_researchers(
    conn: psycopg.Connection, query: str, limit: int = 5
) -> list[RankedResearcher]:
    """Return up to `limit` researchers for the interest typed, best first.

    Nobody is returned when nobody has enough work on it.
    """
    try:
        return rank_by_meaning(conn, query, limit)
    except ModelNotReady as error:
        log.warning("Searching by words only. %s", error)
        return rank_by_words(conn, query, limit)


def rank_by_meaning(
    conn: psycopg.Connection, query: str, limit: int = 5
) -> list[RankedResearcher]:
    vectors = read_vectors(conn)
    if not vectors:
        raise ModelNotReady("Run python -m search.index first")
    [wanted] = embed([query])
    alike = {record: similarity(wanted, vector) for record, vector in vectors.items()}
    records = defaultdict(list)
    for researcher_id, kind, record_id in conn.execute(_LINKS):
        if (kind, record_id) in alike:
            records[researcher_id].append((alike[kind, record_id], kind, record_id))
    return _best_researchers(records, ENOUGH_ALIKE, limit)


def rank_by_words(conn: psycopg.Connection, query: str, limit: int = 5) -> list[RankedResearcher]:
    records = defaultdict(list)
    rows = conn.execute(_MATCHES, {"topics": split_topics(query), "abstract": ABSTRACT_ONLY})
    for researcher_id, kind, record_id, points in rows:
        records[researcher_id].append((points, kind, record_id))
    return _best_researchers(records, ENOUGH, limit)


def _best_researchers(
    records: dict[int, list[tuple[float, str, int]]], enough: float, limit: int
) -> list[RankedResearcher]:
    """Average each person's best records, and drop people without enough."""
    ranked = []
    for researcher_id, found in records.items():
        best = sorted(found, reverse=True)[:BEST]
        score = sum(points for points, _, _ in best) / BEST
        if score >= enough:
            # Only records that fit are shown as the reason.
            shown = [(kind, i) for points, kind, i in best if points >= enough]
            ranked.append(
                RankedResearcher(
                    researcher_id,
                    score,
                    tuple(i for kind, i in shown if kind == "paper"),
                    tuple(i for kind, i in shown if kind == "grant"),
                )
            )
    ranked.sort(key=lambda item: (-item.score, item.researcher_id))
    return ranked[:limit]
