"""Reading names. Every name here is FAKE."""

import pytest

from loaders.names import read_name


@pytest.mark.parametrize(
    "name",
    [
        "Fake Person",
        "Fake Q. Person",
        "  fake   person ",
        "Person, Fake",
        "Person, Fake Q.",
        # Each kind of ending, with and without a comma
        "Fake Person Jr.",
        "Fake Person, Jr.",
        "Fake Person,Jr",
        "FAKE PERSON SR",
        "Fake Person II",
        "Fake Person, III",
        "Fake Person IV",
        "Fake Person PhD",
        "Fake Person Ph.D.",
        "Fake Person, Ph. D.",
        "Fake Person, M.D.",
        "Fake Person, P.E.",
        # Several endings, and endings in the middle
        "Fake Person Jr., Ph.D., P.E.",
        "Fake Person III PhD",
        "Fake Person, Jr. Ph.D.",
        "Person, Fake, Jr.",
        "Person Jr., Fake",
        "Person, Jr., Fake",
    ],
)
def test_endings_and_order_do_not_change_the_name(name):
    first, last = read_name(name)
    assert (first.casefold(), last.casefold()) == ("fake", "person")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        # Kept as written, because callers need different things
        ("Zoë O'Fake-Pérson", ("Zoë", "O'Fake-Pérson")),
        ("Zoe\u0308 Fa\u0301ke", ("Zoe\u0308", "Fa\u0301ke")),
        ("Fake van der Person", ("Fake", "Person")),
        ("van der Person, Fake", ("Fake", "Person")),
        ("Z.P.Person", ("Z", "Person")),
        # Not endings
        ("Person, Md Fake", ("Md", "Person")),
        ("Fake Jrson", ("Fake", "Jrson")),
        ("Jr", ("Jr", "Jr")),
        ("Fake", ("Fake", "Fake")),
        ("", ("", "")),
        (" |, -", ("", "")),
    ],
)
def test_the_name_is_kept_as_written(name, expected):
    assert read_name(name) == expected
