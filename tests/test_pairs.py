import pytest

from labeling.pairs import (
    PAIRS_PER_RULE,
    TEST,
    assign_groups,
    last_name_parts,
    make_pair_id,
    make_pairs,
    pick_rule,
    read_pairs,
    write_pairs,
)
from tests.labeling_fakes import fake_nsf, fake_openalex, fake_researcher

LAST_NAMES = [
    "Fakeman",
    "Testley",
    "Mockwell",
    "Sampleton",
    "Dummying",
    "Stubbs",
    "Placeholt",
    "Nonreal",
    "Pretendo",
    "Madeupson",
]
PEOPLE = [fake_researcher(f"Zed {last}") for last in LAST_NAMES]
OUTSIDE = [
    fake_openalex(f"A{number}-{index}", f"{first} {last}")
    for number, last in enumerate(LAST_NAMES)
    for index, first in enumerate(["Z.", "Zed", "Quinn", "Zora", "Ann"] * 3)
]


@pytest.mark.parametrize(
    ("ours", "theirs", "rule"),
    [
        ("Zed Fakeman", "Z. Fakeman", "same_last_same_initial"),
        ("Zed Fakeman", "Fakeman, Zed", "same_last_same_initial"),
        ("Zed Fakeman", "Zed Fakeman, Jr.", "same_last_same_initial"),
        ("Zed Fakeman", "Zed Fakeman Ph.D.", "same_last_same_initial"),
        ("Zed Fákeman", "Z Fakeman-Testley", "same_last_same_initial"),
        ("Zed Fakeman", "Quinn Fakeman", "same_last"),
        ("Zed Fakeman", "Zora Fibbs", "same_initials"),
        ("Zed Fakeman", "Quinn Testley", "random"),
        ("Zed Fakeman", "", "random"),
    ],
)
def test_pick_rule(ours, theirs, rule):
    assert pick_rule(ours, theirs) == rule


def test_initials_joined_by_dots_do_not_damage_the_last_name():
    assert last_name_parts("Z.P.Evansfake") == {"evansfake"}


def test_pair_ids_are_stable_and_different():
    first, second = OUTSIDE[0], OUTSIDE[1]
    # Written out, because labels and the pairs file already use these IDs.
    assert make_pair_id(PEOPLE[0], first) == "5d579029ea838c1d"
    assert make_pair_id(PEOPLE[0], first) != make_pair_id(PEOPLE[0], second)


def test_the_input_order_does_not_matter():
    forward = make_pairs(PEOPLE, OUTSIDE)
    backward = make_pairs(PEOPLE[::-1], OUTSIDE[::-1])
    assert forward == backward


def test_pairs_include_hard_ones_and_respect_the_limits():
    pairs = make_pairs(PEOPLE, OUTSIDE)
    assert {pair.rule for pair in pairs} == set(PAIRS_PER_RULE)
    for person in PEOPLE:
        for rule, limit in PAIRS_PER_RULE.items():
            mine = [p for p in pairs if p.researcher == person and p.rule == rule]
            assert len(mine) <= limit
    assert len({pair.pair_id for pair in pairs}) == len(pairs)


def test_a_fixed_share_of_researchers_is_set_aside():
    groups = assign_groups(PEOPLE)
    assert sum(group == TEST for group in groups.values()) == 3  # 30% of 10


def test_nothing_is_shared_between_the_groups():
    pairs = make_pairs(PEOPLE, OUTSIDE)
    for side in ("researcher", "outside"):
        train = {getattr(p, side).key for p in pairs if p.group == "train"}
        test = {getattr(p, side).key for p in pairs if p.group == "test"}
        assert train and test
        assert not train & test


def test_people_with_the_same_last_name_share_a_group():
    people = PEOPLE + [fake_researcher(f"Quinn {last}") for last in LAST_NAMES]
    groups = assign_groups(people)
    for ours, twin in zip(people[:10], people[10:], strict=True):
        assert groups[ours.key] == groups[twin.key]


def test_adding_people_later_keeps_old_pairs_and_groups():
    before = make_pairs(PEOPLE[:3], OUTSIDE)
    after = make_pairs(PEOPLE, OUTSIDE, existing=before)
    assert after[: len(before)] == before
    groups = {p.researcher.key: p.group for p in before}
    assert all(p.group == groups[p.researcher.key] for p in after if p.researcher.key in groups)
    assert make_pairs(PEOPLE, OUTSIDE, existing=after) == after


def test_pairs_survive_saving(tmp_path):
    pairs = make_pairs(PEOPLE, OUTSIDE)
    path = tmp_path / "pairs.jsonl"
    assert read_pairs(path) == []
    write_pairs(path, pairs)
    assert read_pairs(path) == pairs


def test_pairs_carry_no_score():
    pair = make_pairs(PEOPLE, OUTSIDE)[0]
    assert set(vars(pair)) == {"pair_id", "group", "rule", "researcher", "outside"}


def test_many_nsf_awards_do_not_crowd_out_openalex():
    person = fake_researcher("Zed Fakeman")
    awards = [fake_nsf(str(number), "Zed Fakeman") for number in range(50)]
    authors = [fake_openalex(f"A{number}", "Z. Fakeman") for number in range(2)]
    systems = [pair.outside.system for pair in make_pairs([person], awards + authors)]
    assert systems.count("openalex") == 2
    assert systems.count("nsf") == PAIRS_PER_RULE["same_last_same_initial"] - 2


def test_one_award_gives_each_researcher_only_one_name():
    person = fake_researcher("Zed Fakeman")
    award = [fake_nsf("123", "Zed Fakeman"), fake_nsf("123", "Ann Fakeman")]
    assert [p.outside.name for p in make_pairs([person], award)] == ["Zed Fakeman"]
    saved = {(person.key, "123"): "Ann Fakeman"}
    pairs = make_pairs([person], award, award_names=saved)
    assert [p.outside.name for p in pairs] == ["Ann Fakeman"]


def test_groups_from_saved_labels_win_when_the_pairs_file_is_lost():
    known = {person.key: TEST for person in PEOPLE}
    assert {p.group for p in make_pairs(PEOPLE, OUTSIDE, known_groups=known)} == {TEST}
