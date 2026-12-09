"""Human decisions for exact versions and lifecycle gates.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    CHAR,
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)

from model.database.v1.base import GUID, Base, _utcnow


class Approval(Base):
    """Capture one version-bound human gate decision and its authority.

    Attributes:
        id: Unique identifier for this record.
        approval_group_id: Identifier of the related approval group.
        system_id: Identifier of the related system.
        system_version_id: Identifier of the related system version.
        gate_key: Lifecycle gate controlled by the approval.
        subject_type: Type of record governed by the decision.
        subject_id: Identifier of the record governed by the decision.
        required_role_key: Role required to make the decision.
        approver_id: Identifier of the related approver.
        evidence_artifact_id: Identifier of the related evidence artifact.
        authority_assignment_id: Identifier of the related authority assignment.
        requested_by_id: User who requested the approval.
        status: Current state of the approval request or decision.
        subject_hash: Hash of the exact subject presented for approval.
        input_fingerprint: Hash of the complete input set covered by approval.
        scope_text: Human-readable boundary of the approval authority.
        comment: Human comment supplied with the decision.
        requested_at: Timestamp when approval was requested.
        valid_from: Time from which the decision is valid.
        valid_until: Time after which the decision is no longer valid.
        decided_at: Timestamp when the approver made the decision.
        invalidated_at: Timestamp when the decision became invalid.
        superseded_by_id: Newer approval that replaced this decision.
    """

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
    assigned_user_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_approvals_assigned_user_id_users"),
        nullable=True,
    )
    assigned_user_ids = Column(JSON(none_as_null=True), nullable=True)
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
    review_optional = Column(Boolean, nullable=False, server_default=text("false"))
    subject_hash = Column(CHAR(64), nullable=True)
    input_fingerprint = Column(CHAR(64), nullable=True)
    scope_text = Column(Text, nullable=True)
    comment = Column(Text, nullable=True)
    requested_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    valid_from = Column(DateTime(timezone=True), nullable=True)
    valid_until = Column(DateTime(timezone=True), nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    invalidated_at = Column(DateTime(timezone=True), nullable=True)
    superseded_by_id = Column(GUID(), ForeignKey("approvals.id"), nullable=True)

    @property
    def reviewer_ids(self) -> list[str]:
        """Read the version-bound reviewer pool, including legacy single reviewers."""
        if self.assigned_user_ids is not None:
            return self.assigned_user_ids
        return [str(self.assigned_user_id)] if self.assigned_user_id else []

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
        Index("ix_approvals_system_subject", "system_id", "subject_id"),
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
            "valid_until IS NULL OR valid_from IS NULL OR valid_until > valid_from",
            name="ck_approvals_validity",
        ),
        CheckConstraint(
            "decided_at IS NULL OR decided_at >= requested_at",
            name="ck_approvals_decision_time",
        ),
    )
