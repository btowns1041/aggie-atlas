"""The ontology file loads, and mistakes in it are caught."""

import copy

import pytest
import yaml

from ontology.loader import ONTOLOGY_FILE, OntologyError, load_ontology

REAL_CONFIG = yaml.safe_load(ONTOLOGY_FILE.read_text(encoding="utf-8"))


@pytest.fixture
def config():
    """A copy of the real config that a test can safely break."""
    return copy.deepcopy(REAL_CONFIG)


@pytest.fixture
def load(tmp_path):
    def _load(config):
        path = tmp_path / "ontology.yaml"
        path.write_text(yaml.safe_dump(config), encoding="utf-8")
        return load_ontology(path)

    return _load


def test_real_file_loads():
    assert load_ontology().active_objects["Researcher"].table == "researchers"


def test_unknown_object_in_link(config, load):
    config["link_types"]["wrote"]["to"] = "Spaceship"
    with pytest.raises(OntologyError, match="unknown object type 'Spaceship'"):
        load(config)


def test_link_with_two_kinds_of_storage(config, load):
    config["link_types"]["wrote"]["computed"] = "something"
    with pytest.raises(OntologyError, match="exactly one of"):
        load(config)


def test_misspelled_key(config, load):
    config["object_types"]["Paper"]["tabel"] = "papers"
    with pytest.raises(OntologyError, match="tabel"):
        load(config)


def test_unsafe_table_name(config, load):
    config["object_types"]["Paper"]["table"] = "papers; DROP TABLE papers"
    with pytest.raises(OntologyError, match="should match pattern"):
        load(config)


def test_duplicate_key(tmp_path):
    path = tmp_path / "ontology.yaml"
    path.write_text("version: 1\nversion: 1\n", encoding="utf-8")
    with pytest.raises(OntologyError, match="duplicate key 'version'"):
        load_ontology(path)
