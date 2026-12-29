"""Phase 3, written by Brandon: how likely are two records the same person?"""

from dataclasses import dataclass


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
    """Return a number from 0 (different people) to 1 (the same person)."""
    raise NotImplementedError("Brandon writes this in Phase 3")
