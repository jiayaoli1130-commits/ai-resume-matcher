from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel as PydanticBaseModel
from pydantic import (
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    StrictStr,
    model_validator,
)


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class ProbabilityScoreBand(BaseModel):
    min_score: StrictInt = Field(ge=0, le=100)
    max_score: StrictInt = Field(ge=0, le=100)
    probability_min: StrictInt = Field(ge=0, le=100)
    probability_max: StrictInt = Field(ge=0, le=100)

    @model_validator(mode="after")
    def validate_ranges(self) -> ProbabilityScoreBand:
        if self.min_score > self.max_score:
            raise ValueError("min_score must be less than or equal to max_score")
        if self.probability_min > self.probability_max:
            raise ValueError(
                "probability_min must be less than or equal to probability_max"
            )
        return self


class CompetitionAdjustmentRule(BaseModel):
    min_competition_score: StrictInt = Field(ge=0, le=100)
    probability_shift: StrictInt = Field(le=0)
    label: StrictStr = Field(min_length=1)


class UserHistoricalApplicationStats(BaseModel):
    application_count: StrictInt = Field(ge=0)
    interview_count: StrictInt = Field(ge=0)

    @model_validator(mode="after")
    def validate_counts(self) -> UserHistoricalApplicationStats:
        if self.interview_count > self.application_count:
            raise ValueError(
                "interview_count must be less than or equal to application_count"
            )
        return self

    @property
    def interview_rate(self) -> float:
        if self.application_count == 0:
            return 0.0
        return self.interview_count / self.application_count


class ProbabilityEstimatorConfig(BaseModel):
    score_bands: tuple[ProbabilityScoreBand, ...] = Field(
        default_factory=lambda: DEFAULT_SCORE_BANDS
    )
    competition_adjustments: tuple[CompetitionAdjustmentRule, ...] = Field(
        default_factory=lambda: DEFAULT_COMPETITION_ADJUSTMENTS
    )
    strong_history_min_applications: StrictInt = Field(default=5, ge=1)
    strong_history_interview_rate: StrictFloat = Field(default=0.3, ge=0, le=1)
    strong_history_probability_boost: StrictInt = Field(default=3, ge=0)
    high_confidence_min_applications: StrictInt = Field(default=10, ge=1)
    probability_floor: StrictInt = Field(default=1, ge=0, le=100)
    probability_ceiling: StrictInt = Field(default=95, ge=0, le=100)

    @model_validator(mode="after")
    def validate_config(self) -> ProbabilityEstimatorConfig:
        if not self.score_bands:
            raise ValueError("score_bands must not be empty")
        if self.probability_floor > self.probability_ceiling:
            raise ValueError(
                "probability_floor must be less than or equal to probability_ceiling"
            )
        return self


class InterviewProbabilityEstimate(BaseModel):
    probability_min: StrictInt = Field(ge=0, le=100)
    probability_max: StrictInt = Field(ge=0, le=100)
    confidence: Literal["low", "medium", "high"]
    explanation: StrictStr = Field(min_length=1)

    @model_validator(mode="after")
    def validate_probability_range(self) -> InterviewProbabilityEstimate:
        if self.probability_min > self.probability_max:
            raise ValueError(
                "probability_min must be less than or equal to probability_max"
            )
        return self


DEFAULT_SCORE_BANDS = (
    ProbabilityScoreBand(
        min_score=85,
        max_score=100,
        probability_min=35,
        probability_max=55,
    ),
    ProbabilityScoreBand(
        min_score=75,
        max_score=84,
        probability_min=25,
        probability_max=40,
    ),
    ProbabilityScoreBand(
        min_score=65,
        max_score=74,
        probability_min=15,
        probability_max=30,
    ),
    ProbabilityScoreBand(
        min_score=50,
        max_score=64,
        probability_min=8,
        probability_max=18,
    ),
    ProbabilityScoreBand(
        min_score=0,
        max_score=49,
        probability_min=1,
        probability_max=8,
    ),
)

DEFAULT_COMPETITION_ADJUSTMENTS = (
    CompetitionAdjustmentRule(
        min_competition_score=85,
        probability_shift=-7,
        label="very high competition",
    ),
    CompetitionAdjustmentRule(
        min_competition_score=70,
        probability_shift=-4,
        label="high competition",
    ),
)

ESTIMATE_DISCLAIMER = "Estimate only, not a guarantee."


def estimate_interview_probability(
    *,
    overall_score: int,
    competition_score: int,
    seniority: str | None = None,
    user_application_stats: (
        UserHistoricalApplicationStats | Mapping[str, Any] | None
    ) = None,
    config: ProbabilityEstimatorConfig | None = None,
) -> InterviewProbabilityEstimate:
    estimator_config = config or ProbabilityEstimatorConfig()
    _validate_percent_score("overall_score", overall_score)
    _validate_percent_score("competition_score", competition_score)

    score_band = _find_score_band(overall_score, estimator_config.score_bands)
    probability_min = score_band.probability_min
    probability_max = score_band.probability_max
    explanation_parts = [
        ESTIMATE_DISCLAIMER,
        (
            f"Overall score {overall_score} maps to the base interview probability "
            f"range {probability_min}-{probability_max}%."
        ),
    ]

    competition_rule = _find_competition_adjustment(
        competition_score, estimator_config.competition_adjustments
    )
    if competition_rule is not None:
        probability_min += competition_rule.probability_shift
        probability_max += competition_rule.probability_shift
        explanation_parts.append(
            f"Competition score {competition_score} is {competition_rule.label}, "
            "so the range is shifted down by "
            f"{abs(competition_rule.probability_shift)} points."
        )
    else:
        explanation_parts.append(
            f"Competition score {competition_score} does not trigger a downward "
            "adjustment."
        )

    parsed_stats = _parse_application_stats(user_application_stats)
    if _has_strong_history(parsed_stats, estimator_config):
        probability_min += estimator_config.strong_history_probability_boost
        probability_max += estimator_config.strong_history_probability_boost
        assert parsed_stats is not None
        explanation_parts.append(
            "User history shows a strong interview rate "
            f"({parsed_stats.interview_rate:.0%}), so the range is boosted by "
            f"{estimator_config.strong_history_probability_boost} points."
        )
    elif parsed_stats is None:
        explanation_parts.append("No user application history was provided.")
    else:
        explanation_parts.append(
            "User history does not meet the configured threshold for an upward "
            "adjustment."
        )

    probability_min, probability_max = _clamp_probability_range(
        probability_min,
        probability_max,
        floor=estimator_config.probability_floor,
        ceiling=estimator_config.probability_ceiling,
    )
    confidence = _estimate_confidence(
        seniority=seniority,
        user_application_stats=parsed_stats,
        config=estimator_config,
    )
    seniority_label = seniority.strip() if seniority is not None else ""
    if seniority_label:
        explanation_parts.append(
            f"Seniority '{seniority_label}' is included in the confidence assessment."
        )
    else:
        explanation_parts.append("Seniority is missing, reducing confidence.")

    return InterviewProbabilityEstimate(
        probability_min=probability_min,
        probability_max=probability_max,
        confidence=confidence,
        explanation=" ".join(explanation_parts),
    )


def _find_score_band(
    overall_score: int, score_bands: tuple[ProbabilityScoreBand, ...]
) -> ProbabilityScoreBand:
    for score_band in score_bands:
        if score_band.min_score <= overall_score <= score_band.max_score:
            return score_band
    raise ValueError(f"overall_score {overall_score} is not covered by score_bands")


def _find_competition_adjustment(
    competition_score: int,
    competition_adjustments: tuple[CompetitionAdjustmentRule, ...],
) -> CompetitionAdjustmentRule | None:
    matching_rules = [
        rule
        for rule in competition_adjustments
        if competition_score >= rule.min_competition_score
    ]
    if not matching_rules:
        return None
    return max(matching_rules, key=lambda rule: rule.min_competition_score)


def _parse_application_stats(
    user_application_stats: UserHistoricalApplicationStats | Mapping[str, Any] | None,
) -> UserHistoricalApplicationStats | None:
    if user_application_stats is None:
        return None
    if isinstance(user_application_stats, UserHistoricalApplicationStats):
        return user_application_stats
    return UserHistoricalApplicationStats.model_validate(user_application_stats)


def _has_strong_history(
    user_application_stats: UserHistoricalApplicationStats | None,
    config: ProbabilityEstimatorConfig,
) -> bool:
    if user_application_stats is None:
        return False
    return (
        user_application_stats.application_count
        >= config.strong_history_min_applications
        and user_application_stats.interview_rate
        >= config.strong_history_interview_rate
    )


def _estimate_confidence(
    *,
    seniority: str | None,
    user_application_stats: UserHistoricalApplicationStats | None,
    config: ProbabilityEstimatorConfig,
) -> Literal["low", "medium", "high"]:
    has_seniority = bool(seniority and seniority.strip())
    has_history = (
        user_application_stats is not None
        and user_application_stats.application_count
        >= config.high_confidence_min_applications
    )
    if has_seniority and has_history:
        return "high"
    if has_seniority or user_application_stats is not None:
        return "medium"
    return "low"


def _clamp_probability_range(
    probability_min: int,
    probability_max: int,
    *,
    floor: int,
    ceiling: int,
) -> tuple[int, int]:
    clamped_min = _clamp_int(probability_min, floor, ceiling)
    clamped_max = _clamp_int(probability_max, floor, ceiling)
    if clamped_max < clamped_min:
        clamped_max = clamped_min
    return clamped_min, clamped_max


def _validate_percent_score(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer between 0 and 100")
    if value < 0 or value > 100:
        raise ValueError(f"{name} must be an integer between 0 and 100")


def _clamp_int(value: int, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, value))


__all__ = [
    "CompetitionAdjustmentRule",
    "InterviewProbabilityEstimate",
    "ProbabilityEstimatorConfig",
    "ProbabilityScoreBand",
    "UserHistoricalApplicationStats",
    "estimate_interview_probability",
]
