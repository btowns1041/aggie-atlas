from backend.graph import LIMIT, expand
from ontology.loader import load_ontology
from tests.fake_research import add_fake_research

ONTOLOGY = load_ontology()


def test_a_professor_is_linked_to_papers_and_grants(db):
    ids = add_fake_research(db)
    picture = expand(db, ONTOLOGY, "Researcher", ids["ada"])
    assert {node["id"] for node in picture["nodes"]} == {
        f"Researcher:{ids['ada']}", f"Paper:{ids['drones']}", f"Paper:{ids['attack']}",
        f"Grant:{ids['grant']}",
    }
    assert {edge["label"] for edge in picture["edges"]} == {"wrote", "won"}


def test_links_can_be_followed_backwards(db):
    ids = add_fake_research(db)
    picture = expand(db, ONTOLOGY, "Paper", ids["drones"])
    wrote = next(edge for edge in picture["edges"] if edge["type"] == "wrote")
    # The arrow still points from the author to the paper.
    assert wrote["source"] == f"Researcher:{ids['ada']}"
    assert wrote["target"] == f"Paper:{ids['drones']}"


def test_hidden_links_are_counted(db):
    ids = add_fake_research(db, many_papers=78)
    picture = expand(db, ONTOLOGY, "Researcher", ids["ada"])
    wrote = next(count for count in picture["counts"] if count["link"] == "wrote")
    assert (wrote["shown"], wrote["total"]) == (LIMIT, 80)
    assert sum(node["type"] == "Paper" for node in picture["nodes"]) == LIMIT


def test_foreign_key_links_work_both_ways_and_skip_empty_ones(db):
    ids = add_fake_research(db)
    # No link in our ontology uses a foreign key yet, so make one for the test.
    data = ONTOLOGY.model_dump(by_alias=True)
    data["link_types"] = {"confirmed": {
        "label": "backs up", "from": "Source", "to": "Researcher", "cardinality": "one_to_many",
        "foreign_key": {"table": "researchers", "column": "takes_undergrads_source_id"},
    }}
    ontology = type(ONTOLOGY).model_validate(data)
    assert expand(db, ontology, "Researcher", ids["ada"])["edges"] == []
    (link,) = expand(db, ontology, "Researcher", ids["bo"])["edges"]
    source_key = int(link["source"].split(":")[1])
    assert expand(db, ontology, "Source", source_key)["edges"] == [link]


def test_a_missing_object_is_none(db):
    assert expand(db, ONTOLOGY, "Researcher", 999) is None
