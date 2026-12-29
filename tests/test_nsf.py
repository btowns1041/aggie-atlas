"""Loading NSF grants. Every person, award and answer here is FAKE."""

import io
import json
import urllib.request
from datetime import UTC, date, datetime
from urllib.parse import parse_qs, urlparse

import pytest

from loaders import nsf
from loaders.fetch import FetchError
from loaders.sources import save_source

PHONE = "3365550100"


def fake_award(number, lead="Fake Leader", co_leads=(), **changes):
    """An award shaped like NSF's, with the personal details NSF also sends."""
    return {
        "id": str(number),
        "title": f"FAKE award {number}",
        "abstractText": "FAKE abstract",
        "startDate": "10/01/2019",
        "expDate": "09/30/2022",
        "awardeeName": "FAKE School",
        "pdPIName": lead,
        "piId": "999",
        "coPDPI": [f"{name} someone@fake.edu" for name in co_leads],
        "piEmail": "lead@fake.edu",
        "poEmail": "officer@fake.gov",
        "poPhone": PHONE,
        "awardeePhone": PHONE,
        **changes,
    }


class FakeNsf:
    """Answers like the NSF API and records each question."""

    def __init__(self):
        self.awards = []
        self.total = None  # set to claim a different total
        self.answer = None  # set to send this instead
        self.ignores_offset = False
        self.questions = []

    def __call__(self, request, timeout):
        question = {k: v[0] for k, v in parse_qs(urlparse(request.full_url).query).items()}
        self.questions.append(question)
        start = 0 if self.ignores_offset else int(question["offset"])
        total = len(self.awards) if self.total is None else self.total
        answer = self.answer or {
            "response": {
                "metadata": {"offset": start, "rpp": 100, "totalCount": total},
                "award": self.awards[start : start + int(question["rpp"])],
            }
        }
        return io.BytesIO(json.dumps(answer).encode())


@pytest.fixture
def api(monkeypatch, tmp_path):
    fake = FakeNsf()
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    monkeypatch.setattr(nsf, "PAUSE_SECONDS", 0)
    return fake


def add_researcher(conn, name="Fake Garcia"):
    source_id = save_source(conn, "https://example.com/fake", "FAKE", datetime.now(UTC))
    return conn.execute(
        "INSERT INTO researchers (name, department, source_id) VALUES (%s, 'FAKE', %s)"
        " RETURNING id",
        (name, source_id),
    ).fetchone()[0]


def decide(conn, award_number, status):
    conn.execute(
        "UPDATE name_matches SET status = %s, decided_at = now() WHERE outside_id = %s",
        (status, str(award_number)),
    )


def rows(conn, table):
    return conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()


# Getting the awards


def test_asks_for_every_page_with_the_right_school_name(api):
    api.awards = [fake_award(n) for n in range(250)]
    assert [a["id"] for a in nsf.fetch_school_awards()] == [str(n) for n in range(250)]
    assert [q["offset"] for q in api.questions] == ["0", "100", "200"]
    assert {q["awardeeName"] for q in api.questions} == {
        '"North Carolina Agricultural & Technical State University"'
    }
    nsf.fetch_school_awards()
    assert len(api.questions) == 3  # read from the copies
    nsf.fetch_school_awards(refresh=True)
    assert len(api.questions) == 6


def test_pauses_only_between_live_requests(api, monkeypatch):
    pauses = []
    monkeypatch.setattr(nsf.time, "sleep", pauses.append)
    api.awards = [fake_award(n) for n in range(250)]
    nsf.fetch_school_awards()
    assert len(pauses) == 2
    nsf.fetch_school_awards()
    assert len(pauses) == 2


def test_warns_when_the_count_does_not_match(api):
    api.awards = [fake_award(1), fake_award(2)]
    api.total = 3
    with pytest.warns(UserWarning, match="3 awards .* but 2 were collected"):
        assert len(nsf.fetch_school_awards()) == 2


def test_stops_when_every_page_is_the_same(api):
    api.awards = [fake_award(n) for n in range(100)]
    api.total = 100_000
    api.ignores_offset = True
    with pytest.warns(UserWarning, match="100 were collected"):
        assert len(nsf.fetch_school_awards()) == 100
    assert len(api.questions) == 2


@pytest.mark.parametrize(
    "answer",
    [
        {"unexpected": 1},
        {"response": {"metadata": {"totalCount": 5}}},
        {"response": {"award": []}},
        {"response": {"metadata": {"totalCount": 0}, "award": []}},
        {"response": {"serviceNotification": [{"notificationMessage": "FAKE error"}]}},
    ],
)
def test_a_strange_answer_is_an_error_and_is_not_saved(api, tmp_path, answer):
    api.answer = answer
    with pytest.raises(FetchError):
        nsf.fetch_school_awards()
    assert not list(tmp_path.rglob("*.json"))


def test_no_email_or_phone_is_saved(api, db, tmp_path):
    api.awards = [fake_award(1, co_leads=["Fake Garcia"], coPDPI=["Fake Garcia broken@"])]
    api.awards.append(fake_award(2, co_leads=["Fake Garcia"]))
    nsf.find_candidates(db, add_researcher(db))
    decide(db, 2, "confirmed")
    nsf.load_grants(db)
    files = list(tmp_path.rglob("*.json"))
    assert len(files) == 1
    saved = json.loads(files[0].read_text())["data"]["response"]["award"]
    assert set(saved[0]) == {*nsf.KEPT_FIELDS, "coPDPI"}
    everything = json.dumps(saved) + "".join(
        str(rows(db, table)) for table in ("name_matches", "grants", "researcher_grants", "sources")
    )
    assert "Fake Garcia" in everything
    assert "@" not in everything
    assert PHONE not in everything


def test_an_old_award_without_title_or_people_is_kept_but_suggested_to_nobody(api, db):
    api.awards = [fake_award("66Y1979", None, title="")]
    assert [award["id"] for award in nsf.fetch_school_awards()] == ["66Y1979"]
    assert nsf.find_candidates(db, add_researcher(db)) == 0


def test_dates():
    assert nsf.parse_date("10/01/2019") == date(2019, 10, 1)
    assert nsf.parse_date(None) is None
    assert nsf.parse_date("") is None
    with pytest.raises(ValueError, match="13/45/2019"):
        nsf.parse_date("13/45/2019")


# Suggesting matches


def test_a_candidate_is_only_a_suggestion(api, db):
    api.awards = [
        fake_award(1, "Other GARCÍA", ["Fake Helper"]),
        fake_award(2, "Garcia Someone"),
    ]
    person = add_researcher(db)
    assert nsf.find_candidates(db, person) == 1
    found = db.execute(
        "SELECT outside_system, outside_id, outside_name, status, score, decided_at, evidence, url"
        " FROM name_matches m JOIN sources s ON s.id = m.source_id"
    ).fetchall()
    assert found == [
        (
            "nsf", "1", "Other GARCÍA", "suggested", None, None,
            {
                "role": "lead",
                "award_title": "FAKE award 1",
                "school": "FAKE School",
                "starts_on": "2019-10-01",
                "ends_on": "2022-09-30",
                "investigators": ["Other GARCÍA", "Fake Helper"],
                "nsf_person_id": "999",
            },
            "https://www.nsf.gov/awardsearch/showAward?AWD_ID=1",
        )
    ]


@pytest.mark.parametrize(
    ("ours", "theirs"),
    [
        ("Fake Garcia, Jr.", "F. Garcia"),
        ("Fake Garcia III", "F. Garcia"),
        ("Fake Garcia, Ph.D.", "F. Garcia"),
        ("Fake Garcia", "F. Garcia Jr."),
        ("Garcia, Fake", "F. Garcia"),
    ],
)
def test_endings_and_name_order_do_not_hide_an_award(api, db, ours, theirs):
    api.awards = [fake_award(1, theirs), fake_award(2, "Other Person, Jr.")]
    nsf.find_candidates(db, add_researcher(db, ours))
    assert db.execute("SELECT outside_id, outside_name FROM name_matches").fetchall() == [
        ("1", theirs)
    ]


def test_two_people_with_the_same_last_name_make_one_row(api, db):
    api.awards = [
        fake_award(1, "Lead Garcia", ["Second Garcia"]),
        fake_award(2, "Fake Leader", ["First Garcia", "Second Garcia"], startDate=None),
    ]
    assert nsf.find_candidates(db, add_researcher(db)) == 2
    found = db.execute("SELECT outside_name, evidence FROM name_matches ORDER BY id").fetchall()
    assert [(name, e["role"], e["nsf_person_id"]) for name, e in found] == [
        ("Lead Garcia", "lead", "999"),
        ("First Garcia", "co-lead", None),
    ]
    assert found[1][1]["investigators"] == ["Fake Leader", "First Garcia", "Second Garcia"]
    assert found[1][1]["starts_on"] is None


def test_running_again_keeps_a_persons_decision(api, db):
    api.awards = [fake_award(1, "Fake Garcia")]
    person = add_researcher(db)
    nsf.find_candidates(db, person)
    decide(db, 1, "rejected")
    db.execute("UPDATE name_matches SET score = 0.5")
    read = "SELECT status, score, decided_at FROM name_matches"
    before = db.execute(read).fetchall()

    api.awards = [fake_award(1, "F. Garcia", title="FAKE new title")]
    nsf.find_candidates(db, person, refresh=True)
    assert db.execute(read).fetchall() == before
    assert db.execute(
        "SELECT outside_name, evidence->>'award_title' FROM name_matches"
    ).fetchall() == [("F. Garcia", "FAKE new title")]


@pytest.mark.xfail(strict=True, reason="the row switches to another person on the award")
def test_running_again_keeps_the_person_a_row_is_about(api, db):
    # A label and its pair ID belong to this name, so it must not change.
    api.awards = [fake_award(1, "Fake Leader", ["Second Garcia"])]
    person = add_researcher(db)
    nsf.find_candidates(db, person)
    api.awards = [fake_award(1, "Fake Leader", ["First Garcia, Jr.", "Second Garcia"])]
    nsf.find_candidates(db, person, refresh=True)
    assert db.execute("SELECT outside_name FROM name_matches").fetchall() == [("Second Garcia",)]


# Loading grants


def test_only_confirmed_matches_become_grants(api, db):
    api.awards = [
        fake_award(1, "Fake Garcia"),
        fake_award(2, "Fake Garcia"),
        fake_award(3, "Fake Leader", ["Fake Garcia"]),
    ]
    person = add_researcher(db)
    nsf.find_candidates(db, person)
    assert nsf.load_grants(db) == 0
    decide(db, 2, "rejected")
    decide(db, 3, "confirmed")

    assert nsf.load_grants(db, person) == 1
    assert db.execute(
        "SELECT award_number, title, abstract, funder, starts_on, ends_on, url"
        " FROM grants g JOIN sources s ON s.id = g.source_id"
    ).fetchall() == [
        (
            "3", "FAKE award 3", "FAKE abstract", "NSF", date(2019, 10, 1), date(2022, 9, 30),
            "https://www.nsf.gov/awardsearch/showAward?AWD_ID=3",
        )
    ]
    assert db.execute(
        "SELECT l.researcher_id, l.role, m.outside_id FROM researcher_grants l"
        " JOIN name_matches m ON m.id = l.name_match_id"
    ).fetchall() == [(person, "co-lead", "3")]


def test_running_twice_changes_nothing(api, db):
    api.awards = [fake_award(1, "Fake Garcia"), fake_award(2, "Fake Garcia")]
    person = add_researcher(db)
    tables = ("sources", "name_matches", "grants", "researcher_grants")
    nsf.find_candidates(db, person)
    decide(db, 1, "confirmed")
    nsf.load_grants(db)
    before = [rows(db, table) for table in tables]
    nsf.find_candidates(db, person)
    nsf.load_grants(db)
    assert [rows(db, table) for table in tables] == before


def test_one_researcher_does_not_load_another(api, db):
    api.awards = [fake_award(1, "Fake Garcia")]
    first, second = add_researcher(db), add_researcher(db, "Another Garcia")
    nsf.find_candidates(db, first)
    decide(db, 1, "confirmed")
    assert nsf.load_grants(db, second) == 0
    assert rows(db, "grants") == []


def test_says_when_a_confirmed_award_is_missing(api, db):
    api.awards = [fake_award(1, "Fake Garcia"), fake_award(2, "Fake Garcia")]
    nsf.find_candidates(db, add_researcher(db))
    decide(db, 1, "confirmed")
    decide(db, 2, "confirmed")
    api.awards = [fake_award(2, "Fake Garcia")]
    with pytest.warns(UserWarning, match="Confirmed award 1 is not in"):
        assert nsf.load_grants(db, refresh=True) == 1


# The command line


def test_commands_for_everyone(api, saved_db, capsys):
    api.awards = [fake_award(1, "Fake Garcia")]
    first, second = add_researcher(saved_db), add_researcher(saved_db, "Fake Nobody")
    nsf.main(["candidates", "--refresh"])
    output = capsys.readouterr().out
    assert f"Fake Garcia (id {first}): 1 NSF awards" in output
    assert f"Fake Nobody (id {second}): 0 NSF awards" in output
    assert ".venv/bin/python -m loaders.review list" in output
    assert len(api.questions) == 1  # refreshed once, not once for each person

    decide(saved_db, 1, "confirmed")
    nsf.main(["grants", "--researcher", str(first)])
    assert "1 confirmed NSF grants loaded" in capsys.readouterr().out
    assert len(rows(saved_db, "researcher_grants")) == 1


@pytest.mark.parametrize("command", ["candidates", "grants"])
def test_an_unknown_researcher_stops_with_a_message(api, saved_db, command):
    with pytest.raises(SystemExit, match="no researcher with id 77"):
        nsf.main([command, "--researcher", "77"])


def test_an_nsf_error_stops_with_a_message(api, saved_db):
    add_researcher(saved_db)
    api.answer = {"unexpected": 1}
    with pytest.raises(SystemExit, match="NSF sent an answer without") as caught:
        nsf.main(["candidates"])
    assert "\n" not in str(caught.value)
    assert rows(saved_db, "name_matches") == []
