"""Brandon fills this in during Phase 3. The names are FAKE."""

import pytest

from name_matching.scoring import OutsideRecord, Person, score_name_match


@pytest.mark.skip(reason="Phase 3: Brandon writes score_name_match")
def test_score_is_between_0_and_1():
    person = Person(name="Fake Person", department="Computer Science")
    record = OutsideRecord(system="openalex", name="Fake Person", evidence={})
    assert 0 <= score_name_match(person, record) <= 1
