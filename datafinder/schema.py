"""Phase 1 PostgreSQL schema."""

import os
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    Index,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (UniqueConstraint("source", "source_id"),)
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source: Mapped[str] = mapped_column(String(12))
    source_id: Mapped[str] = mapped_column(String(64))


class Revision(Base):
    __tablename__ = "revisions"
    __table_args__ = (
        UniqueConstraint("dataset_id", "ordinal"),
        CheckConstraint("ordinal > 0"),
        Index("ix_revisions_search_vector", "search_vector", postgresql_using="gin"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE")
    )
    ordinal: Mapped[int]
    content_hash: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    canonical: Mapped[dict] = mapped_column(JSONB)
    evidence: Mapped[dict] = mapped_column(JSONB)
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("datafinder_search_vector(canonical)", persisted=True)
    )


class File(Base):
    __tablename__ = "revision_files"
    __table_args__ = (CheckConstraint("byte_size >= 0 AND row_count >= 0"),)
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("revisions.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str | None]
    format: Mapped[str | None]
    byte_size: Mapped[int | None] = mapped_column(BigInteger)
    row_count: Mapped[int | None] = mapped_column(BigInteger)
    access: Mapped[str | None]


class Run(Base):
    __tablename__ = "ingestion_runs"
    __table_args__ = (
        UniqueConstraint("source", "scope"),
        CheckConstraint("request_count BETWEEN 0 AND 120"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source: Mapped[str] = mapped_column(String(12), index=True)
    scope: Mapped[str] = mapped_column(String(60))
    config: Mapped[dict] = mapped_column(JSONB)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_request_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    request_count: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(20), default="running")
    stop_reason: Mapped[str | None] = mapped_column(String(64))
    elapsed_seconds: Mapped[float] = mapped_column(default=0.0)


class Checkpoint(Base):
    __tablename__ = "checkpoints"
    run_id: Mapped[int] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="CASCADE"), primary_key=True
    )
    next_page: Mapped[int] = mapped_column(default=1)
    stop: Mapped[bool] = mapped_column(default=False)


class Outcome(Base):
    __tablename__ = "outcomes"
    __table_args__ = (
        CheckConstraint("(status = 'accepted') = (revision_id IS NOT NULL)"),
        CheckConstraint("status IN ('accepted', 'invalid', 'skipped', 'failed')"),
    )
    run_id: Mapped[int] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="CASCADE"), primary_key=True
    )
    page: Mapped[int] = mapped_column(Integer, primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str | None] = mapped_column(String(64))
    match_evidence: Mapped[dict | None] = mapped_column(JSONB)
    revision_id: Mapped[int | None] = mapped_column(ForeignKey("revisions.id"))


class Attempt(Base):
    __tablename__ = "request_attempts"
    run_id: Mapped[int] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="CASCADE"), primary_key=True
    )
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    page: Mapped[int]
    operation: Mapped[str] = mapped_column(String(12))
    source_id: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    result: Mapped[str] = mapped_column(String(64), default="unconfirmed")


class Audit(Base):
    __tablename__ = "field_audits"
    __table_args__ = (Index("ix_field_audits_revision_id", "revision_id"),)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="CASCADE"), primary_key=True
    )
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("revisions.id"), primary_key=True
    )
    checks: Mapped[dict] = mapped_column(JSONB)


class HarvestQueue(Base):
    __tablename__ = "harvest_queues"
    run_id: Mapped[int] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="CASCADE"), primary_key=True
    )
    entries: Mapped[list] = mapped_column(JSONB)
    statistics: Mapped[dict] = mapped_column(JSONB)


class Embedding(Base):
    __tablename__ = "revision_embeddings"
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("revisions.id", ondelete="CASCADE"), primary_key=True
    )
    encoder_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    model_revision: Mapped[str] = mapped_column(String(64), primary_key=True)
    input_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list] = mapped_column(Vector(384))


class ProfileAttempt(Base):
    __tablename__ = "profile_attempts"
    __table_args__ = (
        UniqueConstraint("revision_id", "file_id", "input_key", "configuration_hash"),
        CheckConstraint("status IN ('running', 'completed', 'failed', 'interrupted')"),
        CheckConstraint("(status = 'completed') = (report IS NOT NULL)"),
        Index("ix_profile_attempts_revision_id", "revision_id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("revisions.id", ondelete="CASCADE")
    )
    file_id: Mapped[str] = mapped_column(String(64))
    file_name: Mapped[str] = mapped_column(String(180))
    file_format: Mapped[str] = mapped_column(String(10))
    source_version: Mapped[str | None]
    input_key: Mapped[str] = mapped_column(String(64))
    file_sha256: Mapped[str | None] = mapped_column(String(64))
    configuration_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(15))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(40))
    report: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class ProfileGrant(Base):
    __tablename__ = "profile_grants"
    attempt_id: Mapped[int] = mapped_column(
        ForeignKey("profile_attempts.id", ondelete="CASCADE"), primary_key=True
    )
    attestation: Mapped[dict] = mapped_column(JSONB)


def engine_for(url=None, *, connect_args=None):
    url = url or os.environ.get("DATAFINDER_DATABASE_URL")
    if not url:
        raise ValueError("database_url_required")
    engine = create_engine(url, hide_parameters=True, connect_args=connect_args or {})
    if engine.dialect.name != "postgresql":
        raise ValueError("postgresql_required")
    return engine
