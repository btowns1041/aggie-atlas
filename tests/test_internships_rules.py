"""Rules that need no database. Every company here is fake."""

from datetime import date

import pytest

from internships.csv_file import BadFile, read_companies
from internships.topics import sort_typed_topics, suggest_topics
from internships.validate import FIELDS, parse_entry, split_list, url_problem

TODAY = date(2026, 12, 29)
HEADER = ",".join(FIELDS) + "\n"


def raw(**changes):
    values = {
        "name": "FAKE Widgets",
        "majors": "Computer Science; Biology",
        "topics": "Robotics",
        "job_page_url": "https://widgets.example/jobs",
        "source_url": "https://fair.example/list",
        "last_checked_on": "2026-12-01",
    }
    return {**values, **changes}


def test_a_good_entry_is_cleaned():
    entry, problems = parse_entry(raw(name="  FAKE \n Widgets "), TODAY)

    assert problems == []
    assert entry.name == "FAKE Widgets"
    assert entry.majors == ("Computer Science", "Biology")
    assert entry.last_checked_on == date(2026, 12, 1)


def test_split_list_drops_blanks_and_repeats():
    assert split_list(" CS ;; cs; Art ") == ("CS", "Art")


@pytest.mark.parametrize(
    "url",
    [
        "",
        "javascript:alert(1)",
        "data:text/html,hi",
        "ftp://widgets.example/jobs",
        "//widgets.example/jobs",
        "widgets.example/jobs",
        "https://",
        "https://localhost/jobs",
        "https://user:secret@widgets.example",
        "https://widgets.example:port/",
        "https://widgets.example/a b",
        "java\nscript:alert(1)",
        "https://widgets.example\\@other.example",
        "https://widgets.example/\u202egpj",
        "https://[bad",
        "https://widgets.example/" + "a" * 2000,
    ],
)
def test_bad_links_are_refused(url):
    assert url_problem(url)


@pytest.mark.parametrize(
    "url", ["http://widgets.example", "HTTPS://jobs.widgets.example:8443/a?b=c#d"]
)
def test_web_links_are_accepted(url):
    assert url_problem(url) is None


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"name": " "}, "name is missing"),
        ({"name": "A" * 201}, "name is longer"),
        ({"name": "FAKE\u202e"}, "hidden character"),
        ({"job_page_url": "https://www.linkedin.com/company/x"}, "job board"),
        ({"last_checked_on": ""}, "last_checked_on is missing"),
        ({"last_checked_on": "12/29/2026"}, "must look like"),
        ({"last_checked_on": "2026-02-30"}, "not a real date"),
        ({"last_checked_on": "2026-12-30"}, "in the future"),
    ],
)
def test_bad_values_say_what_is_wrong(changes, expected):
    entry, problems = parse_entry(raw(**changes), TODAY)

    assert entry is None
    assert len(problems) == 1
    assert expected in problems[0]


def test_every_problem_is_reported_at_once():
    _, problems = parse_entry({}, TODAY)

    assert len(problems) == 4


def test_csv_keeps_good_rows_and_explains_bad_ones():
    good = "FAKE One,CS,,https://one.example,https://fair.example,2026-12-01\n"
    result = read_companies(
        [
            HEADER,
            good,
            ",,,,,\n",
            "FAKE Two,CS\n",
            good.replace("FAKE One", "fake one"),
            good.replace("CS", "CS, Art"),
        ],
        TODAY,
    )

    assert [(line, entry.name) for line, entry in result.good] == [(2, "FAKE One")]
    assert [(line, problems[0][:16]) for line, _, problems in result.bad] == [
        (4, "too few columns"),
        (5, "same company as "),
        (6, "too many columns"),
    ]


@pytest.mark.parametrize("header", ["", "name,majors\n", HEADER.strip() + ",name\n"])
def test_a_wrong_header_stops_the_import(header):
    with pytest.raises(BadFile):
        read_companies([header], TODAY)


def test_only_exact_topic_names_match():
    matched, unmatched = sort_typed_topics(
        ["ROBOTICS", "robot", "Pottery"], ["Robotics", "Soft Robots"]
    )

    assert matched == ["Robotics"]
    assert unmatched == {"robot": ["Robotics", "Soft Robots"], "Pottery": []}


def test_suggestions_work_in_both_directions_and_skip_tiny_text():
    assert suggest_topics("applied robotics", ["Robotics", "AI"]) == ["Robotics"]
    assert suggest_topics("ai", ["AI in Medicine"]) == []


def test_majors_may_be_left_empty_when_the_job_page_does_not_say():
    found, problems = parse_entry(raw(majors=" ; "), TODAY)
    assert problems == [] and found.majors == ()
