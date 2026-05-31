"""create experience knowledge base tables

Revision ID: 0003_experience_knowledge_base
Revises: 0002_core_data_tables
Create Date: 2026-05-31 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_experience_knowledge_base"
down_revision: str | None = "0002_core_data_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


class Vector(sa.types.UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "vector"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "experience_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("source_type", sa.String(length=100), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_experience_documents_created_at",
        "experience_documents",
        ["created_at"],
    )
    op.create_index(
        "ix_experience_documents_source_type",
        "experience_documents",
        ["source_type"],
    )
    op.create_index(
        "ix_experience_documents_user_id",
        "experience_documents",
        ["user_id"],
    )

    op.create_table(
        "experience_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["document_id"], ["experience_documents.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_experience_chunks_created_at",
        "experience_chunks",
        ["created_at"],
    )
    op.create_index(
        "ix_experience_chunks_document_id",
        "experience_chunks",
        ["document_id"],
    )
    op.create_index(
        "ix_experience_chunks_metadata",
        "experience_chunks",
        ["metadata"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_experience_chunks_embedding_hnsw",
        "experience_chunks",
        ["embedding"],
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_using="hnsw",
        postgresql_where=sa.text("embedding IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_experience_chunks_embedding_hnsw",
        table_name="experience_chunks",
        postgresql_using="hnsw",
    )
    op.drop_index("ix_experience_chunks_metadata", table_name="experience_chunks")
    op.drop_index("ix_experience_chunks_document_id", table_name="experience_chunks")
    op.drop_index("ix_experience_chunks_created_at", table_name="experience_chunks")
    op.drop_table("experience_chunks")

    op.drop_index(
        "ix_experience_documents_user_id",
        table_name="experience_documents",
    )
    op.drop_index(
        "ix_experience_documents_source_type",
        table_name="experience_documents",
    )
    op.drop_index(
        "ix_experience_documents_created_at",
        table_name="experience_documents",
    )
    op.drop_table("experience_documents")
