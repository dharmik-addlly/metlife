"""Durable, version-bound code change runs and their ordered evidence events."""

import uuid

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class CodeRun(Base):
    __tablename__ = "code_runs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=False)
    system_version_id = Column(GUID(), ForeignKey("system_versions.id"), nullable=False)
    context_package_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=False)
    created_by_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    repo_path = Column(Text, nullable=False)
    base_sha = Column(String(40), nullable=False)
    worktree_path = Column(Text, nullable=True)
    state = Column(String(32), nullable=False)
    intent = Column(Text, nullable=False)
    plan = Column(JSON, nullable=False)
    plan_hash = Column(String(64), nullable=False)
    allowed_paths = Column(JSON, nullable=False)
    check_commands = Column(JSON, nullable=False)
    event_sequence = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index("ix_code_runs_system_version", "system_id", "system_version_id"),
    )


class CodeRunEvent(Base):
    __tablename__ = "code_run_events"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    run_id = Column(GUID(), ForeignKey("code_runs.id"), nullable=False)
    sequence = Column(Integer, nullable=False)
    event_type = Column(String(48), nullable=False)
    payload = Column(JSON, nullable=False)
    actor_id = Column(GUID(), ForeignKey("users.id"), nullable=True)
    correlation_id = Column(GUID(), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("run_id", "sequence", name="uq_code_run_events_sequence"),
        Index("ix_code_run_events_run_created", "run_id", "created_at"),
    )
