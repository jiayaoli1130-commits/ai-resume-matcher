from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import UserDefinedType, Uuid

from app.db.base import Base

jsonb_type = JSON().with_variant(JSONB(), "postgresql")


class Vector(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "vector"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), onupdate=func.now()
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    resumes: Mapped[list[Resume]] = relationship(back_populates="user")
    jobs: Mapped[list[Job]] = relationship(back_populates="user")
    analysis_tasks: Mapped[list[AnalysisTask]] = relationship(back_populates="user")
    analysis_reports: Mapped[list[AnalysisReport]] = relationship(back_populates="user")
    applications: Mapped[list[UserApplication]] = relationship(back_populates="user")
    experience_documents: Mapped[list[ExperienceDocument]] = relationship(
        back_populates="user"
    )

    __table_args__ = (Index("ix_users_created_at", "created_at"),)


class Resume(TimestampMixin, Base):
    __tablename__ = "resumes"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_type: Mapped[str] = mapped_column(String(100), nullable=False)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_json: Mapped[dict[str, Any] | None] = mapped_column(
        jsonb_type, nullable=True
    )
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)

    user: Mapped[User] = relationship(back_populates="resumes")
    analysis_tasks: Mapped[list[AnalysisTask]] = relationship(back_populates="resume")
    analysis_reports: Mapped[list[AnalysisReport]] = relationship(
        back_populates="resume"
    )
    applications: Mapped[list[UserApplication]] = relationship(back_populates="resume")

    __table_args__ = (
        Index("ix_resumes_user_id", "user_id"),
        Index("ix_resumes_content_hash", "content_hash"),
        Index("ix_resumes_created_at", "created_at"),
    )


class Job(TimestampMixin, Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_description: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_json: Mapped[dict[str, Any] | None] = mapped_column(
        jsonb_type, nullable=True
    )
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)

    user: Mapped[User] = relationship(back_populates="jobs")
    analysis_tasks: Mapped[list[AnalysisTask]] = relationship(back_populates="job")
    analysis_reports: Mapped[list[AnalysisReport]] = relationship(back_populates="job")
    applications: Mapped[list[UserApplication]] = relationship(back_populates="job")

    __table_args__ = (
        Index("ix_jobs_user_id", "user_id"),
        Index("ix_jobs_content_hash", "content_hash"),
        Index("ix_jobs_created_at", "created_at"),
    )


class AnalysisTask(TimestampMixin, Base):
    __tablename__ = "analysis_tasks"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    resume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("resumes.id"), nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jobs.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_step: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped[User] = relationship(back_populates="analysis_tasks")
    resume: Mapped[Resume] = relationship(back_populates="analysis_tasks")
    job: Mapped[Job] = relationship(back_populates="analysis_tasks")
    report: Mapped[AnalysisReport | None] = relationship(back_populates="task")

    __table_args__ = (
        Index("ix_analysis_tasks_user_id", "user_id"),
        Index("ix_analysis_tasks_status", "status"),
        Index("ix_analysis_tasks_created_at", "created_at"),
    )


class AnalysisReport(Base):
    __tablename__ = "analysis_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("analysis_tasks.id"), nullable=False
    )
    resume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("resumes.id"), nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jobs.id"), nullable=False
    )
    overall_score: Mapped[int] = mapped_column(Integer, nullable=False)
    interview_probability_min: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    interview_probability_max: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    report_json: Mapped[dict[str, Any]] = mapped_column(jsonb_type, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="analysis_reports")
    task: Mapped[AnalysisTask] = relationship(back_populates="report")
    resume: Mapped[Resume] = relationship(back_populates="analysis_reports")
    job: Mapped[Job] = relationship(back_populates="analysis_reports")

    __table_args__ = (
        Index("ix_analysis_reports_user_id", "user_id"),
        Index("ix_analysis_reports_created_at", "created_at"),
    )


class JobMarketSnapshot(Base):
    __tablename__ = "job_market_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    target_role: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(jsonb_type, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now()
    )

    __table_args__ = (Index("ix_job_market_snapshots_created_at", "created_at"),)


class ExperienceDocument(Base):
    __tablename__ = "experience_documents"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    source_type: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now()
    )

    user: Mapped[User | None] = relationship(back_populates="experience_documents")
    chunks: Mapped[list[ExperienceChunk]] = relationship(back_populates="document")

    __table_args__ = (
        Index("ix_experience_documents_user_id", "user_id"),
        Index("ix_experience_documents_source_type", "source_type"),
        Index("ix_experience_documents_created_at", "created_at"),
    )


class ExperienceChunk(Base):
    __tablename__ = "experience_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("experience_documents.id"), nullable=False
    )
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[str | None] = mapped_column(Vector(), nullable=True)
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata", jsonb_type, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now()
    )

    document: Mapped[ExperienceDocument] = relationship(back_populates="chunks")

    __table_args__ = (
        Index("ix_experience_chunks_document_id", "document_id"),
        Index("ix_experience_chunks_created_at", "created_at"),
        Index("ix_experience_chunks_metadata", "metadata", postgresql_using="gin"),
        Index(
            "ix_experience_chunks_embedding_hnsw",
            "embedding",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_using="hnsw",
            postgresql_where=text("embedding IS NOT NULL"),
        ),
    )


class UserApplication(TimestampMixin, Base):
    __tablename__ = "user_applications"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    resume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("resumes.id"), nullable=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("jobs.id"), nullable=True
    )
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    role_title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    applied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped[User] = relationship(back_populates="applications")
    resume: Mapped[Resume | None] = relationship(back_populates="applications")
    job: Mapped[Job | None] = relationship(back_populates="applications")

    __table_args__ = (
        Index("ix_user_applications_user_id", "user_id"),
        Index("ix_user_applications_status", "status"),
        Index("ix_user_applications_created_at", "created_at"),
    )
