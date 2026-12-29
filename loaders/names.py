"""Read a person's name as it is written.

This only finds the first and last name. It never says whether two names are
the same person.
"""

import re
from typing import NamedTuple

# Endings such as "Jr." or "Ph.D." are not part of the name. "MD" and "PE" only
# count after a comma, because "Md" is also a first name.
_ENDING = r"(?:ph\.?\s?d|jr|sr|ii|iii|iv)\.?"
_ENDINGS_AT_END = re.compile(rf"(?:\s+{_ENDING})+\s*$", re.IGNORECASE)
_ONLY_ENDINGS = re.compile(rf"(?:\s*(?:{_ENDING}|m\.?d\.?|p\.?e\.?)(?=\s|$))+\s*", re.IGNORECASE)
_ACCENTS = "\u0300-\u036f"  # accents stored apart from their letter
_WORD = re.compile(rf"[^\W_](?:[\w{_ACCENTS}'\u2019\u2010\u2011-]*[\w{_ACCENTS}])?")


class Name(NamedTuple):
    first: str
    last: str


def read_name(name: str) -> Name:
    """The first and last word of a name, without endings such as "Jr.".

    Reads "First Last", "Last, First" and "First Last, Ph.D.". Capital letters,
    accents, hyphens and apostrophes stay, so each caller can keep or drop them.
    One word is both first and last. A name without letters gives two empty texts.
    """
    before_comma, *after = name.split(",")
    parts = [before_comma, *(part for part in after if not _ONLY_ENDINGS.fullmatch(part))]
    found = [_WORD.findall(_ENDINGS_AT_END.sub("", part)) for part in parts]
    found = [words for words in found if words]
    if not found:
        return Name("", "")
    # With a comma left, the last name was written first.
    first_words = found[1] if len(found) > 1 else found[0]
    return Name(first_words[0], found[0][-1])
