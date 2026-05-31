from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from pydantic import BaseModel as PydanticBaseModel
from pydantic import ConfigDict, Field, StrictInt, StrictStr


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class MatchingScoreResult(BaseModel):
    overall_score: StrictInt = Field(ge=0, le=100)
    jd_match_score: StrictInt = Field(ge=0, le=40)
    market_fit_score: StrictInt = Field(ge=0, le=20)
    project_strength_score: StrictInt = Field(ge=0, le=15)
    resume_quality_score: StrictInt = Field(ge=0, le=10)
    tech_stack_score: StrictInt = Field(ge=0, le=10)
    competition_adjustment: StrictInt = Field(ge=-5, le=0)
    matched_skills: list[StrictStr] = Field(default_factory=list)
    missing_skills: list[StrictStr] = Field(default_factory=list)
    weak_evidence: list[StrictStr] = Field(default_factory=list)
    score_reasons: dict[StrictStr, list[StrictStr]] = Field(default_factory=dict)


def score_resume_job_match(
    resume: Mapping[str, Any] | PydanticBaseModel,
    job: Mapping[str, Any] | PydanticBaseModel,
    market_snapshot: Mapping[str, Any] | PydanticBaseModel | None = None,
) -> MatchingScoreResult:
    resume_data = _as_dict(resume)
    job_data = _as_dict(job)
    market_data = _as_dict(market_snapshot) if market_snapshot is not None else {}

    resume_profile = _build_resume_profile(resume_data)
    job_profile = _build_job_profile(job_data)

    matched_skills = _ordered_matching_labels(
        job_profile["all_skill_labels"], resume_profile["skill_keys"]
    )
    missing_skills = _ordered_missing_labels(
        job_profile["all_skill_labels"], resume_profile["skill_keys"]
    )
    weak_evidence = _build_weak_evidence(resume_data, resume_profile, job_profile)

    jd_match_score, jd_reasons = _score_jd_match(
        resume_profile=resume_profile,
        job_profile=job_profile,
    )
    market_fit_score, market_reasons = _score_market_fit(
        resume_profile=resume_profile,
        job_profile=job_profile,
        market_snapshot=market_data,
    )
    project_strength_score, project_reasons = _score_project_strength(
        resume_profile=resume_profile,
        job_profile=job_profile,
    )
    resume_quality_score, quality_reasons = _score_resume_quality(
        resume=resume_data,
        resume_profile=resume_profile,
    )
    tech_stack_score, tech_reasons = _score_tech_stack(
        resume_profile=resume_profile,
        job_profile=job_profile,
    )
    competition_adjustment, competition_reasons = _score_competition_adjustment(
        market_snapshot=market_data,
        missing_must_count=len(
            _missing_keys(
                job_profile["must_skill_labels"],
                resume_profile["skill_keys"],
            )
        ),
    )

    raw_overall_score = (
        jd_match_score
        + market_fit_score
        + project_strength_score
        + resume_quality_score
        + tech_stack_score
        + competition_adjustment
    )
    overall_score = _clamp_int(raw_overall_score, 0, 100)

    return MatchingScoreResult(
        overall_score=overall_score,
        jd_match_score=jd_match_score,
        market_fit_score=market_fit_score,
        project_strength_score=project_strength_score,
        resume_quality_score=resume_quality_score,
        tech_stack_score=tech_stack_score,
        competition_adjustment=competition_adjustment,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        weak_evidence=weak_evidence,
        score_reasons={
            "overall_score": [
                (
                    "Sum of all scoring dimensions plus competition adjustment "
                    f"is {raw_overall_score}, clamped to {overall_score}."
                )
            ],
            "jd_match_score": jd_reasons,
            "market_fit_score": market_reasons,
            "project_strength_score": project_reasons,
            "resume_quality_score": quality_reasons,
            "tech_stack_score": tech_reasons,
            "competition_adjustment": competition_reasons,
        },
    )


def _score_jd_match(
    *,
    resume_profile: dict[str, Any],
    job_profile: dict[str, Any],
) -> tuple[int, list[str]]:
    reasons: list[str] = []
    must_total = len(job_profile["must_skill_labels"])
    nice_total = len(job_profile["nice_skill_labels"])
    must_matched = _matched_keys(
        job_profile["must_skill_labels"], resume_profile["skill_keys"]
    )
    nice_matched = _matched_keys(
        job_profile["nice_skill_labels"], resume_profile["skill_keys"]
    )

    score = 0
    if must_total:
        must_points = round(26 * len(must_matched) / must_total)
        score += must_points
        reasons.append(
            f"Matched {len(must_matched)} of {must_total} must-have skills."
        )
    else:
        score += 20
        reasons.append("JD has no must-have skills, so core skill fit is neutral.")

    if nice_total:
        nice_points = round(6 * len(nice_matched) / nice_total)
        score += nice_points
        reasons.append(
            f"Matched {len(nice_matched)} of {nice_total} nice-to-have skills."
        )
    else:
        score += 3
        reasons.append(
            "JD has no nice-to-have skills, so optional skill fit is neutral."
        )

    required_years = job_profile["required_years_experience"]
    candidate_years = resume_profile["years_experience"]
    if required_years is None:
        score += 2
        reasons.append(
            "JD does not state required years, so experience fit is neutral."
        )
    elif candidate_years >= required_years:
        score += 4
        reasons.append(
            f"Estimated {candidate_years:g} years meets required {required_years:g}."
        )
    elif candidate_years >= required_years * 0.7:
        score += 2
        reasons.append(
            "Estimated "
            f"{candidate_years:g} years is close to required {required_years:g}."
        )
    else:
        reasons.append(
            f"Estimated {candidate_years:g} years is below required {required_years:g}."
        )

    keyword_hits = _count_text_hits(
        job_profile["keyword_keys"], resume_profile["evidence_text"]
    )
    if keyword_hits:
        score += min(4, keyword_hits)
        reasons.append(f"Resume evidence mentions {keyword_hits} JD keyword(s).")
    else:
        reasons.append("Resume evidence does not mention JD keywords.")

    return _clamp_int(score, 0, 40), reasons


def _score_market_fit(
    *,
    resume_profile: dict[str, Any],
    job_profile: dict[str, Any],
    market_snapshot: dict[str, Any],
) -> tuple[int, list[str]]:
    if not market_snapshot:
        return 10, ["No market snapshot provided, so market fit is neutral."]

    reasons: list[str] = []
    score = 0
    demand_level = _normalized_level(
        market_snapshot.get("job_demand_level")
        or market_snapshot.get("demand_level")
        or market_snapshot.get("hiring_demand")
    )
    demand_points = {"high": 8, "medium": 5, "low": 2}.get(demand_level, 4)
    score += demand_points
    reasons.append(f"Market demand level is {demand_level or 'unknown'}.")

    market_skill_keys = _skill_keys_from_values(
        _read_list(
            market_snapshot,
            "hot_skills",
            "market_hot_skills",
            "in_demand_skills",
            "trending_skills",
        )
    )
    if market_skill_keys:
        relevant_market_skills = (
            set(job_profile["all_skill_labels"]) & market_skill_keys
        )
        if not relevant_market_skills:
            relevant_market_skills = market_skill_keys
        matched_market_skills = relevant_market_skills & resume_profile["skill_keys"]
        score += round(8 * len(matched_market_skills) / len(relevant_market_skills))
        reasons.append(
            "Matched "
            f"{len(matched_market_skills)} of {len(relevant_market_skills)} "
            "market-relevant skills."
        )
    else:
        score += 4
        reasons.append("Market snapshot does not list hot skills.")

    salary_band = str(market_snapshot.get("salary_band") or "").strip()
    if salary_band:
        score += 4
        reasons.append("Market snapshot includes a salary band for this role.")
    else:
        score += 2
        reasons.append("Market snapshot has no salary band, so salary fit is neutral.")

    return _clamp_int(score, 0, 20), reasons


def _score_project_strength(
    *,
    resume_profile: dict[str, Any],
    job_profile: dict[str, Any],
) -> tuple[int, list[str]]:
    projects = resume_profile["projects"]
    if not projects:
        return 0, ["Resume has no projects to support role fit."]

    reasons: list[str] = []
    matched_project_count = 0
    outcome_count = 0
    metric_count = 0
    link_count = 0
    project_skill_matches: set[str] = set()

    for project in projects:
        project_text = _join_text(
            project.get("description"),
            project.get("role"),
            project.get("outcomes"),
            project.get("technologies"),
        )
        project_skill_keys = _skill_keys_from_values(project.get("technologies", []))
        matched_project_skills = project_skill_keys & set(
            job_profile["all_skill_labels"]
        )
        if matched_project_skills or _count_text_hits(
            job_profile["keyword_keys"], project_text
        ):
            matched_project_count += 1
            project_skill_matches.update(matched_project_skills)
        outcomes = project.get("outcomes") or []
        outcome_count += len(outcomes)
        metric_count += sum(1 for outcome in outcomes if _has_metric(str(outcome)))
        link_count += len(project.get("links") or [])

    score = 0
    score += min(6, matched_project_count * 3)
    score += min(4, outcome_count)
    score += min(3, metric_count * 2)
    score += min(2, link_count)

    reasons.append(
        f"{matched_project_count} project(s) connect to JD skills or keywords."
    )
    reasons.append(
        f"{outcome_count} project outcome(s) and {metric_count} metric(s) found."
    )
    if link_count:
        reasons.append(f"{link_count} project link(s) provide extra evidence.")
    else:
        reasons.append("Projects do not include links.")

    return _clamp_int(score, 0, 15), reasons


def _score_resume_quality(
    *,
    resume: dict[str, Any],
    resume_profile: dict[str, Any],
) -> tuple[int, list[str]]:
    reasons: list[str] = []
    basics = _as_dict(resume.get("basics", {}))
    score = 0

    contact_fields = ["full_name", "email", "phone", "location"]
    present_contact = sum(1 for field in contact_fields if basics.get(field))
    contact_score = min(2, round(2 * present_contact / len(contact_fields)))
    score += contact_score
    reasons.append(
        f"{present_contact} of {len(contact_fields)} basic contact fields found."
    )

    if basics.get("headline") and basics.get("summary"):
        score += 2
        reasons.append("Headline and summary are present.")
    elif basics.get("headline") or basics.get("summary"):
        score += 1
        reasons.append("Headline or summary is present.")
    else:
        reasons.append("Headline and summary are missing.")

    work_entries = resume.get("work_experience") or []
    if work_entries:
        score += 2
        reasons.append(f"{len(work_entries)} work experience entrie(s) found.")
    else:
        reasons.append("No work experience entries found.")

    achievement_count = sum(
        len(_as_dict(entry).get("achievements") or []) for entry in work_entries
    )
    metric_count = resume_profile["metric_count"]
    if achievement_count:
        score += 2
        reasons.append(f"{achievement_count} achievement bullet(s) found.")
    else:
        reasons.append("No achievement bullets found.")

    if metric_count:
        score += 2
        reasons.append(f"{metric_count} quantified evidence item(s) found.")
    else:
        reasons.append("No quantified evidence found.")

    warnings = resume.get("warnings") or []
    weaknesses = resume.get("raw_weaknesses") or []
    if warnings:
        score -= min(2, len(warnings))
        reasons.append(f"{len(warnings)} extraction warning(s) reduce quality score.")
    if weaknesses:
        score -= 1
        reasons.append("Raw resume weaknesses reduce quality score.")

    return _clamp_int(score, 0, 10), reasons


def _score_tech_stack(
    *,
    resume_profile: dict[str, Any],
    job_profile: dict[str, Any],
) -> tuple[int, list[str]]:
    reasons: list[str] = []
    must_total = len(job_profile["must_skill_labels"])
    nice_total = len(job_profile["nice_skill_labels"])
    must_matched = _matched_keys(
        job_profile["must_skill_labels"], resume_profile["skill_keys"]
    )
    nice_matched = _matched_keys(
        job_profile["nice_skill_labels"], resume_profile["skill_keys"]
    )

    score = 0
    if must_total:
        score += round(8 * len(must_matched) / must_total)
        reasons.append(
            f"Tech stack includes {len(must_matched)} of {must_total} required tools."
        )
    else:
        score += 5
        reasons.append("No required technical stack listed in JD.")

    if nice_total:
        score += round(2 * len(nice_matched) / nice_total)
        reasons.append(
            f"Tech stack includes {len(nice_matched)} of {nice_total} optional tools."
        )
    else:
        score += 1
        reasons.append("No optional technical stack listed in JD.")

    return _clamp_int(score, 0, 10), reasons


def _score_competition_adjustment(
    *,
    market_snapshot: dict[str, Any],
    missing_must_count: int,
) -> tuple[int, list[str]]:
    reasons: list[str] = []
    level = _normalized_level(
        market_snapshot.get("competition_level")
        or market_snapshot.get("candidate_supply_level")
        or market_snapshot.get("talent_supply")
    )
    adjustment = {"high": -5, "medium": -3, "low": -1}.get(level, 0)
    if not level:
        reasons.append("No competition level provided, so no competition adjustment.")
    else:
        reasons.append(f"Competition level is {level}.")

    if missing_must_count:
        if adjustment > -5:
            adjustment -= min(2, missing_must_count)
        reasons.append(
            f"{missing_must_count} missing must-have skill(s) "
            "increase competition risk."
        )

    return _clamp_int(adjustment, -5, 0), reasons


def _build_resume_profile(resume: dict[str, Any]) -> dict[str, Any]:
    skills: list[str] = []
    evidence_text_parts: list[str] = []
    projects = [_as_dict(project) for project in resume.get("projects", [])]

    basics = _as_dict(resume.get("basics", {}))
    evidence_text_parts.extend(
        [
            basics.get("headline"),
            basics.get("summary"),
            resume.get("raw_strengths"),
            resume.get("raw_weaknesses"),
        ]
    )

    for group in resume.get("skills", []):
        group_data = _as_dict(group)
        skills.extend(str(item) for item in group_data.get("items", []))

    for entry in resume.get("work_experience", []):
        entry_data = _as_dict(entry)
        skills.extend(str(item) for item in entry_data.get("technologies", []))
        evidence_text_parts.append(
            _join_text(
                entry_data.get("title"),
                entry_data.get("responsibilities"),
                entry_data.get("achievements"),
                entry_data.get("technologies"),
            )
        )

    for project in projects:
        skills.extend(str(item) for item in project.get("technologies", []))
        evidence_text_parts.append(
            _join_text(
                project.get("name"),
                project.get("description"),
                project.get("role"),
                project.get("technologies"),
                project.get("outcomes"),
            )
        )

    for certification in resume.get("certifications", []):
        certification_data = _as_dict(certification)
        skills.append(str(certification_data.get("name", "")))
        evidence_text_parts.append(
            _join_text(
                certification_data.get("name"),
                certification_data.get("issuer"),
            )
        )

    evidence_text = _join_text(evidence_text_parts)
    return {
        "skill_keys": _skill_keys_from_values(skills),
        "evidence_text": evidence_text,
        "projects": projects,
        "years_experience": _estimate_years_experience(
            resume.get("work_experience", [])
        ),
        "metric_count": _count_metrics(resume),
    }


def _build_job_profile(job: dict[str, Any]) -> dict[str, Any]:
    must_skill_labels = _label_to_key_map(job.get("must_have_skills", []))
    nice_skill_labels = _label_to_key_map(job.get("nice_to_have_skills", []))
    all_skill_labels = dict(must_skill_labels)
    all_skill_labels.update(nice_skill_labels)
    keyword_keys = _skill_keys_from_values(
        _read_list(job, "keywords", "responsibilities", "soft_skills")
    )
    domain = job.get("domain")
    if domain:
        keyword_keys.add(_normalize_skill(str(domain)))

    return {
        "must_skill_labels": must_skill_labels,
        "nice_skill_labels": nice_skill_labels,
        "all_skill_labels": all_skill_labels,
        "keyword_keys": {key for key in keyword_keys if key},
        "required_years_experience": job.get("required_years_experience"),
    }


def _build_weak_evidence(
    resume: dict[str, Any],
    resume_profile: dict[str, Any],
    job_profile: dict[str, Any],
) -> list[str]:
    weak_evidence: list[str] = []
    evidence_text = resume_profile["evidence_text"]
    declared_only = []
    for key, label in job_profile["all_skill_labels"].items():
        if (
            key in resume_profile["skill_keys"]
            and key not in _token_keys(evidence_text)
        ):
            declared_only.append(label)
    if declared_only:
        weak_evidence.append(
            "Matched skill(s) appear mainly as declarations: "
            + ", ".join(declared_only)
            + "."
        )

    if not resume.get("projects"):
        weak_evidence.append("No project evidence is available.")
    if resume_profile["metric_count"] == 0:
        weak_evidence.append("Resume has no quantified achievements or outcomes.")

    for weakness in resume.get("raw_weaknesses") or []:
        weak_evidence.append(str(weakness))
    for warning in resume.get("warnings") or []:
        weak_evidence.append(str(warning))

    return _dedupe_preserve_order(weak_evidence)


def _as_dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, PydanticBaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _read_list(data: Mapping[str, Any], *keys: str) -> list[str]:
    values: list[str] = []
    for key in keys:
        raw_value = data.get(key)
        if isinstance(raw_value, str):
            values.append(raw_value)
        elif isinstance(raw_value, list):
            values.extend(str(item) for item in raw_value if item)
    return values


def _label_to_key_map(values: Any) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values or []:
        label = str(value).strip()
        key = _normalize_skill(label)
        if key and key not in result:
            result[key] = label
    return result


def _skill_keys_from_values(values: Any) -> set[str]:
    if isinstance(values, str):
        values = [values]
    return {
        key
        for key in (_normalize_skill(str(value)) for value in values or [])
        if key
    }


def _normalize_skill(value: str) -> str:
    normalized = value.lower().strip()
    normalized = normalized.replace(".js", "js")
    normalized = re.sub(r"[^a-z0-9+#]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    aliases = {
        "postgres": "postgresql",
        "postgres sql": "postgresql",
        "node": "nodejs",
        "node js": "nodejs",
        "next": "nextjs",
        "next js": "nextjs",
        "react js": "react",
        "js": "javascript",
        "ts": "typescript",
    }
    return aliases.get(normalized, normalized)


def _ordered_matching_labels(
    labels_by_key: dict[str, str],
    skill_keys: set[str],
) -> list[str]:
    return [label for key, label in labels_by_key.items() if key in skill_keys]


def _ordered_missing_labels(
    labels_by_key: dict[str, str],
    skill_keys: set[str],
) -> list[str]:
    return [label for key, label in labels_by_key.items() if key not in skill_keys]


def _matched_keys(labels_by_key: dict[str, str], skill_keys: set[str]) -> set[str]:
    return set(labels_by_key) & skill_keys


def _missing_keys(labels_by_key: dict[str, str], skill_keys: set[str]) -> set[str]:
    return set(labels_by_key) - skill_keys


def _token_keys(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9+#.]+", text)
    phrases = words + [
        f"{left} {right}" for left, right in zip(words, words[1:], strict=False)
    ]
    return _skill_keys_from_values(phrases)


def _count_text_hits(keys: set[str], text: str) -> int:
    tokens = _token_keys(text)
    return sum(1 for key in keys if key in tokens or key in text.lower())


def _join_text(*parts: Any) -> str:
    flattened: list[str] = []
    for part in parts:
        if part is None:
            continue
        if isinstance(part, list):
            flattened.extend(str(item) for item in part if item)
        else:
            flattened.append(str(part))
    return " ".join(flattened)


def _estimate_years_experience(entries: Any) -> float:
    total_months = 0
    fallback_entries = 0
    for entry in entries or []:
        entry_data = _as_dict(entry)
        start = _parse_year_month(entry_data.get("start_date"))
        end = _parse_year_month(entry_data.get("end_date"))
        if entry_data.get("current") and end is None:
            today = date.today()
            end = (today.year, today.month)
        if start and end:
            total_months += max(0, (end[0] - start[0]) * 12 + end[1] - start[1])
        else:
            fallback_entries += 1
    if total_months:
        return round(total_months / 12, 1)
    return float(fallback_entries)


def _parse_year_month(value: Any) -> tuple[int, int] | None:
    if not value:
        return None
    match = re.search(r"(\d{4})(?:[-/](\d{1,2}))?", str(value))
    if not match:
        return None
    year = int(match.group(1))
    month = int(match.group(2) or 1)
    if not 1 <= month <= 12:
        month = 1
    return year, month


def _count_metrics(resume: dict[str, Any]) -> int:
    count = 0
    for entry in resume.get("work_experience") or []:
        entry_data = _as_dict(entry)
        count += sum(
            1
            for text in entry_data.get("achievements", [])
            + entry_data.get("responsibilities", [])
            if _has_metric(str(text))
        )
    for project in resume.get("projects") or []:
        project_data = _as_dict(project)
        count += sum(
            1 for text in project_data.get("outcomes", []) if _has_metric(text)
        )
    return count


def _has_metric(text: str) -> bool:
    return bool(re.search(r"\d", text))


def _normalized_level(value: Any) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if normalized in {"high", "hot", "strong", "many"}:
        return "high"
    if normalized in {"medium", "moderate", "normal"}:
        return "medium"
    if normalized in {"low", "weak", "few"}:
        return "low"
    return None


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _clamp_int(value: float | int, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, int(round(value))))
