import pytest
from pydantic import ValidationError

from app.services.levels import determine_level, suggest_difficulty
from app.services.scoring import RUBRICS, score_answer, score_interview
from tests.conftest import assessment


@pytest.mark.parametrize("years,level,difficulty", [
    (0, "Beginner", "Basic"),
    (1, "Beginner", "Basic"),
    (2, "Intermediate", "Medium"),
    (4, "Intermediate", "Medium"),
    (5, "Advanced", "Hard"),
])
def test_experience_maps_to_level_and_difficulty(years, level, difficulty):
    assert determine_level(years) == level
    assert suggest_difficulty(determine_level(years)) == difficulty


@pytest.mark.parametrize("weights", RUBRICS.values())
def test_rubric_weights_add_up_to_100(weights):
    assert sum(weights.values()) == 100


@pytest.mark.parametrize("scores,expected", [
    ((10, 10, 10, 10, 10), 10),
    ((0, 0, 0, 0, 0), 0),
    ((10, 0, 0, 0, 0), 3.5),
    ((0, 10, 0, 0, 0), 2),
    ((8, 6, 10, 4, 8), 7.3),
])
def test_answer_score_uses_the_rubric_weights(scores, expected):
    names = ("technical_correctness", "completeness", "relevance", "depth", "clarity")
    assert score_answer(dict(zip(names, scores)), rubric_version=1) == expected


def test_interview_score_is_the_average_of_its_answers():
    assert score_interview([7.3, 5, 0]) == 4.1


@pytest.mark.parametrize("field,value", [
    ("depth", 11), ("relevance", -1), ("evaluator_certainty", "very"),
])
def test_out_of_range_assessments_are_rejected(field, value):
    with pytest.raises(ValidationError):
        assessment(**{field: value})
