from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import ValidationError

from app.api.deps import DbSessionDep
from app.schemas.market import MarketAnalysisRequest, MarketAnalysisResponse
from app.services.job_parser import JobParserError
from app.services.market_analysis import analyze_job_market

router = APIRouter(tags=["market"])


@router.post("/analyze", response_model=MarketAnalysisResponse)
def analyze_market(
    payload: MarketAnalysisRequest,
    db: DbSessionDep,
) -> MarketAnalysisResponse:
    try:
        return analyze_job_market(
            db,
            target_role=payload.target_role,
            location=payload.location,
            job_descriptions=payload.job_descriptions,
        )
    except JobParserError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Job parser returned invalid structured data",
        ) from exc
