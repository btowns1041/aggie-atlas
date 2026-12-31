"""The search by meaning, with a FAKE model. All data is FAKE.

The fake model knows two meanings: flying things and water. So "UAV" is close to
"drones" although they share no letters.
"""

import io
import json
import math

import pytest

from search import index, model, ranking
from search.index import read_vectors, update_index
from search.model import ModelNotReady, similarity
from search.ranking import rank_researchers
from tests.fake_research import add_fake_research

MEANINGS = [("drone", "uav", "extra"), ("water",)]


def fake_embed(texts):
    vectors = []
    for text in texts:
        found = [float(any(word in text.lower() for word in words)) for words in MEANINGS]
        numbers = [*found, 0.0 if any(found) else 1.0]
        length = math.hypot(*numbers)
        vectors.append([number / length for number in numbers])
    return vectors


@pytest.fixture
def fake_model(monkeypatch):
    monkeypatch.setattr(index, "embed", fake_embed)
    monkeypatch.setattr(ranking, "embed", fake_embed)


def test_a_word_that_is_in_no_paper_still_finds_the_right_professor(db, fake_model):
    ids = add_fake_research(db)
    update_index(db)
    [first] = rank_researchers(db, "UAV")
    assert first.researcher_id == ids["ada"]
    assert first.paper_ids == (ids["drones"],)  # the other paper does not fit, so it is not shown
    assert first.grant_ids == (ids["grant"],)


def test_nobody_is_shown_when_nothing_is_close(db, fake_model):
    add_fake_research(db)
    update_index(db)
    assert rank_researchers(db, "opera") == []
    assert rank_researchers(db, "water") == []  # one paper is not enough


def test_only_new_or_changed_text_is_worked_out(db, fake_model):
    ids = add_fake_research(db)
    assert update_index(db) == 4
    assert update_index(db) == 0
    db.execute("UPDATE papers SET title = 'FAKE new title' WHERE id = %s", (ids["water"],))
    assert ("paper", ids["water"]) not in read_vectors(db)  # never the old numbers
    assert update_index(db) == 1
    assert db.execute("SELECT count(*) FROM text_vectors").fetchone() == (4,)


@pytest.mark.parametrize("indexed", [True, False])
def test_it_searches_by_words_when_the_model_is_not_ready(db, monkeypatch, caplog, indexed):
    ids = add_fake_research(db)
    if indexed:
        monkeypatch.setattr(index, "embed", fake_embed)
        update_index(db)

    def off(texts):
        raise ModelNotReady("FAKE: not running")

    monkeypatch.setattr(ranking, "embed", off)
    assert [r.researcher_id for r in rank_researchers(db, "drones")] == [ids["ada"]]
    assert "by words only" in caplog.text


def test_the_model_is_asked_on_this_computer_only(monkeypatch):
    asked = []

    def answer(request, timeout):
        asked.append(request.full_url)
        count = len(json.loads(request.data)["input"])
        return io.BytesIO(json.dumps({"embeddings": [[1.0]] * count}).encode())

    monkeypatch.setattr(model.urllib.request, "urlopen", answer)
    assert len(model.embed(["FAKE"] * (model.AT_ONCE + 1))) == model.AT_ONCE + 1
    assert asked == ["http://localhost:11434/api/embed"] * 2


def test_a_broken_answer_means_the_model_is_not_ready(monkeypatch):
    monkeypatch.setattr(model.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"oops"))
    with pytest.raises(ModelNotReady):
        model.embed(["FAKE"])


def test_similarity():
    assert similarity([1.0, 0.0], [1.0, 0.0]) == 1
    assert similarity([1.0, 0.0], [0.0, 1.0]) == 0
