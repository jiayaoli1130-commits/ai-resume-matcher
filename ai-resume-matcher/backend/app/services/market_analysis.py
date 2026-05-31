from __future__ import annotations

import hashlib
import re
import uuid
from collections import Counter
from collections.abc import Callable, Iterable

from sqlalchemy.orm import Session

from app.db.models import Job, JobMarketSnapshot
from app.schemas.job import JobStructuredData
from app.schemas.market import MarketAnalysisResponse
from app.services.cache import RedisCache, get_redis_cache
from app.services.dev_user import get_or_create_development_user
from app.services.job_parser import parse_job

type JobParser = Callable[[Session, uuid.UUID], JobStructuredData]

SNAPSHOT_SOURCE = "manual_jd_batch"


def analyze_job_market(
    db: Session,
    *,
    target_role: str,
    location: str | None,
    job_descriptions: list[str],
    user_id: uuid.UUID | None = None,
    job_parser: JobParser | None = None,
    cache: RedisCache | None = None,
) -> MarketAnalysisResponse:
    jd_content_hashes = [
        hashlib.sha256(raw_description.encode()).hexdigest()
        for raw_description in job_descriptions
    ]
    redis_cache = cache or get_redis_cache()
    cached_market = redis_cache.get_market_analysis(
        target_role=target_role,
        location=location,
        jd_content_hashes=jd_content_hashes,
    )
    if cached_market is not None:
        return MarketAnalysisResponse.model_validate(cached_market)

    user = get_or_create_development_user(db, user_id)
    parser = job_parser or parse_job
    parsed_jobs = [
        _create_and_parse_job(
            db,
            user_id=user.id,
            target_role=target_role,
            location=location,
            raw_description=raw_description,
            parser=parser,
        )
        for raw_description in job_descriptions
    ]

    result = _aggregate_market(
        target_role=target_role,
        location=location,
        parsed_jobs=parsed_jobs,
    )
    redis_cache.set_market_analysis(
        target_role=target_role,
        location=location,
        jd_content_hashes=jd_content_hashes,
        value=result.model_dump(mode="json"),
    )
    snapshot = JobMarketSnapshot(
        target_role=result.target_role,
        location=result.location,
        source=SNAPSHOT_SOURCE,
        snapshot_json=result.model_dump(mode="json"),
    )
    db.add(snapshot)
    db.commit()
    return result


def _create_and_parse_job(
    db: Session,
    *,
    user_id: uuid.UUID,
    target_role: str,
    location: str | None,
    raw_description: str,
    parser: JobParser,
) -> JobStructuredData:
    job = Job(
        user_id=user_id,
        title=target_role,
        location=location,
        raw_description=raw_description,
        content_hash=hashlib.sha256(raw_description.encode()).hexdigest(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return parser(db, job.id)


def _aggregate_market(
    *,
    target_role: str,
    location: str | None,
    parsed_jobs: list[JobStructuredData],
) -> MarketAnalysisResponse:
    skill_counts, skill_labels = _count_skills_by_jd(parsed_jobs)
    must_counts, must_labels = _count_skills_by_jd(
        parsed_jobs, fields=("must_have_skills",)
    )
    nice_counts, nice_labels = _count_skills_by_jd(
        parsed_jobs, fields=("nice_to_have_skills",)
    )

    threshold = _common_threshold(len(parsed_jobs))
    common_requirements = _ordered_common_skills(must_counts, must_labels, threshold)
    common_requirement_keys = {_skill_key(skill) for skill in common_requirements}
    common_nice_to_have_skills = [
        skill
        for skill in _ordered_common_skills(nice_counts, nice_labels, threshold)
        if _skill_key(skill) not in common_requirement_keys
    ]
    skill_frequency = {
        skill_labels[key]: count
        for key, count in sorted(
            skill_counts.items(),
            key=lambda item: (-item[1], item[0]),
        )
    }
    competition_level = _estimate_competition_level(
        parsed_jobs=parsed_jobs,
        common_requirements=common_requirements,
    )

    return MarketAnalysisResponse(
        target_role=target_role,
        location=location,
        skill_frequency=skill_frequency,
        common_requirements=common_requirements,
        common_nice_to_have_skills=common_nice_to_have_skills,
        competition_level=competition_level,
        market_summary=_build_market_summary(
            target_role=target_role,
            location=location,
            jd_count=len(parsed_jobs),
            skill_frequency=skill_frequency,
            common_requirements=common_requirements,
            common_nice_to_have_skills=common_nice_to_have_skills,
            competition_level=competition_level,
        ),
    )


def _count_skills_by_jd(
    parsed_jobs: list[JobStructuredData],
    *,
    fields: tuple[str, ...] = ("must_have_skills", "nice_to_have_skills"),
) -> tuple[Counter[str], dict[str, str]]:
    counts: Counter[str] = Counter()
    labels: dict[str, str] = {}

    for parsed_job in parsed_jobs:
        keys_in_jd: set[str] = set()
        for skill in _read_skills(parsed_job, fields):
            key = _skill_key(skill)
            if not key:
                continue
            labels.setdefault(key, skill.strip())
            keys_in_jd.add(key)
        counts.update(keys_in_jd)

    return counts, labels


def _read_skills(
    parsed_job: JobStructuredData,
    fields: Iterable[str],
) -> Iterable[str]:
    for field in fields:
        value = getattr(parsed_job, field)
        yield from value


def _ordered_common_skills(
    counts: Counter[str],
    labels: dict[str, str],
    threshold: int,
) -> list[str]:
    return [
        labels[key]
        for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        if count >= threshold
    ]


def _common_threshold(jd_count: int) -> int:
    if jd_count <= 1:
        return 1
    return jd_count // 2 + 1


def _estimate_competition_level(
    *,
    parsed_jobs: list[JobStructuredData],
    common_requirements: list[str],
) -> str:
    average_must_have_count = sum(
        len(job.must_have_skills) for job in parsed_jobs
    ) / len(parsed_jobs)

    if len(parsed_jobs) >= 5 and len(common_requirements) >= 5:
        return "high"
    if average_must_have_count >= 6:
        return "high"
    if len(parsed_jobs) >= 3 or len(common_requirements) >= 3:
        return "medium"
    return "low"


def _build_market_summary(
    *,
    target_role: str,
    location: str | None,
    jd_count: int,
    skill_frequency: dict[str, int],
    common_requirements: list[str],
    common_nice_to_have_skills: list[str],
    competition_level: str,
) -> str:
    market = f"{target_role} in {location}" if location else target_role
    top_skills = _format_skill_counts(skill_frequency, limit=5)
    requirements = _format_list(common_requirements) or "no repeated must-have skills"
    nice_to_have = (
        _format_list(common_nice_to_have_skills)
        or "no repeated nice-to-have skills"
    )
    return (
        f"Analyzed {jd_count} pasted JD(s) for {market}. "
        f"Competition is estimated as {competition_level}. "
        f"Top skills: {top_skills}. "
        f"Common must-have skills: {requirements}. "
        f"Common nice-to-have skills: {nice_to_have}."
    )


def _format_skill_counts(skill_frequency: dict[str, int], *, limit: int) -> str:
    if not skill_frequency:
        return "none"
    return ", ".join(
        f"{skill} ({count})"
        for skill, count in list(skill_frequency.items())[:limit]
    )


def _format_list(values: list[str]) -> str:
    return ", ".join(values)


def _skill_key(skill: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", "", skill.casefold())


__all__ = ["SNAPSHOT_SOURCE", "analyze_job_market"]
