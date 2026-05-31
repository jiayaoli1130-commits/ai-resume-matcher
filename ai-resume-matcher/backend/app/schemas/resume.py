from __future__ import annotations

from pydantic import BaseModel as PydanticBaseModel
from pydantic import ConfigDict, Field, HttpUrl, StrictBool, StrictFloat, StrictStr


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Link(BaseModel):
    label: StrictStr = Field(min_length=1, examples=["GitHub"])
    url: HttpUrl = Field(examples=["https://github.com/example"])


class ResumeBasics(BaseModel):
    full_name: StrictStr = Field(min_length=1, examples=["Jane Chen"])
    email: StrictStr | None = Field(default=None, examples=["jane.chen@example.com"])
    phone: StrictStr | None = Field(default=None, examples=["+852 5555 0101"])
    location: StrictStr | None = Field(default=None, examples=["Hong Kong"])
    headline: StrictStr | None = Field(
        default=None, examples=["Backend Engineer specializing in Python APIs"]
    )
    summary: StrictStr | None = Field(
        default=None,
        examples=["5 years building high-throughput FastAPI and data platforms."],
    )


class EducationEntry(BaseModel):
    institution: StrictStr = Field(min_length=1, examples=["University of Hong Kong"])
    degree: StrictStr | None = Field(default=None, examples=["BSc"])
    field_of_study: StrictStr | None = Field(
        default=None, examples=["Computer Science"]
    )
    start_date: StrictStr | None = Field(default=None, examples=["2016-09"])
    end_date: StrictStr | None = Field(default=None, examples=["2020-06"])
    gpa: StrictStr | None = Field(default=None, examples=["3.8/4.0"])
    highlights: list[StrictStr] = Field(
        default_factory=list, examples=[["Dean's List", "Machine learning capstone"]]
    )


class WorkExperienceEntry(BaseModel):
    company: StrictStr = Field(min_length=1, examples=["Example Tech"])
    title: StrictStr = Field(min_length=1, examples=["Backend Engineer"])
    location: StrictStr | None = Field(default=None, examples=["Remote"])
    start_date: StrictStr | None = Field(default=None, examples=["2021-03"])
    end_date: StrictStr | None = Field(default=None, examples=["2024-12"])
    current: StrictBool = Field(default=False)
    responsibilities: list[StrictStr] = Field(
        default_factory=list, examples=[["Built REST APIs", "Owned CI pipelines"]]
    )
    achievements: list[StrictStr] = Field(
        default_factory=list,
        examples=[["Reduced API latency by 35%", "Improved deployment frequency"]],
    )
    technologies: list[StrictStr] = Field(
        default_factory=list, examples=[["Python", "FastAPI", "PostgreSQL"]]
    )


class ProjectEntry(BaseModel):
    name: StrictStr = Field(min_length=1, examples=["Resume Matcher"])
    description: StrictStr | None = Field(
        default=None, examples=["AI-assisted resume and JD matching service."]
    )
    role: StrictStr | None = Field(default=None, examples=["Full-stack developer"])
    technologies: list[StrictStr] = Field(
        default_factory=list, examples=[["Python", "Next.js", "Celery"]]
    )
    outcomes: list[StrictStr] = Field(
        default_factory=list,
        examples=[["Parsed PDF resumes into structured JSON outputs."]],
    )
    links: list[Link] = Field(default_factory=list)


class SkillGroup(BaseModel):
    category: StrictStr = Field(min_length=1, examples=["Backend"])
    items: list[StrictStr] = Field(min_length=1, examples=[["Python", "FastAPI"]])


class CertificationEntry(BaseModel):
    name: StrictStr = Field(min_length=1, examples=["AWS Certified Developer"])
    issuer: StrictStr | None = Field(default=None, examples=["AWS"])
    issued_date: StrictStr | None = Field(default=None, examples=["2023-05"])
    expires_date: StrictStr | None = Field(default=None, examples=["2026-05"])


class LanguageEntry(BaseModel):
    name: StrictStr = Field(min_length=1, examples=["English"])
    proficiency: StrictStr | None = Field(default=None, examples=["Professional"])


class ResumeAIOutput(BaseModel):
    basics: ResumeBasics
    education: list[EducationEntry] = Field(default_factory=list)
    work_experience: list[WorkExperienceEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    skills: list[SkillGroup] = Field(default_factory=list)
    certifications: list[CertificationEntry] = Field(default_factory=list)
    languages: list[LanguageEntry] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)
    raw_strengths: list[StrictStr] = Field(default_factory=list)
    raw_weaknesses: list[StrictStr] = Field(default_factory=list)

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "basics": {
                        "full_name": "Jane Chen",
                        "email": "jane.chen@example.com",
                        "phone": "+852 5555 0101",
                        "location": "Hong Kong",
                        "headline": "Backend Engineer specializing in Python APIs",
                        "summary": "5 years building FastAPI and data platforms.",
                    },
                    "education": [
                        {
                            "institution": "University of Hong Kong",
                            "degree": "BSc",
                            "field_of_study": "Computer Science",
                            "start_date": "2016-09",
                            "end_date": "2020-06",
                            "gpa": "3.8/4.0",
                            "highlights": ["Dean's List"],
                        }
                    ],
                    "work_experience": [
                        {
                            "company": "Example Tech",
                            "title": "Backend Engineer",
                            "location": "Remote",
                            "start_date": "2021-03",
                            "end_date": "2024-12",
                            "current": False,
                            "responsibilities": ["Built REST APIs"],
                            "achievements": ["Reduced API latency by 35%"],
                            "technologies": ["Python", "FastAPI", "PostgreSQL"],
                        }
                    ],
                    "projects": [
                        {
                            "name": "Resume Matcher",
                            "description": (
                                "AI-assisted resume and JD matching service."
                            ),
                            "role": "Full-stack developer",
                            "technologies": ["Python", "Next.js"],
                            "outcomes": ["Parsed resumes into structured JSON."],
                            "links": [
                                {
                                    "label": "GitHub",
                                    "url": "https://github.com/example/resume-matcher",
                                }
                            ],
                        }
                    ],
                    "skills": [{"category": "Backend", "items": ["Python", "FastAPI"]}],
                    "certifications": [
                        {
                            "name": "AWS Certified Developer",
                            "issuer": "AWS",
                            "issued_date": "2023-05",
                            "expires_date": "2026-05",
                        }
                    ],
                    "languages": [
                        {"name": "English", "proficiency": "Professional"}
                    ],
                    "links": [
                        {"label": "LinkedIn", "url": "https://linkedin.com/in/example"}
                    ],
                    "raw_strengths": ["Strong backend delivery evidence."],
                    "raw_weaknesses": ["Limited frontend impact metrics."],
                }
            ]
        },
    )


class ResumeStructuredData(ResumeAIOutput):
    extraction_confidence: StrictFloat = Field(
        ge=0.0,
        le=1.0,
        examples=[0.86],
        description=(
            "Confidence that the structured data is supported by the source resume."
        ),
    )
    warnings: list[StrictStr] = Field(
        default_factory=list,
        examples=[["Email address was not present in the source resume."]],
    )


__all__ = [
    "CertificationEntry",
    "EducationEntry",
    "LanguageEntry",
    "Link",
    "ProjectEntry",
    "ResumeAIOutput",
    "ResumeBasics",
    "ResumeStructuredData",
    "SkillGroup",
    "WorkExperienceEntry",
]
