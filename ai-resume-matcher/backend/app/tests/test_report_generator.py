from __future__ import annotations

from app.schemas.report import ReportAIOutput
from app.services.llm.base import MockLLMClient
from app.services.matching.probability import InterviewProbabilityEstimate
from app.services.matching.scoring import MatchingScoreResult
from app.services.report_generator import (
    PROBABILITY_CAVEAT,
    ReportNarrativeAIOutput,
    generate_final_report,
)


def test_generate_final_report_keeps_deterministic_scores() -> None:
    llm = MockLLMClient(
        json_response={
            "overall_score": 1,
            "jd_match_score": 1,
            "interview_probability_range": {"minimum": 1, "maximum": 1},
            "strengths": ["Strong API delivery evidence."],
            "weaknesses": ["PostgreSQL is listed by the JD but not evidenced."],
            "missing_skills": ["LLM invented skill"],
            "suggested_resume_bullets": [
                "Add a PostgreSQL bullet only if it reflects real work."
            ],
            "action_plan": [
                {
                    "priority": "high",
                    "action": "Add evidence for PostgreSQL or address the gap.",
                    "rationale": "The deterministic score marks it missing.",
                }
            ],
            "evidence": [
                {
                    "claim": "Strength: API delivery",
                    "source": "resume.projects[0].outcomes[0]",
                    "detail": "Reduced latency by 30%.",
                },
                {
                    "claim": "Weakness: missing PostgreSQL",
                    "source": "scoring_result.missing_skills",
                    "detail": "PostgreSQL",
                },
            ],
            "caveats": ["The probability range is directional."],
        }
    )

    report = generate_final_report(
        structured_resume=_resume_data(),
        structured_job=_job_data(),
        scoring_result=_score_result(),
        probability_result=_probability_result(),
        market_snapshot={"competition_level": "medium"},
        retrieved_experience_chunks=[
            {"source": "experience_docs[0]", "text": "Built FastAPI services."}
        ],
        llm_client=llm,
    )

    validated = ReportAIOutput.model_validate(report)
    assert validated.overall_score == 82
    assert validated.jd_match_score == 34
    assert validated.market_fit_score == 10
    assert validated.project_strength_score == 13
    assert validated.resume_quality_score == 10
    assert validated.tech_stack_score == 10
    assert validated.competition_score == 0
    assert validated.interview_probability_range.minimum == 25
    assert validated.interview_probability_range.maximum == 40
    assert validated.missing_skills == ["PostgreSQL"]
    assert "LLM invented skill" not in validated.missing_skills

    assert len(llm.calls) == 1
    call = llm.calls[0]
    assert call["response_schema"] is ReportNarrativeAIOutput
    assert "market_snapshot" in call["user_prompt"]
    assert "retrieved_experience_chunks" in call["user_prompt"]


def test_generate_final_report_includes_evidence_and_probability_caveat() -> None:
    llm = MockLLMClient(json_response={})

    report = generate_final_report(
        structured_resume=_resume_data(),
        structured_job=_job_data(),
        scoring_result=_score_result(),
        probability_result=_probability_result(),
        llm_client=llm,
    )

    evidence = report["evidence"]
    assert any(item["claim"].startswith("Strength") for item in evidence)
    assert any(item["claim"].startswith("Weakness") for item in evidence)
    assert PROBABILITY_CAVEAT in report["caveats"]
    assert any("Estimate only, not a guarantee" in item for item in report["caveats"])
    assert report["strengths"]
    assert report["weaknesses"]


def _score_result() -> MatchingScoreResult:
    return MatchingScoreResult(
        overall_score=82,
        jd_match_score=34,
        market_fit_score=10,
        project_strength_score=13,
        resume_quality_score=10,
        tech_stack_score=10,
        competition_adjustment=0,
        matched_skills=["Python", "FastAPI"],
        missing_skills=["PostgreSQL"],
        weak_evidence=["PostgreSQL evidence is missing."],
        score_reasons={
            "overall_score": ["Overall score is strong."],
            "jd_match_score": ["Matched most required skills."],
        },
    )


def _probability_result() -> InterviewProbabilityEstimate:
    return InterviewProbabilityEstimate(
        probability_min=25,
        probability_max=40,
        confidence="medium",
        explanation=(
            "Estimate only, not a guarantee. Overall score 82 maps to the base "
            "interview probability range 25-40%."
        ),
    )


def _resume_data() -> dict[str, object]:
    return {
        "basics": {
            "full_name": "Jane Chen",
            "email": None,
            "phone": None,
            "location": None,
            "headline": "Backend Engineer",
            "summary": "Builds Python APIs.",
        },
        "education": [],
        "work_experience": [],
        "projects": [
            {
                "name": "API Platform",
                "description": "Built FastAPI services.",
                "role": "Developer",
                "technologies": ["Python", "FastAPI"],
                "outcomes": ["Reduced latency by 30%."],
                "links": [],
            }
        ],
        "skills": [{"category": "Backend", "items": ["Python", "FastAPI"]}],
        "certifications": [],
        "languages": [],
        "links": [],
        "raw_strengths": ["Strong Python API experience."],
        "raw_weaknesses": [],
        "extraction_confidence": 0.9,
        "warnings": [],
    }


def _job_data() -> dict[str, object]:
    return {
        "role_title": "Backend Engineer",
        "company": None,
        "location": None,
        "salary": None,
        "seniority": "Mid-level",
        "responsibilities": ["Build production APIs"],
        "must_have_skills": ["Python", "FastAPI", "PostgreSQL"],
        "nice_to_have_skills": [],
        "soft_skills": [],
        "domain": None,
        "required_years_experience": None,
        "education_preference": None,
        "keywords": ["API"],
        "extraction_confidence": 0.9,
        "warnings": [],
    }
