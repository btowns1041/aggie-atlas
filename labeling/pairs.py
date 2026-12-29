"""Pick pairs of records for a person to label.

This only decides which pairs are worth a look. It does not say whether a pair
is the same person, and it does not compute a similarity score. Each pair is
picked by the first rule that fits:

    same_last_same_initial   same last name and same first initial
    same_last                same last name, different first initial
    same_initials            different last name, both initials the same
    random                   none of the above, picked without looking at names

The first three give hard pairs. If a rule finds more than it may use, a hash
picks which ones to keep. That is as good as random, but repeatable.
"""

import hashlib
import json
import os
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from labeling.records import Outside, Pair, Researcher, pair_from_dict, pair_to_dict

TRAIN, TEST = "train", "test"

# The share of researchers whose pairs are set aside for the final test.
TEST_SHARE = 0.3

# The most pairs each rule may add for one researcher. 15 professors with up to
# 15 pairs each is close to the 200 pairs in the plan.
PAIRS_PER_RULE = {
    "same_last_same_initial": 6,
    "same_last": 4,
    "same_initials": 3,
    "random": 2,
}

# Endings such as "Jr." or ", Ph.D." are not part of the name.
ENDING_AFTER_COMMA = re.compile(r",\s*(ph\.?\s?d|m\.?d|p\.?e|jr|sr|ii|iii|iv)\b\.?")
ENDING_AT_END = re.compile(r"\s(ph\.?\s?d|jr|sr|ii|iii|iv)\.?\s*$")


def _name_words(name: str) -> list[str]:
    """Lowercase words without accents or endings: 'José Díaz, Jr.' -> jose, diaz."""
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).lower()

    plain = ENDING_AT_END.sub("", ENDING_AFTER_COMMA.sub("", plain))

    def words(text: str) -> list[str]:
        text = re.sub("['\u2019]", "", text)
        text = re.sub("[\u2010\u2011]", "-", text)
        text = "".join(c if c.isalnum() or c == "-" else " " for c in text)
        return [word.strip("-") for word in text.split() if word.strip("-")]

    parts = [words(part) for part in plain.split(",")]
    parts = [part for part in parts if part]
    if len(parts) > 1:  # "Last, First" becomes "First Last"
        return parts[1] + parts[0]
    return parts[0] if parts else []


def last_name_parts(name: str) -> set[str]:
    """The last word, split on hyphens: 'Ana Diaz-Smith' -> {diaz, smith}."""
    words = _name_words(name)
    return {p for p in words[-1].split("-") if p} if words else set()


def _initials(name: str) -> tuple[str, str]:
    words = _name_words(name)
    if not words:
        return ("", "")
    return (words[0][0], words[-1][0])


def pick_rule(researcher_name: str, outside_name: str) -> str:
    ours, theirs = _initials(researcher_name), _initials(outside_name)
    if last_name_parts(researcher_name) & last_name_parts(outside_name):
        return "same_last_same_initial" if ours[0] == theirs[0] else "same_last"
    if ours == theirs and ours != ("", ""):
        return "same_initials"
    return "random"


def _hash(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def pair_id_from_keys(researcher_key: str, outside_key: str) -> str:
    return _hash(researcher_key, outside_key)[:16]


def make_pair_id(researcher: Researcher, outside: Outside) -> str:
    """The same two records always get the same ID."""
    return pair_id_from_keys(researcher.key, outside.key)


def assign_groups(
    researchers: Iterable[Researcher], existing: dict[str, str] | None = None
) -> dict[str, str]:
    """Put each researcher, with all their pairs, in "train" or "test".

    Researchers who share a last name stay together, because they are compared
    with the same outside records. A researcher who already has a group keeps it.
    """
    groups = dict(existing or {})
    families: dict[str, set[str]] = {}
    for person in researchers:
        words = _name_words(person.name)
        family = words[-1].split("-")[-1] if words else person.key
        families.setdefault(family, set()).add(person.key)

    everyone = set(groups).union(*families.values())
    wanted = int(len(everyone) * TEST_SHARE + 0.5)

    for family in sorted(families, key=lambda name: _hash("group", name)):
        members = families[family]
        new = [key for key in members if key not in groups]
        known = {groups[key] for key in members if key in groups}
        if not new:
            continue
        if known:
            group = TEST if TEST in known else TRAIN
        else:
            in_test = sum(g == TEST for g in groups.values())
            group = TEST if in_test + len(new) <= wanted else TRAIN
        for key in new:
            groups[key] = group
    return groups


def _mixed_order(person: Researcher, records: list[Outside]) -> list[Outside]:
    """Take turns between systems, so many NSF awards cannot crowd out OpenAlex."""
    turns: Counter[str] = Counter()
    order = []
    for other in sorted(records, key=lambda record: make_pair_id(person, record)):
        order.append((turns[other.system], other.system, other))
        turns[other.system] += 1
    return [other for _, _, other in sorted(order, key=lambda item: item[:2])]


def make_pairs(
    researchers: list[Researcher],
    outside_records: list[Outside],
    existing: Iterable[Pair] = (),
    known_groups: dict[str, str] | None = None,
    award_names: dict[tuple[str, str], str] | None = None,
) -> list[Pair]:
    """Return the existing pairs, unchanged, followed by any new ones.

    One outside record is never used in both groups. Otherwise a training pair
    could give away the answer to a test pair.

    known_groups  {researcher key: group} for people who already have labels
    award_names   {(researcher key, award number): name} already in the database,
                  which holds only one person per award for each researcher
    """
    pairs = list(existing)
    seen = {pair.pair_id for pair in pairs}
    used = Counter((pair.researcher.key, pair.rule) for pair in pairs)
    groups = {pair.researcher.key: pair.group for pair in pairs}
    groups = assign_groups(researchers, groups | (known_groups or {}))
    names = dict(award_names or {})
    for pair in pairs:
        if pair.outside.system == "nsf":
            names[pair.researcher.key, pair.outside.outside_id] = pair.outside.name
    outside_group = {pair.outside.key: pair.group for pair in pairs}

    # Work rule by rule, so the hardest pairs get first pick of the records.
    for rule, limit in PAIRS_PER_RULE.items():
        for person in sorted(researchers, key=lambda r: r.key):
            group = groups[person.key]
            matches = [
                other for other in outside_records if pick_rule(person.name, other.name) == rule
            ]
            for other in _mixed_order(person, matches):
                pair_id = make_pair_id(person, other)
                if used[person.key, rule] >= limit:
                    break
                if pair_id in seen:
                    continue
                award = (person.key, other.outside_id)
                if other.system == "nsf" and names.get(award, other.name) != other.name:
                    continue
                if outside_group.setdefault(other.key, group) != group:
                    continue
                if other.system == "nsf":
                    names[award] = other.name
                pairs.append(Pair(pair_id, group, rule, person, other))
                seen.add(pair_id)
                used[person.key, rule] += 1
    return pairs


def read_pairs(path: Path) -> list[Pair]:
    """Read the pairs file, one JSON record per line."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as file:
        return [pair_from_dict(json.loads(line)) for line in file if line.strip()]


def write_pairs(path: Path, pairs: list[Pair]) -> None:
    """Write to a temporary file first, so a crash cannot damage the old one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        for pair in pairs:
            file.write(json.dumps(pair_to_dict(pair), ensure_ascii=False) + "\n")
    os.replace(temporary, path)
