"""Frozen candidate and evidence package presented for independent review.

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
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class CodeReviewPackage(Base):
    """Freeze a candidate, diff, hashes, and evidence for independent review.

    Attributes:
        id: Unique identifier for this record.
        run_id: Run to which this record belongs.
        candidate_id: Identifier of the related candidate.
        diff_artifact_id: Identifier of the related diff artifact.
        evidence_artifact_id: Identifier of the related evidence artifact.
        candidate_sha: Repository commit produced by the code run.
        diff_sha256: SHA-256 hash of the frozen diff artifact.
        unresolved_items: Review findings still requiring resolution.
        status: Current lifecycle state of the record.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "code_review_packages"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    run_id = Column(GUID(), ForeignKey("code_runs.id"), nullable=False)
    candidate_id = Column(GUID(), ForeignKey("delivery_candidates.id"), nullable=True)
    diff_artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=False)
    evidence_artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=False)
    candidate_sha = Column(String(64), nullable=True)
    diff_sha256 = Column(CHAR(64), nullable=False)
    unresolved_items = Column(Text, nullable=True)
    status = Column(String(24), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        ForeignKeyConstraint(
            ["candidate_id", "run_id"],
            ["delivery_candidates.id", "delivery_candidates.code_run_id"],
            name="fk_code_review_packages_candidate_run",
        ),
        UniqueConstraint(
            "run_id", "diff_sha256", name="uq_code_review_packages_run_diff"
        ),
        Index("ix_code_review_packages_run_status", "run_id", "status"),
        Index("ix_code_review_packages_candidate_id", "candidate_id"),
        CheckConstraint(
            "candidate_sha IS NULL OR length(candidate_sha) IN (40, 64)",
            name="ck_code_review_packages_candidate_sha",
        ),
        CheckConstraint(
            "status IN ('ready','approved','changes_requested','rejected',"
            "'superseded')",
            name="ck_code_review_packages_status",
        ),
    )
