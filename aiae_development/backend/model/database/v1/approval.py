"""Human decisions for exact versions and lifecycle gates.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)

from model.database.v1.base import GUID, Base, _utcnow


class Approval(Base):
    """Store one approval record in the regional database."""

    __tablename__ = "approvals"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    approval_group_id = Column(GUID(), nullable=False)
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_approvals_system_id_systems"),
        nullable=False,
    )
    system_version_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_approvals_system_version_id_system_versions",
        ),
        nullable=False,
    )
    gate_key = Column(String(40), nullable=False)
    subject_type = Column(String(40), nullable=False)
    subject_id = Column(GUID(), nullable=False)
    required_role_key = Column(String(40), nullable=False)
    approver_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_approvals_approver_id_users"),
        nullable=True,
    )
    evidence_artifact_id = Column(
        GUID(),
        ForeignKey(
            "artifacts.id",
            name="fk_approvals_evidence_artifact_id_artifacts",
        ),
        nullable=True,
    )
    authority_assignment_id = Column(
        GUID(), ForeignKey("access_assignments.id"), nullable=True
    )
    requested_by_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_approvals_requested_by_id_users"),
        nullable=False,
    )
    status = Column(String(24), nullable=False)
    subject_hash = Column(CHAR(64), nullable=True)
    input_fingerprint = Column(CHAR(64), nullable=True)
    scope_text = Column(Text, nullable=True)
    conditions_text = Column(Text, nullable=True)
    decision_revision = Column(Integer, nullable=False, default=1)
    comment = Column(Text, nullable=True)
    requested_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    valid_from = Column(DateTime(timezone=True), nullable=True)
    valid_until = Column(DateTime(timezone=True), nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    invalidated_at = Column(DateTime(timezone=True), nullable=True)
    superseded_by_id = Column(GUID(), ForeignKey("approvals.id"), nullable=True)

    __table_args__ = (
        UniqueConstraint("id", "system_id", name="uq_approvals_id_system"),
        ForeignKeyConstraint(
            ["system_version_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_approvals_version_system",
        ),
        ForeignKeyConstraint(
            ["evidence_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_approvals_evidence_artifact_system",
        ),
        Index(
            "ix_approvals_version_gate_status",
            "system_version_id",
            "gate_key",
            "status",
        ),
        Index("ix_approvals_approver_status", "approver_id", "status"),
        Index("ix_approvals_group_id", "approval_group_id"),
        Index("ix_approvals_validity", "status", "valid_until"),
        Index(
            "ix_approvals_pending_gate",
            "system_id",
            "system_version_id",
            "gate_key",
            "requested_at",
            postgresql_where=text("status = 'pending'"),
        ),
        CheckConstraint(
            "status IN "
            "('pending','approved','changes_requested','rejected','invalidated')",
            name="ck_approvals_status",
        ),
        CheckConstraint(
            "decision_revision >= 1", name="ck_approvals_decision_revision"
        ),
        CheckConstraint(
            "valid_until IS NULL OR valid_from IS NULL OR valid_until > valid_from",
            name="ck_approvals_validity",
        ),
        CheckConstraint(
            "decided_at IS NULL OR decided_at >= requested_at",
            name="ck_approvals_decision_time",
        ),
    )
