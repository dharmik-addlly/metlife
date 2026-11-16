"""Exact build candidate identity used by tests, approvals, and releases.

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
    String,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class DeliveryCandidate(Base):
    """Freeze the exact code, configuration, model, and policy for delivery.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        system_version_id: Identifier of the related system version.
        code_run_id: Identifier of the related code run.
        commit_sha: Exact source commit included in the candidate.
        image_digest: Immutable container image digest.
        config_artifact_id: Identifier of the related config artifact.
        dependency_lock_artifact_id: Identifier of the related dependency lock artifact.
        fixture_artifact_id: Identifier of the related fixture artifact.
        evaluation_set_artifact_id: Identifier of the related evaluation set artifact.
        model_version: Model version frozen into the candidate.
        prompt_version: Version of the prompt contract used.
        toolchain_version: Toolchain version used to build the candidate.
        policy_version: Governance policy version applied to the candidate.
        identity_hash: Hash of all identity-defining candidate inputs.
        status: Current lifecycle state of the record.
        created_at: Timestamp when the record was created.
        frozen_at: Timestamp when candidate identity became immutable.
        superseded_at: Timestamp when a newer candidate replaced this one.
    """

    __tablename__ = "delivery_candidates"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=False)
    system_version_id = Column(GUID(), ForeignKey("system_versions.id"), nullable=False)
    code_run_id = Column(GUID(), ForeignKey("code_runs.id"), nullable=True)
    commit_sha = Column(String(64), nullable=False)
    image_digest = Column(String(160), nullable=True)
    config_artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    dependency_lock_artifact_id = Column(
        GUID(), ForeignKey("artifacts.id"), nullable=True
    )
    fixture_artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    evaluation_set_artifact_id = Column(
        GUID(), ForeignKey("artifacts.id"), nullable=True
    )
    model_version = Column(String(120), nullable=True)
    prompt_version = Column(String(80), nullable=True)
    toolchain_version = Column(String(120), nullable=True)
    policy_version = Column(String(80), nullable=True)
    identity_hash = Column(CHAR(64), nullable=False)
    status = Column(String(24), nullable=False, default="candidate")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    frozen_at = Column(DateTime(timezone=True), nullable=True)
    superseded_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["system_version_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_delivery_candidates_version_system",
        ),
        ForeignKeyConstraint(
            ["code_run_id", "system_id"],
            ["code_runs.id", "code_runs.system_id"],
            name="fk_delivery_candidates_code_run_system",
        ),
        ForeignKeyConstraint(
            ["config_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_delivery_candidates_config_artifact_system",
        ),
        ForeignKeyConstraint(
            ["dependency_lock_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_delivery_candidates_lock_artifact_system",
        ),
        ForeignKeyConstraint(
            ["fixture_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_delivery_candidates_fixture_artifact_system",
        ),
        ForeignKeyConstraint(
            ["evaluation_set_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_delivery_candidates_evaluation_artifact_system",
        ),
        UniqueConstraint(
            "system_id", "identity_hash", name="uq_delivery_candidates_identity"
        ),
        UniqueConstraint(
            "id", "system_version_id", name="uq_delivery_candidates_id_version"
        ),
        UniqueConstraint(
            "id",
            "system_id",
            "system_version_id",
            name="uq_delivery_candidates_id_system_version",
        ),
        UniqueConstraint(
            "id", "code_run_id", name="uq_delivery_candidates_id_code_run"
        ),
        CheckConstraint(
            "length(commit_sha) IN (40, 64)", name="ck_delivery_candidates_commit_sha"
        ),
        CheckConstraint(
            "length(identity_hash) = 64", name="ck_delivery_candidates_identity_hash"
        ),
        CheckConstraint(
            "status IN ('candidate','frozen','rejected','superseded','released')",
            name="ck_delivery_candidates_status",
        ),
        CheckConstraint(
            "status NOT IN ('frozen','released') OR frozen_at IS NOT NULL",
            name="ck_delivery_candidates_frozen_at",
        ),
        Index(
            "ix_delivery_candidates_system_version_status",
            "system_id",
            "system_version_id",
            "status",
        ),
        Index("ix_delivery_candidates_code_run_id", "code_run_id"),
    )
