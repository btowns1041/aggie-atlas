"""Reading Grants.gov's text. No network and no database."""

from datetime import date, datetime, timezone

import pytest

from grants.deadlines import is_open, today_eastern
from grants.parse import clean_line, html_to_text, parse_amount, parse_date


@pytest.mark.parametrize(
    "text, expected",
    [
        ("01/07/2028", date(2028, 1, 7)),  # the list call
        ("Apr 30, 2027 12:00:00 AM EDT", date(2027, 4, 30)),  # the details call
        ("Jan 13, 2030 12:00:00 AM EST", date(2030, 1, 13)),
        ("", None),
        (None, None),
    ],
)
def test_both_date_formats(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("text", ["2027-04-30", "soon", "13/45/2027"])
def test_an_unknown_date_is_an_error_not_a_guess(text):
    with pytest.raises(ValueError):
        parse_date(text)


@pytest.mark.parametrize(
    "value, expected",
    [("none", None), ("None", None), ("", None), (None, None), ("0", None), (0, None),
     ("500000", 500000), ("1,250,000", 1250000), (75000, 75000)],
)
def test_amounts(value, expected):
    assert parse_amount(value) == expected


def test_an_unknown_amount_is_an_error():
    with pytest.raises(ValueError):
        parse_amount("about a million")


def test_html_becomes_plain_text():
    html = "<p>Two&nbsp;stages:</p><ul><li>Letter</li><li>Proposal &amp; budget</li></ul>"
    assert html_to_text(html) == "Two stages:\n\n- Letter\n\n- Proposal & budget"


def test_scripts_are_dropped_and_a_plain_less_than_survives():
    html = "<p onclick='x()'>if a < b</p><script>alert(1)</script><img src=x onerror=alert(1)>"
    assert html_to_text(html) == "if a < b"


def test_escaped_tags_stay_as_visible_text():
    # Still outside text. The page must show it as text, which test_grants_pages checks.
    assert html_to_text("&lt;script&gt;") == "<script>"


def test_empty_description():
    assert html_to_text(None) == ""


def test_title_codes_become_characters():
    assert clean_line(" FY 2021 &ndash;  FY 2023\n") == "FY 2021 \u2013 FY 2023"


def test_open_through_the_closing_day_then_closed():
    closes = date(2027, 1, 7)
    assert is_open(closes, date(2027, 1, 7))
    assert not is_open(closes, date(2027, 1, 8))
    assert is_open(None, date(2027, 1, 8))


def test_the_day_changes_at_midnight_in_greensboro_not_in_london():
    # 04:59 UTC on Jan 8 is 11:59 PM on Jan 7 in Greensboro.
    assert today_eastern(datetime(2027, 1, 8, 4, 59, tzinfo=timezone.utc)) == date(2027, 1, 7)
    assert today_eastern(datetime(2027, 1, 8, 5, 0, tzinfo=timezone.utc)) == date(2027, 1, 8)
    # In summer Greensboro is one hour closer to UTC.
    assert today_eastern(datetime(2027, 7, 8, 4, 0, tzinfo=timezone.utc)) == date(2027, 7, 8)


def test_a_time_without_a_zone_is_refused():
    with pytest.raises(ValueError):
        today_eastern(datetime(2027, 1, 8))
