from backend.reasons import build_reason
from tests.fake_research import add_fake_research


def test_reason_keeps_the_order_of_the_search(db):
    ids = add_fake_research(db)
    order = [ids["attack"], ids["drones"]]
    reason = build_reason(db, ids["ada"], order, [ids["grant"]])
    assert [paper["id"] for paper in reason["papers"]] == order
    assert reason["grants"][0]["role"] == "lead"
    assert reason["papers"][0]["source"]["url"].startswith("https://example.com/FAKE/")
    assert reason["papers"][0]["source"]["fetched_at"]


def test_somebody_elses_paper_is_never_a_reason(db):
    ids = add_fake_research(db)
    reason = build_reason(db, ids["ada"], [ids["water"], ids["drones"]], [])
    assert [paper["id"] for paper in reason["papers"]] == [ids["drones"]]
    assert build_reason(db, ids["bo"], [ids["drones"]], [ids["grant"]]) is None
    assert build_reason(db, ids["ada"], [], []) is None
