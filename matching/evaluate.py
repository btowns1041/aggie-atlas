"""Measure the name matching score against the labels a person gave.

    python -m matching.evaluate           # training pairs, with every mistake
    python -m matching.evaluate --final   # test pairs. Run once, at the very end

A wrong match is treated as worse than a missed one, because it puts somebody
else's papers on a professor's page. So the cutoff is the one with the best F0.5,
a mix of precision and recall that counts precision more. It is always picked
from the training pairs, never from the test pairs.
"""

import argparse
from collections.abc import Sequence
from dataclasses import dataclass

from db.connection import connect
from labeling.dataset import LabeledPair, load_labeled_pairs
from matching.scoring import score_name_match

BETA = 0.5  # below 1 counts precision more than recall


@dataclass(frozen=True)
class Scored:
    pair: LabeledPair
    score: float


@dataclass(frozen=True)
class Result:
    """Counts at one cutoff. A pair is called a match at the cutoff or above."""

    right: int  # called a match, and is one
    wrong: int  # called a match, but is not
    missed: int  # is a match, but was not called one
    refused: int  # is not a match, and was not called one

    @property
    def precision(self) -> float | None:
        called = self.right + self.wrong
        return self.right / called if called else None

    @property
    def recall(self) -> float | None:
        real = self.right + self.missed
        return self.right / real if real else None

    @property
    def f_score(self) -> float:
        if not self.right:
            return 0.0
        weight = BETA**2
        return (
            (1 + weight)
            * self.right
            / ((1 + weight) * self.right + weight * self.missed + self.wrong)
        )


def score_all(pairs: Sequence[LabeledPair]) -> list[Scored]:
    return [Scored(pair, score_name_match(pair.person, pair.record)) for pair in pairs]


def measure(scored: Sequence[Scored], cutoff: float) -> Result:
    counts = {(called, real): 0 for called in (True, False) for real in (True, False)}
    for item in scored:
        counts[item.score >= cutoff, item.pair.is_same] += 1
    return Result(
        right=counts[True, True],
        wrong=counts[True, False],
        missed=counts[False, True],
        refused=counts[False, False],
    )


def pick_cutoff(training: Sequence[Scored]) -> float:
    """The cutoff with the best F0.5. A tie goes to the stricter one."""
    if len({item.pair.is_same for item in training}) < 2:
        raise ValueError(
            "Label both kinds first: some training pairs that are the same person"
            " and some that are not."
        )
    return max(
        {item.score for item in training},
        key=lambda cutoff: (measure(training, cutoff).f_score, cutoff),
    )


def describe(title: str, result: Result) -> str:
    called, real = result.right + result.wrong, result.right + result.missed
    return (
        f"{title}: precision {_share(result.right, called)}, recall {_share(result.right, real)},"
        f" {called + result.missed + result.refused} pairs"
    )


def _share(part: int, whole: int) -> str:
    return f"{part / whole:.0%} ({part} of {whole})" if whole else "unknown (0 of 0)"


def report(scored: Sequence[Scored], cutoff: float) -> list[str]:
    """All pairs, then each source alone, because NSF pairs are often easier."""
    lines = [describe("All", measure(scored, cutoff))]
    for system in sorted({item.pair.record.system for item in scored}):
        part = [item for item in scored if item.pair.record.system == system]
        lines.append(describe(system, measure(part, cutoff)))
    return lines


def mistakes(scored: Sequence[Scored], cutoff: float) -> list[str]:
    lines = []
    for item in sorted(scored, key=lambda item: -item.score):
        if (item.score >= cutoff) != item.pair.is_same:
            kind = "missed" if item.pair.is_same else "wrong match"
            pair = item.pair
            lines.append(
                f"  {kind}, score {item.score:.2f}: {pair.person.name} and"
                f" {pair.record.name!r} ({pair.record.system}, match {pair.name_match_id})"
            )
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the name matching score.")
    parser.add_argument("--final", action="store_true", help="measure the test pairs, once")
    final = parser.parse_args().final
    with connect() as conn:
        training = score_all(load_labeled_pairs(conn, "train"))
        test = score_all(load_labeled_pairs(conn, "test")) if final else []
    try:
        cutoff = pick_cutoff(training)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    if final and not test:
        parser.exit(1, "No test pairs are labeled yet.\n")

    print(f"Cutoff {cutoff:.2f}, picked from {len(training)} training pairs")
    if final:
        # The mistakes stay hidden, so nobody fixes the code to fit the test.
        print("Test pairs. If the code changes after this, the result no longer counts.")
        print("\n".join(report(test, cutoff)))
        return
    print("Training pairs. These numbers look better than new pairs would.")
    print("\n".join(report(training, cutoff)))
    print("Mistakes:")
    print("\n".join(mistakes(training, cutoff)) or "  none")


if __name__ == "__main__":
    main()
