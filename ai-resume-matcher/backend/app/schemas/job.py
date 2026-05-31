from __future__ import annotations

from pydantic import (
    BaseModel as PydanticBaseModel,
)
from pydantic import (
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
)


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class JobAIOutput(BaseModel):
    role_title: StrictStr = Field(min_length=1, examples=["Backend Engineer"])
    company: StrictStr | None = Field(default=None, examples=["Example Tech"])
    location: StrictStr | None = Field(default=None, examples=["Remote"])
    salary: StrictStr | None = Field(default=None, examples=["HKD 60,000 monthly"])
    seniority: StrictStr | None = Field(default=None, examples=["Mid-level"])
    responsibilities: list[StrictStr] = Field(
        default_factory=list,
        examples=[["Build production APIs", "Improve observability"]],
    )
    must_have_skills: list[StrictStr] = Field(
        default_factory=list, examples=[["Python", "FastAPI", "PostgreSQL"]]
    )
    nice_to_have_skills: list[StrictStr] = Field(
        default_factory=list, examples=[["AWS", "Celery"]]
    )
    soft_skills: list[StrictStr] = Field(
        default_factory=list, examples=[["Ownership", "Clear communication"]]
    )
    domain: StrictStr | None = Field(default=None, examples=["HR tech"])
    required_years_experience: StrictInt | StrictFloat | None = Field(
        default=None, ge=0, examples=[3]
    )
    education_preference: StrictStr | None = Field(
        default=None, examples=["Bachelor's degree in Computer Science or equivalent"]
    )
    keywords: list[StrictStr] = Field(
        default_factory=list, examples=[["API", "SQL", "distributed systems"]]
    )

    @field_validator(
        "responsibilities",
        "must_have_skills",
        "nice_to_have_skills",
        "soft_skills",
        "keywords",
    )
    @classmethod
    def reject_empty_items(cls, value: list[str]) -> list[str]:
        if any(not item.strip() for item in value):
            raise ValueError("list items must not be blank")
        return value

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "role_title": "Backend Engineer",
                    "company": "Example Tech",
                    "location": "Remote",
                    "salary": None,
                    "seniority": "Mid-level",
                    "responsibilities": [
                        "Build production APIs",
                        "Improve observability",
                    ],
                    "must_have_skills": ["Python", "FastAPI", "PostgreSQL"],
                    "nice_to_have_skills": ["AWS", "Celery"],
                    "soft_skills": ["Ownership", "Clear communication"],
                    "domain": "HR tech",
                    "required_years_experience": 3,
                    "education_preference": (
                        "Bachelor's degree in Computer Science or equivalent"
                    ),
                    "keywords": ["API", "SQL", "distributed systems"],
                }
            ]
        },
    )


class JobStructuredData(JobAIOutput):
    extraction_confidence: StrictFloat = Field(
        ge=0.0,
        le=1.0,
        examples=[0.86],
        description=(
            "Confidence that the structured data is supported by the source job "
            "description."
        ),
    )
    warnings: list[StrictStr] = Field(
        default_factory=list,
        examples=[["Salary was not present in the source job description."]],
    )


__all__ = ["JobAIOutput", "JobStructuredData"]
