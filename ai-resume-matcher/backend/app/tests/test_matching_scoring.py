from __future__ import annotations

from app.schemas.job import JobStructuredData
from app.schemas.resume import ResumeStructuredData
from app.services.matching.scoring import MatchingScoreResult, score_resume_job_match


def test_score_strong_candidate_with_market_snapshot() -> None:
    result = score_resume_job_match(
        _strong_resume(),
        _backend_job(),
        {
            "job_demand_level": "high",
            "competition_level": "medium",
            "hot_skills": ["Python", "FastAPI", "AWS", "Kubernetes"],
            "salary_band": "HKD 55,000-75,000 monthly",
        },
    )

    assert isinstance(result, MatchingScoreResult)
    assert result.overall_score == 89
    assert result.jd_match_score == 39
    assert result.market_fit_score == 20
    assert result.project_strength_score == 13
    assert result.resume_quality_score == 10
    assert result.tech_stack_score == 10
    assert result.competition_adjustment == -3
    assert result.matched_skills == ["Python", "FastAPI", "PostgreSQL", "AWS", "Celery"]
    assert result.missing_skills == []
    assert "jd_match_score" in result.score_reasons
    assert "overall_score" in result.score_reasons


def test_score_weak_candidate_surfaces_missing_skills_and_weak_evidence() -> None:
    result = score_resume_job_match(
        {
            "basics": {"full_name": "Alex Lee"},
            "education": [],
            "work_experience": [
                {
                    "company": "Retail Co",
                    "title": "Support Analyst",
                    "current": False,
                    "responsibilities": ["Handled ticket triage"],
                    "achievements": [],
                    "technologies": ["Excel"],
                }
            ],
            "projects": [],
            "skills": [{"category": "Tools", "items": ["Excel"]}],
            "certifications": [],
            "languages": [],
            "links": [],
            "raw_strengths": [],
            "raw_weaknesses": ["Limited backend engineering evidence."],
            "warnings": ["Email address was not present in the source resume."],
        },
        _backend_job(),
        {"competition_level": "high", "job_demand_level": "medium"},
    )

    assert result.overall_score == 6
    assert result.jd_match_score == 0
    assert result.matched_skills == []
    assert result.missing_skills == ["Python", "FastAPI", "PostgreSQL", "AWS", "Celery"]
    assert result.competition_adjustment == -5
    assert "No project evidence is available." in result.weak_evidence
    assert "Resume has no quantified achievements or outcomes." in result.weak_evidence
    assert any(
        "missing must-have" in reason
        for reason in result.score_reasons["competition_adjustment"]
    )


def test_score_uses_neutral_market_fit_when_snapshot_is_missing() -> None:
    result = score_resume_job_match(_strong_resume(), _backend_job())

    assert result.market_fit_score == 10
    assert result.competition_adjustment == 0
    assert result.overall_score == 82
    assert result.score_reasons["market_fit_score"] == [
        "No market snapshot provided, so market fit is neutral."
    ]


def test_score_accepts_pydantic_structured_inputs() -> None:
    resume = ResumeStructuredData.model_validate(_strong_resume())
    job = JobStructuredData.model_validate(_backend_job())

    result = score_resume_job_match(resume, job)

    assert result.matched_skills == ["Python", "FastAPI", "PostgreSQL", "AWS", "Celery"]
    assert result.missing_skills == []
    assert result.jd_match_score == 39


def _strong_resume() -> dict[str, object]:
    return {
        "basics": {
            "full_name": "Jane Chen",
            "email": "jane.chen@example.com",
            "phone": "+852 5555 0101",
            "location": "Hong Kong",
            "headline": "Backend Engineer",
            "summary": "5 years building Python APIs with FastAPI and PostgreSQL.",
        },
        "education": [],
        "work_experience": [
            {
                "company": "Example Tech",
                "title": "Backend Engineer",
                "start_date": "2020-01",
                "end_date": "2024-07",
                "current": False,
                "responsibilities": [
                    "Built production API services and improved observability.",
                    "Owned Celery pipelines on AWS.",
                ],
                "achievements": [
                    "Reduced FastAPI latency by 35%.",
                    "Scaled PostgreSQL workloads to 2M monthly requests.",
                ],
                "technologies": ["Python", "FastAPI", "PostgreSQL", "AWS", "Celery"],
            }
        ],
        "projects": [
            {
                "name": "Resume Matcher",
                "description": "FastAPI matching service for HR tech.",
                "role": "Backend developer",
                "technologies": ["Python", "FastAPI", "PostgreSQL", "Celery"],
                "outcomes": [
                    "Parsed 10,000 resumes into structured JSON.",
                    "Improved matching review speed by 40%.",
                ],
                "links": [{"label": "GitHub", "url": "https://github.com/example/app"}],
            },
            {
                "name": "Cloud Jobs",
                "description": "AWS deployment automation.",
                "role": "Developer",
                "technologies": ["AWS", "Docker"],
                "outcomes": ["Cut deployment time by 25%."],
                "links": [],
            },
        ],
        "skills": [
            {
                "category": "Backend",
                "items": ["Python", "FastAPI", "PostgreSQL", "AWS", "Celery"],
            }
        ],
        "certifications": [],
        "languages": [],
        "links": [],
        "raw_strengths": ["Strong backend API evidence."],
        "raw_weaknesses": [],
        "extraction_confidence": 0.95,
        "warnings": [],
    }


def _backend_job() -> dict[str, object]:
    return {
        "role_title": "Senior Backend Engineer",
        "company": "Example Tech",
        "location": "Hong Kong",
        "salary": None,
        "seniority": "Senior",
        "responsibilities": [
            "Build production APIs",
            "Improve observability",
        ],
        "must_have_skills": ["Python", "FastAPI", "PostgreSQL"],
        "nice_to_have_skills": ["AWS", "Celery"],
        "soft_skills": [],
        "domain": "HR tech",
        "required_years_experience": 4,
        "education_preference": None,
        "keywords": ["API", "observability"],
        "extraction_confidence": 0.9,
        "warnings": [],
    }
