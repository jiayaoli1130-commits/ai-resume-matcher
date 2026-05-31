import pytest
from pydantic import ValidationError

from app.schemas import (
    JobAIOutput,
    ReportAIOutput,
    ResumeAIOutput,
)


def test_resume_schema_accepts_structured_output() -> None:
    resume = ResumeAIOutput(
        basics={"full_name": "Jane Chen"},
        education=[],
        work_experience=[
            {
                "company": "Example Tech",
                "title": "Backend Engineer",
                "current": False,
                "responsibilities": ["Built APIs"],
                "achievements": ["Reduced latency by 35%"],
                "technologies": ["Python", "FastAPI"],
            }
        ],
        projects=[],
        skills=[{"category": "Backend", "items": ["Python"]}],
        certifications=[],
        languages=[],
        links=[],
        raw_strengths=["Strong API experience"],
        raw_weaknesses=["Few cloud metrics"],
    )

    assert resume.basics.full_name == "Jane Chen"
    assert resume.work_experience[0].technologies == ["Python", "FastAPI"]


def test_job_schema_rejects_negative_experience() -> None:
    with pytest.raises(ValidationError):
        JobAIOutput(
            role_title="Backend Engineer",
            required_years_experience=-1,
        )


def test_job_schema_rejects_blank_list_items() -> None:
    with pytest.raises(ValidationError):
        JobAIOutput(
            role_title="Backend Engineer",
            must_have_skills=["Python", " "],
        )


def test_report_schema_validates_score_and_probability_ranges() -> None:
    with pytest.raises(ValidationError):
        ReportAIOutput(
            overall_score=101,
            jd_match_score=86,
            market_fit_score=78,
            project_strength_score=80,
            resume_quality_score=75,
            tech_stack_score=88,
            competition_score=70,
            interview_probability_range={"minimum": 80, "maximum": 40},
            strengths=["Strong backend fit"],
            weaknesses=["Few cloud metrics"],
            evidence=[
                {
                    "claim": "Strong backend API fit",
                    "source": "resume.work_experience[0]",
                    "detail": "Reduced API latency by 35%.",
                }
            ],
        )


def test_report_schema_requires_core_analysis_lists() -> None:
    with pytest.raises(ValidationError):
        ReportAIOutput(
            overall_score=82,
            jd_match_score=86,
            market_fit_score=78,
            project_strength_score=80,
            resume_quality_score=75,
            tech_stack_score=88,
            competition_score=70,
            interview_probability_range={"minimum": 45, "maximum": 70},
        )
