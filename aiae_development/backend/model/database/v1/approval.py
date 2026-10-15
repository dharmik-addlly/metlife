"""Human decisions for exact versions and lifecycle gates."""

import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Text

from model.database.v1.base import GUID, Base, _utcnow


class Approval(Base):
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
    requested_by_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_approvals_requested_by_id_users"),
        nullable=False,
    )
    status = Column(String(24), nullable=False)
    comment = Column(Text, nullable=True)
    requested_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    decided_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index(
            "ix_approvals_version_gate_status",
            "system_version_id",
            "gate_key",
            "status",
        ),
        Index("ix_approvals_approver_status", "approver_id", "status"),
        Index("ix_approvals_group_id", "approval_group_id"),
    )
