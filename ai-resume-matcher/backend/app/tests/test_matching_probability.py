from __future__ import annotations

import pytest

from app.services.matching.probability import (
    CompetitionAdjustmentRule,
    InterviewProbabilityEstimate,
    ProbabilityEstimatorConfig,
    ProbabilityScoreBand,
    UserHistoricalApplicationStats,
    estimate_interview_probability,
)


@pytest.mark.parametrize(
    ("overall_score", "expected_range"),
    [
        (85, (35, 55)),
        (84, (25, 40)),
        (74, (15, 30)),
        (64, (8, 18)),
        (49, (1, 8)),
    ],
)
def test_estimate_uses_default_score_bands(
    overall_score: int, expected_range: tuple[int, int]
) -> None:
    result = estimate_interview_probability(
        overall_score=overall_score,
        competition_score=40,
        seniority="Mid-level",
    )

    assert isinstance(result, InterviewProbabilityEstimate)
    assert (result.probability_min, result.probability_max) == expected_range
    assert result.confidence == "medium"
    assert "Estimate only, not a guarantee" in result.explanation


def test_estimate_adjusts_down_for_high_competition() -> None:
    result = estimate_interview_probability(
        overall_score=86,
        competition_score=90,
        seniority="Senior",
    )

    assert (result.probability_min, result.probability_max) == (28, 48)
    assert "shifted down by 7 points" in result.explanation


def test_estimate_boosts_slightly_for_strong_history() -> None:
    result = estimate_interview_probability(
        overall_score=76,
        competition_score=60,
        seniority="Senior",
        user_application_stats=UserHistoricalApplicationStats(
            application_count=12,
            interview_count=5,
        ),
    )

    assert (result.probability_min, result.probability_max) == (28, 43)
    assert result.confidence == "high"
    assert "strong interview rate" in result.explanation


def test_estimate_has_low_confidence_without_seniority_or_history() -> None:
    result = estimate_interview_probability(
        overall_score=66,
        competition_score=30,
    )

    assert result.confidence == "low"
    assert "Seniority is missing" in result.explanation


def test_estimate_accepts_configurable_rules() -> None:
    config = ProbabilityEstimatorConfig(
        score_bands=(
            ProbabilityScoreBand(
                min_score=0,
                max_score=100,
                probability_min=10,
                probability_max=20,
            ),
        ),
        competition_adjustments=(
            CompetitionAdjustmentRule(
                min_competition_score=50,
                probability_shift=-2,
                label="custom high competition",
            ),
        ),
        strong_history_min_applications=2,
        strong_history_interview_rate=0.5,
        strong_history_probability_boost=5,
    )

    result = estimate_interview_probability(
        overall_score=55,
        competition_score=50,
        seniority="Junior",
        user_application_stats={"application_count": 2, "interview_count": 1},
        config=config,
    )

    assert (result.probability_min, result.probability_max) == (13, 23)
    assert "custom high competition" in result.explanation


def test_estimate_rejects_scores_outside_zero_to_one_hundred() -> None:
    with pytest.raises(ValueError, match="overall_score"):
        estimate_interview_probability(overall_score=101, competition_score=20)

    with pytest.raises(ValueError, match="competition_score"):
        estimate_interview_probability(overall_score=80, competition_score=-1)
