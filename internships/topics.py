"""Compare typed topic names with the topics already in the database.

This is plain text comparison, not a score or a model. Only an exact name (capital
letters ignored) counts as a match. Anything looser is a suggestion that a person
has to pick.
"""

from collections.abc import Iterable, Sequence

MIN_LETTERS = 3


def suggest_topics(typed: str, existing: Iterable[str], limit: int = 8) -> list[str]:
    """Existing topics that contain the typed text, or are contained in it.

    "robotics" suggests "Robotics and Automation". Alphabetical, not ranked.
    """
    needle = " ".join(typed.split()).casefold()
    if len(needle) < MIN_LETTERS:
        return []
    found = []
    for name in existing:
        text = name.casefold()
        if needle in text or (len(text) >= MIN_LETTERS and text in needle):
            found.append(name)
    return sorted(found, key=str.casefold)[:limit]


def sort_typed_topics(
    typed: Sequence[str], existing: Iterable[str]
) -> tuple[list[str], dict[str, list[str]]]:
    """Split typed names into (exact matches, {unmatched name: suggestions}).

    Exact matches come back spelled the way the database spells them. A name with
    an empty suggestion list matches nothing at all.
    """
    names = list(existing)
    by_key = {name.casefold(): name for name in names}
    matched: list[str] = []
    unmatched: dict[str, list[str]] = {}
    for item in typed:
        name = by_key.get(item.casefold())
        if name is None:
            unmatched[item] = suggest_topics(item, names)
        elif name not in matched:
            matched.append(name)
    return matched, unmatched
