"""Phase 3: how likely are two records the same person?

The score only compares names, because each clue should be measured before it is
kept. The school is left out on purpose: our searches only return records that
already mention A&T, so it cannot tell two of them apart.

There is no "almost the same spelling" rule. Xiaohong and Xiaodong differ by one
letter and are different names.
"""

import re
import unicodedata
from dataclasses import dataclass

from loaders.names import read_name

# How sure a first name makes us, once the last names agree. These are judgments,
# not learned numbers. Only their order and the cutoff affect the results.
SAME_FIRST = 1.0
SHARED_GIVEN = 0.8  # "Anna Yu" and "Huiming Anna Yu"
SHORT_FORM = 0.7  # "Dan" and "Daniel"
INITIAL_ONLY = 0.6  # "J. Smith" could be Jane or John
NO_FIRST = 0.3  # only a last name to go on
OTHER_MIDDLE = 0.3  # "Jane A. Smith" and "Jane B. Smith"
OTHER_FIRST = 0.1

PART_OF_LAST = 0.8  # "Diaz" and "Diaz-Smith"
SWAPPED = 0.9  # "Yuan Xiaohong" for "Xiaohong Yuan"

# "Jr." and "Ph.D." are not names. "M.D." and "P.E." only count after a comma,
# because "Md" is also a first name.
_ENDINGS = re.compile(r"\b(?:ph\.?\s?d|jr|sr|ii|iii|iv)\b\.?|,\s*(?:m\.?d|p\.?e)\b\.?")


@dataclass(frozen=True)
class Person:
    """One of our researchers."""

    name: str
    department: str


@dataclass(frozen=True)
class OutsideRecord:
    """A record from another system that might be the same person."""

    system: str  # "openalex" or "nsf"
    name: str
    evidence: dict  # name_matches.evidence, described in docs/INTERFACES.md


def score_name_match(person: Person, record: OutsideRecord) -> float:
    """Return a number from 0 (different people) to 1 (the same person).

    A record can list several spellings. The best one counts.
    """
    spellings = [record.name, *(record.evidence.get("other_names") or [])]
    return max(compare_names(person.name, spelling) for spelling in spellings)


def compare_names(ours: str, theirs: str) -> float:
    """Last names must agree. Then the first names decide how sure we are."""
    our_given, our_last = _split(ours)
    their_given, their_last = _split(theirs)
    if not our_last or not their_last:
        return 0.0
    if our_last == their_last:
        return _compare_given(our_given, their_given)
    if set(our_last.split("-")) & set(their_last.split("-")):
        return PART_OF_LAST * _compare_given(our_given, their_given)
    if our_given and our_given == [their_last] and their_given == [our_last]:
        return SWAPPED
    return 0.0


def _compare_given(ours: list[str], theirs: list[str]) -> float:
    if not ours or not theirs:
        return NO_FIRST
    if "".join(ours) == "".join(theirs):  # "Xiao Hong" and "Xiaohong"
        return SAME_FIRST
    first, other = ours[0], theirs[0]
    if first == other or _initial_fits(first, other):
        if ours[1:] and theirs[1:] and not _fits(ours[1], theirs[1]):
            return OTHER_MIDDLE
        return SAME_FIRST if first == other and len(first) > 1 else INITIAL_ONLY
    if {word for word in ours if len(word) > 1} & set(theirs):
        return SHARED_GIVEN
    if min(len(first), len(other)) >= 3 and _starts(first, other):
        return SHORT_FORM
    return OTHER_FIRST


def _starts(one: str, two: str) -> bool:
    return one.startswith(two) or two.startswith(one)


def _initial_fits(one: str, two: str) -> bool:
    return min(len(one), len(two)) == 1 and _starts(one, two)


def _fits(one: str, two: str) -> bool:
    return one == two or _initial_fits(one, two)


def _split(name: str) -> tuple[list[str], str]:
    """The given names and the last name, in small letters without accents."""
    first, last = (_plain(part) for part in read_name(name))
    words = re.findall(r"\w[\w-]*", _ENDINGS.sub(" ", _plain(name)))
    if len(words) < 2:
        return [], last
    middle = list(words)
    for known in (first, last):
        if known in middle:
            middle.remove(known)
    return [word.replace("-", "") for word in (first, *middle)], last


def _plain(text: str) -> str:
    letters = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in letters if not unicodedata.combining(c)).casefold()
    return re.sub("[\u2010\u2011]", "-", re.sub("['\u2019]", "", text))
