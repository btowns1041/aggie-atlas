"""Phase 4: which researchers fit a student's interest?

This is a word search. It has four steps:

1. Split the interest into topics: "drones, c++ and AI" becomes three.
2. Find the papers and grants that contain every word of a topic. Postgres ignores
   endings, so "network" also finds "networks".
3. Give each record points: 1 for a topic in its title or OpenAlex topics, less for
   one that is only in the abstract.
4. A professor's score is the average of their best few records. Adding them all up
   would only find whoever published the most.
"""

import re
from collections import defaultdict
from dataclasses import dataclass

import psycopg

BEST = 5  # how many records count. Fewer than this lowers the average
ABSTRACT_ONLY = 0.4
# Below this nobody is shown. It is the rule used to label the test: two titles that fit.
ENOUGH = 2 / BEST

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
FROM found f JOIN (
    SELECT 'paper' AS kind, paper_id AS id, researcher_id FROM researcher_papers
    UNION ALL SELECT 'grant', grant_id, researcher_id FROM researcher_grants
) l USING (kind, id)
ORDER BY f.points DESC, f.kind, f.id DESC
""".format(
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
    records = defaultdict(list)
    rows = conn.execute(_MATCHES, {"topics": split_topics(query), "abstract": ABSTRACT_ONLY})
    for researcher_id, kind, record_id, points in rows:
        records[researcher_id].append((points, kind, record_id))
    ranked = []
    for researcher_id, found in records.items():
        best = found[:BEST]
        score = sum(points for points, _, _ in best) / BEST
        if score >= ENOUGH:
            ranked.append(
                RankedResearcher(
                    researcher_id,
                    score,
                    tuple(i for _, kind, i in best if kind == "paper"),
                    tuple(i for _, kind, i in best if kind == "grant"),
                )
            )
    ranked.sort(key=lambda item: (-item.score, item.researcher_id))
    return ranked[:limit]
