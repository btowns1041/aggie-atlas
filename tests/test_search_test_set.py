import pytest

from search.test_set import SearchCase, load_test_set, unknown_professors
from tests.fake_research import add_fake_research

HEADER = "interest,good_professors,group\n"


def write(tmp_path, text):
    path = tmp_path / "FAKE.csv"
    path.write_text(HEADER + text, encoding="utf-8")
    return path


def test_the_real_file_has_no_mistakes():
    load_test_set()


def test_rows_are_read(tmp_path):
    path = write(tmp_path, '"FAKE drones, python",FAKE Ada Example; FAKE Bo Sample,practice\n'
                           "FAKE opera,none,final\n")
    assert load_test_set(path) == [
        SearchCase("FAKE drones, python", ("FAKE Ada Example", "FAKE Bo Sample"), "practice"),
        SearchCase("FAKE opera", (), "final"),
    ]


@pytest.mark.parametrize("text, message", [
    ("FAKE drones,,practice\n", "Line 2: no professors"),
    (",FAKE Ada,practice\n", "Line 2: the interest is empty"),
    ("FAKE drones,FAKE Ada,test\n", "Line 2: group"),
    ("FAKE drones, python,FAKE Ada,practice\n", "Line 2: needs 3 columns"),
    ("FAKE drones,FAKE Ada\n", "Line 2: needs 3 columns"),
    ("FAKE drones,FAKE Ada; FAKE Ada,final\n", "Line 2: a professor is listed twice"),
    ("FAKE drones,FAKE Ada,final\nfake DRONES,FAKE Bo,final\n", "Line 3: this interest"),
])
def test_typing_mistakes_name_the_line(tmp_path, text, message):
    with pytest.raises(ValueError, match=message):
        load_test_set(write(tmp_path, text))


def test_misspelled_professors_are_found(db):
    add_fake_research(db)
    cases = [SearchCase("FAKE", ("FAKE Ada Example", "FAKE Ada Exmaple"), "practice")]
    assert unknown_professors(db, cases) == ["FAKE Ada Exmaple"]
