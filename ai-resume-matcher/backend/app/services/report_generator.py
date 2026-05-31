from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel as PydanticBaseModel
from pydantic import ConfigDict, Field, StrictStr

from app.schemas.report import ActionPlanItem, EvidenceItem, ReportAIOutput
from app.services.llm.base import LLMClient
from app.services.llm.factory import get_llm_client
from app.services.matching.probability import InterviewProbabilityEstimate
from app.services.matching.scoring import MatchingScoreResult


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class ReportNarrativeAIOutput(BaseModel):
    strengths: list[StrictStr] = Field(default_factory=list)
    weaknesses: list[StrictStr] = Field(default_factory=list)
    suggested_resume_bullets: list[StrictStr] = Field(default_factory=list)
    action_plan: list[ActionPlanItem] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    caveats: list[StrictStr] = Field(default_factory=list)


NARRATIVE_FIELDS = {
    "strengths",
    "weaknesses",
    "suggested_resume_bullets",
    "action_plan",
    "evidence",
    "caveats",
}

PROBABILITY_CAVEAT = "Interview probability is an estimate, not a guarantee."


def generate_final_report(
    *,
    structured_resume: Mapping[str, Any] | PydanticBaseModel,
    structured_job: Mapping[str, Any] | PydanticBaseModel,
    scoring_result: MatchingScoreResult | Mapping[str, Any],
    probability_result: InterviewProbabilityEstimate | Mapping[str, Any],
    market_snapshot: Mapping[str, Any] | PydanticBaseModel | None = None,
    retrieved_experience_chunks: Sequence[Mapping[str, Any] | str] | None = None,
    llm_client: LLMClient | None = None,
) -> dict[str, Any]:
    score = _coerce_score(scoring_result)
    probability = _as_dict(probability_result)
    resume = _as_dict(structured_resume)
    job = _as_dict(structured_job)
    market = _as_dict(market_snapshot) if market_snapshot is not None else None

    narrative = _generate_narrative(
        llm_client or get_llm_client(),
        resume=resume,
        job=job,
        score=score,
        probability=probability,
        market_snapshot=market,
        retrieved_experience_chunks=list(retrieved_experience_chunks or []),
    )

    report = ReportAIOutput(
        overall_score=score.overall_score,
        jd_match_score=score.jd_match_score,
        market_fit_score=score.market_fit_score,
        project_strength_score=score.project_strength_score,
        resume_quality_score=score.resume_quality_score,
        tech_stack_score=score.tech_stack_score,
        competition_score=_competition_score(score),
        interview_probability_range={
            "minimum": _probability_int(probability, "probability_min"),
            "maximum": _probability_int(probability, "probability_max"),
        },
        strengths=_nonempty(
            narrative.strengths,
            _default_strengths(resume, score),
        ),
        weaknesses=_nonempty(
            narrative.weaknesses,
            _default_weaknesses(score),
        ),
        missing_skills=score.missing_skills,
        suggested_resume_bullets=_nonempty(
            narrative.suggested_resume_bullets,
            _default_suggested_bullets(score),
        ),
        action_plan=_nonempty(
            [item.model_dump(mode="json") for item in narrative.action_plan],
            _default_action_plan(score),
        ),
        evidence=_merge_evidence(
            narrative.evidence,
            _default_evidence(score),
        ),
        caveats=_merge_caveats(
            narrative.caveats,
            _warnings(resume),
            _warnings(job),
            [PROBABILITY_CAVEAT, str(probability.get("explanation") or "")],
        ),
    )
    return report.model_dump(mode="json")


def _generate_narrative(
    llm_client: LLMClient,
    *,
    resume: dict[str, Any],
    job: dict[str, Any],
    score: MatchingScoreResult,
    probability: dict[str, Any],
    market_snapshot: dict[str, Any] | None,
    retrieved_experience_chunks: list[Mapping[str, Any] | str],
) -> ReportNarrativeAIOutput:
    response = llm_client.generate_json(
        system_prompt=(
            "You write concise resume-job fit report explanations. "
            "Use the deterministic scoring result as the source of truth. "
            "Do not create, revise, or include numeric scores or probability ranges. "
            "Only write explanations, suggestions, evidence, and caveats."
        ),
        user_prompt=_build_user_prompt(
            resume=resume,
            job=job,
            score=score,
            probability=probability,
            market_snapshot=market_snapshot,
            retrieved_experience_chunks=retrieved_experience_chunks,
        ),
        response_schema=ReportNarrativeAIOutput,
    )
    return ReportNarrativeAIOutput.model_validate(
        {key: value for key, value in response.items() if key in NARRATIVE_FIELDS}
    )


def _build_user_prompt(
    *,
    resume: dict[str, Any],
    job: dict[str, Any],
    score: MatchingScoreResult,
    probability: dict[str, Any],
    market_snapshot: dict[str, Any] | None,
    retrieved_experience_chunks: list[Mapping[str, Any] | str],
) -> str:
    payload = {
        "structured_resume": resume,
        "structured_job": job,
        "scoring_result": score.model_dump(mode="json"),
        "probability_result": probability,
        "market_snapshot": market_snapshot,
        "retrieved_experience_chunks": retrieved_experience_chunks,
        "output_rules": [
            "Mention strengths and weaknesses with evidence.",
            "Suggestions must be actionable resume improvements.",
            "Caveats must state that interview probability is only an estimate.",
            "Do not output numeric scores; they are inserted by code.",
        ],
    }
    return json.dumps(payload, ensure_ascii=True, default=str)


def _coerce_score(
    scoring_result: MatchingScoreResult | Mapping[str, Any],
) -> MatchingScoreResult:
    if isinstance(scoring_result, MatchingScoreResult):
        return scoring_result
    return MatchingScoreResult.model_validate(scoring_result)


def _as_dict(value: Mapping[str, Any] | PydanticBaseModel) -> dict[str, Any]:
    if isinstance(value, PydanticBaseModel):
        return value.model_dump(mode="json")
    return dict(value)


def _competition_score(score: MatchingScoreResult) -> int:
    return min(100, max(0, abs(score.competition_adjustment) * 20))


def _probability_int(probability: Mapping[str, Any], key: str) -> int:
    value = probability.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an integer")
    return value


def _nonempty(values: list[Any], fallback: list[Any]) -> list[Any]:
    return values if values else fallback


def _default_strengths(
    resume: Mapping[str, Any],
    score: MatchingScoreResult,
) -> list[str]:
    strengths = [str(item) for item in resume.get("raw_strengths") or [] if item]
    if score.matched_skills:
        strengths.append("Matched skills: " + ", ".join(score.matched_skills) + ".")
    if score.overall_score >= 70:
        strengths.append("Overall match score is strong.")
    return strengths or ["Resume has evidence relevant to the job."]


def _default_weaknesses(score: MatchingScoreResult) -> list[str]:
    weaknesses = list(score.weak_evidence)
    if score.missing_skills:
        weaknesses.append("Missing skills: " + ", ".join(score.missing_skills) + ".")
    return weaknesses or ["No major weaknesses were detected by the scoring engine."]


def _default_suggested_bullets(score: MatchingScoreResult) -> list[str]:
    return [
        f"Add specific resume evidence for {skill} if you have real experience."
        for skill in score.missing_skills[:5]
    ]


def _default_action_plan(score: MatchingScoreResult) -> list[dict[str, str]]:
    if score.missing_skills:
        return [
            {
                "priority": "high",
                "action": "Address missing must-have and nice-to-have skills.",
                "rationale": "The scoring engine found skill gaps against the JD.",
            }
        ]
    return [
        {
            "priority": "medium",
            "action": "Strengthen quantified evidence in the resume.",
            "rationale": "Clear metrics improve reviewer confidence.",
        }
    ]


def _merge_evidence(
    llm_evidence: list[EvidenceItem],
    deterministic_evidence: list[dict[str, str]],
) -> list[dict[str, str]]:
    merged = [
        item.model_dump(mode="json")
        for item in llm_evidence
        if item.claim and item.source and item.detail
    ]
    merged.extend(deterministic_evidence)
    return _dedupe_evidence(merged)


def _default_evidence(score: MatchingScoreResult) -> list[dict[str, str]]:
    evidence: list[dict[str, str]] = []
    if score.matched_skills:
        evidence.append(
            {
                "claim": "Strength: matched skills",
                "source": "scoring_result.matched_skills",
                "detail": ", ".join(score.matched_skills),
            }
        )
    else:
        evidence.append(
            {
                "claim": "Strength: scoring signal",
                "source": "scoring_result.overall_score",
                "detail": f"Overall score is {score.overall_score}.",
            }
        )
    if score.missing_skills:
        evidence.append(
            {
                "claim": "Weakness: missing skills",
                "source": "scoring_result.missing_skills",
                "detail": ", ".join(score.missing_skills),
            }
        )
    elif score.weak_evidence:
        evidence.append(
            {
                "claim": "Weakness: weak evidence",
                "source": "scoring_result.weak_evidence",
                "detail": score.weak_evidence[0],
            }
        )
    else:
        evidence.append(
            {
                "claim": "Weakness: scoring signal",
                "source": "scoring_result",
                "detail": "No major weaknesses were detected by the scoring engine.",
            }
        )
    for score_name, reasons in score.score_reasons.items():
        if reasons:
            evidence.append(
                {
                    "claim": score_name,
                    "source": "scoring_result.score_reasons",
                    "detail": reasons[0],
                }
            )
    return evidence


def _dedupe_evidence(values: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[tuple[str, str, str]] = set()
    result: list[dict[str, str]] = []
    for item in values:
        key = (item["claim"], item["source"], item["detail"])
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _merge_caveats(*groups: Sequence[str]) -> list[str]:
    caveats: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for item in group:
            caveat = item.strip()
            if not caveat or caveat in seen:
                continue
            seen.add(caveat)
            caveats.append(caveat)
    return caveats


def _warnings(data: Mapping[str, Any]) -> list[str]:
    return [str(item) for item in data.get("warnings") or [] if item]


__all__ = [
    "PROBABILITY_CAVEAT",
    "ReportNarrativeAIOutput",
    "generate_final_report",
]
