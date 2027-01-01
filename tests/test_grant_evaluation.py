"""Scoring the grant matches and making the list to label. All data is FAKE."""

from datetime import UTC, date, datetime

import pytest

from grants import pool
from grants.evaluation import COLUMNS, read_labels, score_matches
from loaders.sources import save_source
from tests.fake_research import add_fake_research


def test_only_labeled_grants_count_in_the_share():
    result = score_matches(["1", "2", "3", "4"], good={"1", "2", "9"}, bad={"3"})
    assert (result.good, result.bad, result.not_labeled) == (2, 1, 1)
    assert str(result) == "67% fit (2 of 3, 1 not labeled)"
    assert str(score_matches([], set(), set())) == "unknown fit (0 of 0)"


def test_labels_are_read_and_typing_mistakes_are_named(tmp_path):
    file = tmp_path / "labels.csv"
    file.write_text(",".join(COLUMNS) + "\nFAKE Ada,1,FAKE grant,yes,practice\n")
    [label] = read_labels(file)
    assert label.fits and label.group == "practice"
    file.write_text(",".join(COLUMNS) + "\nFAKE Ada,1,FAKE grant,maybe,practice\n")
    with pytest.raises(ValueError, match="Line 2"):
        read_labels(file)


def test_the_list_to_label_hides_where_a_grant_came_from(db, monkeypatch):
    add_fake_research(db, many_papers=12)
    monkeypatch.setattr(pool, "match_by_meaning", lambda *args: [])
    monkeypatch.setattr(pool, "today_eastern", lambda: date(2026, 12, 31))
    source = save_source(db, "https://example.com/FAKE/open", "FAKE", datetime.now(UTC))
    for number in range(20):
        title = f"FAKE <b>drones</b> {number}" if number < 3 else f"FAKE other {number}"
        db.execute(
            "INSERT INTO opportunities (grants_gov_id, opportunity_number, title, agency,"
            " source_id) VALUES (%s, 'FAKE', %s, 'FAKE', %s)", (str(number), title, source))
    page, answers = pool.build(db)
    people = {(a["professor"], a["name"]) for a in answers}
    assert people == {("Professor 1", "FAKE Ada Example")}  # the other has one paper
    assert len({a["grants_gov_id"] for a in answers}) == len(answers) > pool.RANDOM_GRANTS
    assert "<b>" not in page
    assert "random" not in page.lower()
    assert pool.build(db) == (page, answers)  # the same list every time
