from datetime import date, timedelta

import pytest

from labeling import DEPARTMENT_TEMPLATE
from labeling.import_department import BadFile, import_department, read_professors

HEADER = "name,department,profile_url,source_url,fetched_on\n"
GOOD = (
    "Zed Fakeman,Fake Department,https://example.test/zed,https://example.test/people,2026-01-02\n"
)


@pytest.fixture
def write(tmp_path):
    def _write(text):
        path = tmp_path / "people.csv"
        path.write_text(text, encoding="utf-8")
        return path

    return _write


def test_the_template_has_the_right_columns_and_no_people():
    assert read_professors(DEPARTMENT_TEMPLATE) == []


def test_importing_twice_saves_each_professor_once(db, write):
    rows = GOOD + "Quinn Testley,Fake Department,,https://example.test/people,2026-01-02\n"
    professors = read_professors(write("\ufeff" + HEADER + rows + ",,,,\n"))
    first = import_department(db, professors)
    assert import_department(db, professors) == first

    saved = db.execute(
        "SELECT r.name, r.profile_url, r.takes_undergrads, s.url, s.name"
        " FROM researchers r JOIN sources s ON s.id = r.source_id ORDER BY r.id"
    ).fetchall()
    assert len(saved) == 2
    assert saved[0] == (
        "Zed Fakeman",
        "https://example.test/zed",
        "unknown",
        "https://example.test/people",
        "NC A&T Fake Department faculty page",
    )
    assert saved[1][1] is None


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        (",Fake Department,,https://example.test/people,2026-01-02", "name is empty"),
        ("Zed,Fake Department,,,2026-01-02", "source_url is empty"),
        ("Zed,Fake Department,,example.test,2026-01-02", "source_url must start"),
        ("Zed,Fake Department,javascript:x,https://example.test,2026-01-02", "profile_url must"),
        ("Zed,Fake Department,,https://example.test,1/2/26", "must look like"),
        (
            f"Zed,Fake Department,,https://example.test,{date.today() + timedelta(days=2)}",
            "in the future",
        ),
        ("Zed zed@example.test,Fake Department,,https://example.test,2026-01-02", "emails"),
        ("Zed,Fake Department,https://example.test", "wrong number of columns"),
        (GOOD.strip(), "listed twice"),
    ],
)
def test_a_problem_is_reported_with_its_line(write, row, problem):
    with pytest.raises(BadFile, match=f"line 3: .*{problem}"):
        read_professors(write(HEADER + GOOD + row + "\n"))


def test_extra_columns_are_refused(write):
    with pytest.raises(BadFile, match="first line"):
        read_professors(write(HEADER.strip() + ",email\n"))
