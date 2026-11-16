"""Exact immutable inputs covered by a human approval decision.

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


class ApprovalInput(Base):
    """Pin an approval to an exact artifact object and content hash.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        approval_id: Identifier of the related approval.
        artifact_id: Identifier of the related artifact.
        artifact_object_id: Identifier of the related artifact object.
        input_role: Role the artifact played in the approved input set.
        input_hash: Hash of the exact approved input content.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "approval_inputs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=False)
    approval_id = Column(GUID(), ForeignKey("approvals.id"), nullable=False)
    artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=False)
    artifact_object_id = Column(
        GUID(), ForeignKey("artifact_objects.id"), nullable=True
    )
    input_role = Column(String(40), nullable=False)
    input_hash = Column(CHAR(64), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        ForeignKeyConstraint(
            ["approval_id", "system_id"],
            ["approvals.id", "approvals.system_id"],
            name="fk_approval_inputs_approval_system",
        ),
        ForeignKeyConstraint(
            ["artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_approval_inputs_artifact_system",
        ),
        ForeignKeyConstraint(
            ["artifact_object_id", "artifact_id"],
            ["artifact_objects.id", "artifact_objects.artifact_id"],
            name="fk_approval_inputs_object_artifact",
        ),
        UniqueConstraint(
            "approval_id",
            "input_role",
            "artifact_id",
            "input_hash",
            name="uq_approval_inputs_exact_input",
        ),
        Index("ix_approval_inputs_artifact_object_id", "artifact_object_id"),
        Index("ix_approval_inputs_system_id", "system_id"),
        CheckConstraint(
            "length(input_hash) = 64", name="ck_approval_inputs_input_hash"
        ),
    )
