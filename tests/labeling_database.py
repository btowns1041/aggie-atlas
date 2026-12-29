"""Puts FAKE pairs in the test database for the labeling tests."""

from datetime import UTC, datetime

from labeling.records import Pair
from loaders.add_researcher import add_researcher
from loaders.sources import save_source


def save_records(conn, pairs: list[Pair]) -> None:
    """Save the people and sources, as the loaders would. Adds no name_matches."""
    now = datetime.now(UTC)
    for pair in pairs:
        person = pair.researcher
        add_researcher(conn, person.name, person.department, person.source_url, now)
        save_source(conn, pair.outside.source_url, "FAKE source", now)
