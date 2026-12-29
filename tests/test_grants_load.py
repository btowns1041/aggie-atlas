"""Loading grants into the table. All grants here are FAKE."""

from datetime import UTC, date, datetime, timedelta

import pytest

from grants import load as module
from grants.client import GrantsGovError
from grants.load import load
from grants.parse import eligibility_summary
from loaders.fetch import Fetched, FetchError

NOW = datetime(2026, 12, 29, 17, 0, tzinfo=UTC)


def fake_hit(number, closes="01/07/2028", title="FAKE grant"):
    return {"id": str(number), "number": f"FAKE-{number}", "title": f"{title} {number}",
            "agency": "FAKE Agency", "agencyCode": "FAKE", "openDate": "10/29/2024",
            "closeDate": closes}


def fake_details(**changes):
    return {"synopsis": {
        "synopsisDesc": "<p>FAKE <b>text</b></p><script>bad()</script>",
        "responseDate": "Jan 07, 2028 12:00:00 AM EST",
        "awardCeiling": "none", "awardFloor": "0",
        "applicantTypes": [{"id": "25", "description": "Others (see text)"}],
        "applicantEligibilityDesc": "<p>FAKE note</p>", **changes}}


@pytest.fixture
def site(monkeypatch):
    """What the FAKE Grants.gov holds: list entries, and details by id."""
    class Site:
        hits = [fake_hit(1), fake_hit(2)]
        details = {}
        fetched_at = NOW

    def get_details(number, now, changed):
        answer = Site.details.get(number, fake_details())
        if isinstance(answer, Exception):
            raise answer
        return Fetched({"data": answer}, "https://example.com", Site.fetched_at, False)

    monkeypatch.setattr(module, "list_open", lambda now, refresh: Site.hits)
    monkeypatch.setattr(module, "get_details", get_details)
    return Site


def rows(db, columns):
    return db.execute(f"SELECT {columns} FROM opportunities ORDER BY grants_gov_id").fetchall()


def test_saves_clean_values_with_their_source(db, site):
    report = load(db, now=NOW)
    assert (report.listed, report.saved, report.problems) == (2, 2, [])
    assert rows(db, "title, description, closes_on, award_floor, award_ceiling")[0] == (
        "FAKE grant 1", "FAKE text", date(2028, 1, 7), None, None)
    source = db.execute("SELECT s.url, s.fetched_at FROM opportunities o"
                        " JOIN sources s ON s.id = o.source_id ORDER BY s.url").fetchone()
    assert source == ("https://www.grants.gov/search-results-detail/1", NOW)


def test_running_twice_updates_instead_of_adding(db, site):
    load(db, now=NOW)
    ids = rows(db, "id")
    site.hits = [fake_hit(1, closes="02/01/2028", title="FAKE new title"), fake_hit(2)]
    site.fetched_at = NOW + timedelta(days=1)
    load(db, now=NOW)
    assert rows(db, "id") == ids
    assert rows(db, "title, closes_on")[0] == ("FAKE new title 1", date(2028, 2, 1))
    assert db.execute("SELECT count(*), max(fetched_at) FROM sources").fetchone() == (
        2, NOW + timedelta(days=1))


def test_a_grant_without_a_deadline(db, site):
    site.hits = [fake_hit(1, closes="")]
    load(db, now=NOW)
    assert rows(db, "closes_on") == [(None,)]


def test_one_bad_grant_is_reported_and_the_rest_are_saved(db, site):
    site.hits = [fake_hit(1, closes="soon"), fake_hit(2), fake_hit(3)]
    site.details = {"3": FetchError("FAKE outage")}
    report = load(db, now=NOW)
    assert report.saved == 1
    assert [p.split(":")[0] for p in report.problems] == ["1", "3"]


def test_stops_after_five_failures_in_a_row(db, site):
    site.hits = [fake_hit(n) for n in range(1, 10)]
    site.details = {str(n): FetchError("FAKE outage") for n in range(1, 10)}
    report = load(db, now=NOW)
    assert len(report.problems) == 6
    assert "Stopped early" in report.problems[-1]


def test_an_unlisted_grant_is_hidden_and_comes_back_if_listed_again(db, site):
    load(db, now=NOW)
    both, site.hits = site.hits, [fake_hit(2)]
    assert load(db, now=NOW).unlisted == 1
    assert rows(db, "grants_gov_id, still_listed") == [("1", False), ("2", True)]
    site.hits = both
    load(db, now=NOW)
    assert rows(db, "still_listed") == [(True,), (True,)]


def test_a_small_try_does_not_hide_grants_it_did_not_load(db, site):
    load(db, now=NOW)
    assert load(db, limit=1, now=NOW).unlisted == 0


def test_a_failed_or_partial_list_hides_nothing(db, site, monkeypatch):
    load(db, now=NOW)
    for error in (FetchError("FAKE outage"), GrantsGovError("Expected 2 grants but got 1")):
        def fails(now, refresh, error=error):
            raise error

        monkeypatch.setattr(module, "list_open", fails)
        with pytest.raises(type(error)):
            load(db, now=NOW)
    assert rows(db, "still_listed") == [(True,), (True,)]


def test_a_grant_whose_details_fail_stays_listed(db, site):
    load(db, now=NOW)
    site.details = {"1": FetchError("FAKE outage")}
    assert load(db, now=NOW).unlisted == 0
    assert rows(db, "still_listed") == [(True,), (True,)]


def test_changed_deadline_means_details_are_out_of_date():
    changed = module._deadline_changed(fake_hit(1))
    assert not changed(fake_details())
    assert changed(fake_details(responseDate="Jan 06, 2028 12:00:00 AM EST"))
    assert module._deadline_changed(fake_hit(1, closes=""))(fake_details())


def test_eligibility_for_a_public_university(db, site):
    public = "Public and State controlled institutions of higher education"
    site.details = {"1": fake_details(applicantTypes=[{"description": public}])}
    load(db, now=NOW)
    first, second = (row[0] for row in rows(db, "eligibility"))
    assert first == f"- {public}\n\nFAKE note"
    assert eligibility_summary(first) == "listed"
    assert eligibility_summary(second) == "check"
    assert eligibility_summary("- Unrestricted (i.e., open to any)") == "unrestricted"
    assert eligibility_summary(None) == "check"
