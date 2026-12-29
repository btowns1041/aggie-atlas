"""What gets compared and labeled: one of our researchers and one outside record."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Work:
    """A paper, shown as evidence."""

    title: str
    year: int | None
    url: str


@dataclass(frozen=True)
class Researcher:
    name: str
    department: str
    profile_url: str | None
    source_url: str
    fetched_at: str
    works: tuple[Work, ...] = ()  # only papers a person already confirmed

    @property
    def key(self) -> str:
        """Stays the same when the database is rebuilt, unlike the table's id."""
        return f"{self.name}|{self.department}"


@dataclass(frozen=True)
class Outside:
    system: str  # "openalex" or "nsf"
    outside_id: str
    name: str
    evidence: dict  # name_matches.evidence, described in docs/INTERFACES.md
    source_url: str
    fetched_at: str
    works: tuple[Work, ...] = ()

    @property
    def key(self) -> str:
        # An NSF award number covers several people, so the name is needed too.
        return f"{self.system}|{self.outside_id}|{self.name}"


@dataclass(frozen=True)
class Pair:
    pair_id: str
    group: str  # "train" or "test"
    rule: str  # why the pair was picked, see labeling/pairs.py
    researcher: Researcher
    outside: Outside


def pair_to_dict(pair: Pair) -> dict:
    return asdict(pair)


def pair_from_dict(data: dict) -> Pair:
    return Pair(
        pair_id=data["pair_id"],
        group=data["group"],
        rule=data["rule"],
        researcher=Researcher(**_with_works(data["researcher"])),
        outside=Outside(**_with_works(data["outside"])),
    )


def _with_works(data: dict) -> dict:
    return {**data, "works": tuple(Work(**work) for work in data["works"])}
