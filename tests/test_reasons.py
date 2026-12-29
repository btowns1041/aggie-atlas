from search.ranking import RankedResearcher
from tests.fake_research import add_fake_research
from web.reasons import with_reasons


def test_a_reason_keeps_the_order_of_the_match(db):
    ids = add_fake_research(db)
    order = (ids["attack"], ids["drones"])
    match = RankedResearcher(ids["ada"], 1.0, order, (ids["grant"],))
    [(found, reason)], without_reason = with_reasons(db, [(ids["ada"], match)])
    assert (found, without_reason) == (match, 0)
    assert tuple(paper["id"] for paper in reason["papers"]) == order
    assert reason["grants"][0]["role"] == "lead"
    assert reason["papers"][0]["source"]["url"].startswith("https://example.com/FAKE/")
    assert reason["papers"][0]["source"]["fetched_at"]


def test_only_confirmed_records_count_and_the_rest_are_dropped(db):
    ids = add_fake_research(db)
    ada, bo = ids["ada"], ids["bo"]
    mixed = RankedResearcher(ada, 0.9, (ids["water"], ids["drones"]), ())  # water is Bo's
    not_theirs = RankedResearcher(bo, 0.8, (ids["drones"],), (ids["grant"],))
    empty = RankedResearcher(ada, 0.7, (), ())
    last = RankedResearcher(bo, 0.6, (ids["water"],), ())
    matches = [mixed, not_theirs, empty, last]
    explained, without_reason = with_reasons(db, [(item.researcher_id, item) for item in matches])
    assert [match for match, _ in explained] == [mixed, last]
    assert [paper["id"] for paper in explained[0][1]["papers"]] == [ids["drones"]]
    assert without_reason == 2
