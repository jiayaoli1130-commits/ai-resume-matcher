from __future__ import annotations

from pydantic import BaseModel as PydanticBaseModel
from pydantic import ConfigDict, Field, StrictInt, StrictStr, model_validator


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class InterviewProbabilityRange(BaseModel):
    minimum: StrictInt = Field(ge=0, le=100, examples=[45])
    maximum: StrictInt = Field(ge=0, le=100, examples=[70])

    @model_validator(mode="after")
    def validate_range(self) -> InterviewProbabilityRange:
        if self.minimum > self.maximum:
            raise ValueError("minimum must be less than or equal to maximum")
        return self


class EvidenceItem(BaseModel):
    claim: StrictStr = Field(min_length=1, examples=["Strong backend API fit"])
    source: StrictStr = Field(min_length=1, examples=["resume.work_experience[0]"])
    detail: StrictStr = Field(
        min_length=1,
        examples=["Candidate reports reducing API latency by 35%."],
    )


class ActionPlanItem(BaseModel):
    priority: StrictStr = Field(min_length=1, examples=["high"])
    action: StrictStr = Field(min_length=1, examples=["Add one quantified API bullet"])
    rationale: StrictStr | None = Field(
        default=None, examples=["The JD emphasizes production API ownership."]
    )


class ReportAIOutput(BaseModel):
    overall_score: StrictInt = Field(ge=0, le=100, examples=[82])
    jd_match_score: StrictInt = Field(ge=0, le=100, examples=[86])
    market_fit_score: StrictInt = Field(ge=0, le=100, examples=[78])
    project_strength_score: StrictInt = Field(ge=0, le=100, examples=[80])
    resume_quality_score: StrictInt = Field(ge=0, le=100, examples=[75])
    tech_stack_score: StrictInt = Field(ge=0, le=100, examples=[88])
    competition_score: StrictInt = Field(ge=0, le=100, examples=[70])
    interview_probability_range: InterviewProbabilityRange
    strengths: list[StrictStr] = Field(default_factory=list)
    weaknesses: list[StrictStr] = Field(default_factory=list)
    missing_skills: list[StrictStr] = Field(default_factory=list)
    suggested_resume_bullets: list[StrictStr] = Field(default_factory=list)
    action_plan: list[ActionPlanItem] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    caveats: list[StrictStr] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_required_analysis_lists(self) -> ReportAIOutput:
        required_lists = {
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
            "evidence": self.evidence,
        }
        missing = [name for name, value in required_lists.items() if not value]
        if missing:
            raise ValueError(f"analysis lists must not be empty: {', '.join(missing)}")
        return self

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "overall_score": 82,
                    "jd_match_score": 86,
                    "market_fit_score": 78,
                    "project_strength_score": 80,
                    "resume_quality_score": 75,
                    "tech_stack_score": 88,
                    "competition_score": 70,
                    "interview_probability_range": {
                        "minimum": 45,
                        "maximum": 70,
                    },
                    "strengths": ["Python/FastAPI experience matches core JD needs."],
                    "weaknesses": ["Resume lacks explicit cloud deployment metrics."],
                    "missing_skills": ["Kubernetes"],
                    "suggested_resume_bullets": [
                        "Built FastAPI services handling 2M monthly requests."
                    ],
                    "action_plan": [
                        {
                            "priority": "high",
                            "action": "Add one quantified API reliability bullet.",
                            "rationale": "The JD emphasizes production ownership.",
                        }
                    ],
                    "evidence": [
                        {
                            "claim": "Strong backend API fit",
                            "source": "resume.work_experience[0]",
                            "detail": "Candidate reports reducing API latency by 35%.",
                        }
                    ],
                    "caveats": ["Market fit estimate depends on limited JD detail."],
                }
            ]
        },
    )


__all__ = [
    "ActionPlanItem",
    "EvidenceItem",
    "InterviewProbabilityRange",
    "ReportAIOutput",
]
