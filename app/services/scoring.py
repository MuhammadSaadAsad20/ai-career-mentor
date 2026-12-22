"""Turns category scores into overall scores. See docs/adr/0001."""

from collections.abc import Mapping, Sequence

CURRENT_RUBRIC_VERSION = 1

# Percentages. Never edit a published version: add a new one, or old scores stop being comparable.
RUBRICS: dict[int, dict[str, int]] = {
    1: {
        "technical_correctness": 35,
        "completeness": 20,
        "relevance": 15,
        "depth": 15,
        "clarity": 15,
    },
}


def score_answer(category_scores: Mapping[str, int], rubric_version: int) -> float:
    weights = RUBRICS[rubric_version]
    # Whole-number arithmetic until the end avoids floating point drift.
    return sum(weight * category_scores[name] for name, weight in weights.items()) / 100


def score_interview(answer_scores: Sequence[float]) -> float:
    """Average over the evaluated questions only. Skipped questions do not count."""
    return round(sum(answer_scores) / len(answer_scores), 2)
