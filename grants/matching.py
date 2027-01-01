"""Phase 5: which open grants fit a researcher?

Each open grant is compared with every paper and past grant of the researcher. Its
score is the average of the best three, so one lucky paper is not enough, and the
rest of a long career does not water it down.

There are two ways to compare:

By meaning, the one the app uses:
  The same small AI model as the search turns both texts into numbers. Similar
  numbers mean a similar meaning.

By words, used when the model is not running, and to compare with:
  Count the words both texts share. A word that is rare among all these texts, such
  as "malware", counts much more than a common one, such as "program". This is
  called TF-IDF.

Eligibility is not part of the score. It is a rule and not a matter of fit, so the
page shows it instead.
"""

import logging
import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import psycopg

from search.index import read_texts, read_vectors
from search.model import ModelNotReady, similarity

log = logging.getLogger(__name__)

BEST = 3  # how many of the researcher's records count, or all of them if they have fewer

_LINKS = """
SELECT 'paper', paper_id FROM researcher_papers WHERE researcher_id = %(id)s
UNION ALL SELECT 'grant', grant_id FROM researcher_grants WHERE researcher_id = %(id)s
"""
_WORD = re.compile(r"[a-z][a-z0-9+#-]+")
# Words in nearly every grant or paper. TF-IDF already makes them count for little.
_COMMON = frozenset(
    "the and for of to in on with by from an or as at is are be this that these those will"
    " which their its can may our we it has have not".split()
)

Record = tuple[str, int]  # ("paper", 12)


@dataclass(frozen=True)
class GrantMatch:
    opportunity_id: int
    score: float  # higher is better
    # The researcher's own records that made it fit. The page builds the reason.
    paper_ids: tuple[int, ...]
    grant_ids: tuple[int, ...]


def match_grants(
    conn: psycopg.Connection,
    researcher_id: int,
    open_opportunity_ids: Sequence[int],
    limit: int = 10,
) -> list[GrantMatch]:
    """Return up to `limit` of the given open grants for one researcher, best first.

    The caller has already removed grants that are closed.
    """
    try:
        return match_by_meaning(conn, researcher_id, open_opportunity_ids, limit)
    except ModelNotReady as error:
        log.warning("Matching by words only. %s", error)
        return match_by_words(conn, researcher_id, open_opportunity_ids, limit)


def match_by_meaning(
    conn: psycopg.Connection, researcher_id: int, open_ids: Sequence[int], limit: int = 10
) -> list[GrantMatch]:
    vectors = read_vectors(conn)
    if open_ids and not any(("opportunity", i) in vectors for i in open_ids):
        raise ModelNotReady("Run python -m search.index first")
    return _match(conn, researcher_id, open_ids, limit, vectors, similarity)


def match_by_words(
    conn: psycopg.Connection, researcher_id: int, open_ids: Sequence[int], limit: int = 10
) -> list[GrantMatch]:
    return _match(conn, researcher_id, open_ids, limit, _word_weights(read_texts(conn)), _overlap)


def _match(
    conn: psycopg.Connection,
    researcher_id: int,
    open_ids: Sequence[int],
    limit: int,
    known: dict[Record, object],
    alike: Callable[..., float],
) -> list[GrantMatch]:
    mine = [(kind, i) for kind, i in conn.execute(_LINKS, {"id": researcher_id})]
    mine = [record for record in mine if record in known]
    matches = []
    for opportunity_id in dict.fromkeys(open_ids):
        wanted = known.get(("opportunity", opportunity_id))
        if wanted is None or not mine:
            continue
        best = sorted(((alike(wanted, known[r]), r) for r in mine), reverse=True)[:BEST]
        score = sum(points for points, _ in best) / len(best)
        if score <= 0:
            continue
        shown = [record for points, record in best if points > 0]
        matches.append(
            GrantMatch(
                opportunity_id,
                score,
                tuple(i for kind, i in shown if kind == "paper"),
                tuple(i for kind, i in shown if kind == "grant"),
            )
        )
    matches.sort(key=lambda match: (-match.score, match.opportunity_id))
    return matches[:limit]


def _word_weights(texts: dict[Record, str]) -> dict[Record, dict[str, float]]:
    """The words of each text, with rare words heavy. Every text gets length 1."""
    counts = {
        record: Counter(w for w in _WORD.findall(text.lower()) if w not in _COMMON)
        for record, text in texts.items()
    }
    used_in = Counter(word for words in counts.values() for word in words)
    result = {}
    for record, words in counts.items():
        weights = {
            word: (1 + math.log(times)) * math.log(1 + len(texts) / used_in[word])
            for word, times in words.items()
        }
        length = math.hypot(*weights.values()) or 1.0
        result[record] = {word: weight / length for word, weight in weights.items()}
    return result


def _overlap(one: dict[str, float], two: dict[str, float]) -> float:
    return sum(weight * two[word] for word, weight in one.items() if word in two)
