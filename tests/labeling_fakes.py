"""Made-up people for tests. None of them are real."""

from labeling.records import Outside, Researcher, Work


def fake_researcher(name: str) -> Researcher:
    return Researcher(
        name=name,
        department="Fake Department",
        profile_url="https://example.test/people/fake",
        source_url="https://example.test/people",
        fetched_at="2026-01-01",
    )


def fake_openalex(outside_id: str, name: str) -> Outside:
    return Outside(
        system="openalex",
        outside_id=outside_id,
        name=name,
        evidence={
            "other_names": ["Fake Other Name"],
            "orcid": None,
            "works_count": 3,
            "topics": ["Fake Topic"],
            "schools": [{"name": "Fake University", "years": [2019, 2021]}],
        },
        source_url=f"https://example.test/{outside_id}",
        fetched_at="2026-01-01",
        works=(Work("A FAKE Paper", 2020, "https://example.test/paper"),),
    )


def fake_nsf(outside_id: str, name: str) -> Outside:
    return Outside(
        system="nsf",
        outside_id=outside_id,
        name=name,
        evidence={
            "role": "lead",
            "award_title": "A FAKE Grant",
            "school": "Fake University",
            "starts_on": "2020-01-01",
            "ends_on": "2022-12-31",
            "investigators": [name, "Another Fake"],
            "nsf_person_id": None,
        },
        source_url=f"https://example.test/{outside_id}",
        fetched_at="2026-01-01",
    )
