"""Owner-approved retention policy and governed resource lifecycle records.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    Boolean,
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


class DataRetentionPolicy(Base):
    """Define an approved retention rule for one workspace record type.

    Attributes:
        id: Unique identifier for this record.
        workspace_id: Identifier of the related workspace.
        record_type: Record category governed by the retention policy.
        version: Revision of the policy or contract.
        retention_days: Required retention duration in days.
        disposition: Action required when retention expires.
        legal_basis: Authority supporting the retention rule.
        approved_by_id: User who approved the policy.
        status: Current lifecycle state of the record.
        effective_from: Time when the policy becomes effective.
        effective_until: Time when the policy stops applying.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "data_retention_policies"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(GUID(), ForeignKey("workspaces.id"), nullable=False)
    record_type = Column(String(80), nullable=False)
    version = Column(Integer, nullable=False)
    retention_days = Column(Integer, nullable=False)
    disposition = Column(String(24), nullable=False)
    legal_basis = Column(Text, nullable=False)
    approved_by_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    status = Column(String(20), nullable=False)
    effective_from = Column(DateTime(timezone=True), nullable=False)
    effective_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "id", "workspace_id", name="uq_data_retention_policies_id_workspace"
        ),
        UniqueConstraint(
            "workspace_id",
            "record_type",
            "version",
            name="uq_data_retention_policies_version",
        ),
        CheckConstraint("version >= 1", name="ck_data_retention_policies_version"),
        CheckConstraint("retention_days >= 0", name="ck_data_retention_policies_days"),
        CheckConstraint(
            "disposition IN ('review','archive','delete','retain')",
            name="ck_data_retention_policies_disposition",
        ),
        CheckConstraint(
            "status IN ('draft','approved','superseded','retired')",
            name="ck_data_retention_policies_status",
        ),
        CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from",
            name="ck_data_retention_policies_effective_time",
        ),
        Index(
            "ix_data_retention_policies_workspace_status",
            "workspace_id",
            "status",
        ),
    )


class ManagedResource(Base):
    """Track an external resource's retention, review, and deletion lifecycle.

    Attributes:
        id: Unique identifier for this record.
        workspace_id: Identifier of the related workspace.
        system_id: Identifier of the related system.
        execution_id: Identifier of the related execution.
        integration_id: Identifier of the related integration.
        retention_policy_id: Identifier of the related retention policy.
        resource_type: Kind of external resource being governed.
        resource_ref: Provider reference for the governed resource.
        isolation_scope: Security boundary isolating the resource.
        lifecycle_state: Current governed resource lifecycle state.
        legal_hold: Whether legal hold prevents deletion.
        retention_until: Earliest time at which retention permits deletion.
        review_due_at: Timestamp when governance review is due.
        deletion_approval_id: Identifier of the related deletion approval.
        evidence_artifact_id: Identifier of the related evidence artifact.
        last_verified_at: Timestamp of the most recent verification.
        created_at: Timestamp when the record was created.
        updated_at: Timestamp when the record was last updated.
    """

    __tablename__ = "managed_resources"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(GUID(), ForeignKey("workspaces.id"), nullable=False)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=False)
    execution_id = Column(GUID(), ForeignKey("executions.id"), nullable=True)
    integration_id = Column(GUID(), ForeignKey("integrations.id"), nullable=True)
    retention_policy_id = Column(
        GUID(), ForeignKey("data_retention_policies.id"), nullable=False
    )
    resource_type = Column(String(40), nullable=False)
    resource_ref = Column(Text, nullable=False)
    isolation_scope = Column(String(16), nullable=False)
    lifecycle_state = Column(String(24), nullable=False)
    legal_hold = Column(Boolean, nullable=False, default=False)
    retention_until = Column(DateTime(timezone=True), nullable=True)
    review_due_at = Column(DateTime(timezone=True), nullable=False)
    deletion_approval_id = Column(GUID(), ForeignKey("approvals.id"), nullable=True)
    evidence_artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        ForeignKeyConstraint(
            ["system_id", "workspace_id"],
            ["systems.id", "systems.workspace_id"],
            name="fk_managed_resources_system_workspace",
        ),
        ForeignKeyConstraint(
            ["retention_policy_id", "workspace_id"],
            ["data_retention_policies.id", "data_retention_policies.workspace_id"],
            name="fk_managed_resources_policy_workspace",
        ),
        ForeignKeyConstraint(
            ["execution_id", "system_id"],
            ["executions.id", "executions.system_id"],
            name="fk_managed_resources_execution_system",
        ),
        ForeignKeyConstraint(
            ["integration_id", "system_id"],
            ["integrations.id", "integrations.system_id"],
            name="fk_managed_resources_integration_system",
        ),
        ForeignKeyConstraint(
            ["deletion_approval_id", "system_id"],
            ["approvals.id", "approvals.system_id"],
            name="fk_managed_resources_deletion_approval_system",
        ),
        ForeignKeyConstraint(
            ["evidence_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_managed_resources_evidence_artifact_system",
        ),
        UniqueConstraint(
            "system_id", "resource_ref", name="uq_managed_resources_system_ref"
        ),
        CheckConstraint(
            "isolation_scope IN ('shared','dedicated')",
            name="ck_managed_resources_isolation",
        ),
        CheckConstraint(
            "lifecycle_state IN "
            "('requested','active','paused','retained','deletion_pending','deleted')",
            name="ck_managed_resources_state",
        ),
        CheckConstraint(
            "lifecycle_state <> 'deleted' OR "
            "(deletion_approval_id IS NOT NULL AND evidence_artifact_id IS NOT NULL "
            "AND last_verified_at IS NOT NULL AND legal_hold = false)",
            name="ck_managed_resources_deletion",
        ),
        CheckConstraint("updated_at >= created_at", name="ck_managed_resources_time"),
        Index("ix_managed_resources_state_review", "lifecycle_state", "review_due_at"),
        Index("ix_managed_resources_retention_until", "retention_until"),
        Index(
            "ix_managed_resources_review_due",
            "review_due_at",
            postgresql_where=text("lifecycle_state <> 'deleted'"),
        ),
    )
