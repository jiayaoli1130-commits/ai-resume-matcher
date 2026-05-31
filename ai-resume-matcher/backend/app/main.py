from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    analysis,
    experience,
    experience_documents,
    health,
    market,
    reports,
    resumes,
)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.services.dev_user import ensure_default_development_user


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # TODO(auth): Remove this bootstrap when real authentication owns users.
    with SessionLocal() as db:
        ensure_default_development_user(db)
        db.commit()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(resumes.router, prefix="/api/resumes")
    app.include_router(
        experience_documents.router,
        prefix="/api/experience-documents",
    )
    app.include_router(experience.router, prefix="/api/experience")
    app.include_router(analysis.router, prefix="/api/analysis")
    app.include_router(market.router, prefix="/api/market")
    app.include_router(reports.router, prefix="/reports")

    return app


app = create_app()
