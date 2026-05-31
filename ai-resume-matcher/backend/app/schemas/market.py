from __future__ import annotations

from pydantic import BaseModel as PydanticBaseModel
from pydantic import ConfigDict, Field, StrictInt, StrictStr


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class MarketAnalysisRequest(BaseModel):
    target_role: StrictStr = Field(min_length=1, examples=["AI Engineer"])
    location: StrictStr | None = Field(default=None, min_length=1, examples=["Tokyo"])
    job_descriptions: list[StrictStr] = Field(min_length=1)


class MarketAnalysisResponse(BaseModel):
    target_role: StrictStr
    location: StrictStr | None
    skill_frequency: dict[StrictStr, StrictInt]
    common_requirements: list[StrictStr]
    common_nice_to_have_skills: list[StrictStr] = Field(default_factory=list)
    competition_level: StrictStr = Field(pattern="^(low|medium|high)$")
    market_summary: StrictStr


__all__ = ["MarketAnalysisRequest", "MarketAnalysisResponse"]
