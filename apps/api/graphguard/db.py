from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    config_hash: Mapped[str] = mapped_column(String(64))
    active_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Repository(Base):
    __tablename__ = "repositories"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    slug: Mapped[str] = mapped_column(String(128))
    path: Mapped[str] = mapped_column(Text)
    service: Mapped[str] = mapped_column(String(128))
    __table_args__ = (UniqueConstraint("workspace_id", "slug"),)


class WorkspaceSnapshot(Base):
    __tablename__ = "workspace_snapshots"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    config_hash: Mapped[str] = mapped_column(String(64))
    extractor_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RepositorySnapshot(Base):
    __tablename__ = "repository_snapshots"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    repository_id: Mapped[str] = mapped_column(ForeignKey("repositories.id"), index=True)
    commit_id: Mapped[str] = mapped_column(String(64))
    dirty_at_index: Mapped[bool] = mapped_column(Boolean)
    __table_args__ = (UniqueConstraint("workspace_snapshot_id", "repository_id"),)


class SourceFile(Base):
    __tablename__ = "source_files"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    repository_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("repository_snapshots.id"), index=True
    )
    path: Mapped[str] = mapped_column(Text)
    blob_id: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    line_count: Mapped[int] = mapped_column(Integer)
    __table_args__ = (UniqueConstraint("repository_snapshot_id", "path"),)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    file_id: Mapped[str | None] = mapped_column(
        ForeignKey("source_files.id"), index=True, nullable=True
    )
    start_line: Mapped[int] = mapped_column(Integer)
    end_line: Mapped[int] = mapped_column(Integer)
    extractor_rule: Mapped[str] = mapped_column(String(128))
    extractor_version: Mapped[str] = mapped_column(String(32))
    origin_kind: Mapped[str] = mapped_column(String(32))
    config_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    config_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    config_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    __table_args__ = (
        Index("ix_evidence_file_lines", "file_id", "start_line", "end_line"),
        CheckConstraint(
            "(origin_kind = 'source' AND file_id IS NOT NULL) OR (origin_kind <> 'source' AND config_hash IS NOT NULL)",
            name="evidence_origin_valid",
        ),
    )


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    state: Mapped[str] = mapped_column(String(16))
    snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class GraphNode(Base):
    __tablename__ = "graph_nodes"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    file_id: Mapped[str | None] = mapped_column(ForeignKey("source_files.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(32))
    canonical_name: Mapped[str] = mapped_column(Text)
    evidence_id: Mapped[str | None] = mapped_column(ForeignKey("evidence.id"), nullable=True)
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)


class GraphEdge(Base):
    __tablename__ = "graph_edges"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    source_id: Mapped[str] = mapped_column(ForeignKey("graph_nodes.id"), index=True)
    target_id: Mapped[str] = mapped_column(ForeignKey("graph_nodes.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    resolution_status: Mapped[str] = mapped_column(String(32))
    extractor_rule: Mapped[str] = mapped_column(String(128))
    evidence_ids: Mapped[list[str]] = mapped_column(JSON)


class UnresolvedReference(Base):
    __tablename__ = "unresolved_references"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    file_id: Mapped[str] = mapped_column(ForeignKey("source_files.id"))
    kind: Mapped[str] = mapped_column(String(32))
    value: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(128))
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"))


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    file_id: Mapped[str] = mapped_column(ForeignKey("source_files.id"), index=True)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"))
    repository_id: Mapped[str | None] = mapped_column(
        ForeignKey("repositories.id"), index=True, nullable=True
    )
    symbol_id: Mapped[str | None] = mapped_column(
        ForeignKey("graph_nodes.id"), index=True, nullable=True
    )
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    identifiers: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    parent_scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_line: Mapped[int] = mapped_column(Integer)
    end_line: Mapped[int] = mapped_column(Integer)
    search_text: Mapped[str] = mapped_column(Text)


class RetrievalRun(Base):
    __tablename__ = "retrieval_runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    issue_hash: Mapped[str] = mapped_column(String(64))
    settings_hash: Mapped[str] = mapped_column(String(64))
    results: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EvidenceBundle(Base):
    __tablename__ = "evidence_bundles"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    retrieval_run_id: Mapped[str] = mapped_column(ForeignKey("retrieval_runs.id"), index=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    mode: Mapped[str] = mapped_column(String(16))
    aliases: Mapped[dict] = mapped_column(JSON)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON)
    rendered_input_hash: Mapped[str] = mapped_column(String(64))
    accounting: Mapped[dict] = mapped_column(JSON)
    rendered_input: Mapped[str | None] = mapped_column(Text, nullable=True)


class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    evidence_bundle_id: Mapped[str] = mapped_column(ForeignKey("evidence_bundles.id"), index=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    provider: Mapped[str] = mapped_column(String(128))
    payload: Mapped[dict] = mapped_column(JSON)
    usage: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlanningRun(Base):
    __tablename__ = "planning_runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    initial_bundle_id: Mapped[str] = mapped_column(ForeignKey("evidence_bundles.id"), index=True)
    final_bundle_id: Mapped[str | None] = mapped_column(ForeignKey("evidence_bundles.id"), nullable=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(ForeignKey("workspace_snapshots.id"), index=True)
    plan_id: Mapped[str | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    provider: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(24))
    attempts: Mapped[list[dict]] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ValidationResult(Base):
    __tablename__ = "validation_results"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id"), index=True)
    workspace_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("workspace_snapshots.id"), index=True
    )
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
