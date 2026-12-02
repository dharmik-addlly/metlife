"""Hash-bound file changes recorded during code runs.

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
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class CodeFileChange(Base):
    """Track one hash-bound file modification produced by a code run.

    Attributes:
        id: Unique identifier for this record.
        run_id: Run to which this record belongs.
        path: Repository-relative path of the changed file.
        change_no: Order of the file change within the run.
        expected_hash: File hash expected before applying the change.
        before_hash: File hash immediately before modification.
        after_hash: File hash after modification.
        status: Current lifecycle state of the record.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "code_file_changes"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    run_id = Column(GUID(), ForeignKey("code_runs.id"), nullable=False)
    path = Column(Text, nullable=False)
    change_no = Column(Integer, nullable=False)
    expected_hash = Column(CHAR(64), nullable=False)
    before_hash = Column(CHAR(64), nullable=False)
    after_hash = Column(CHAR(64), nullable=False)
    status = Column(String(24), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "run_id", "path", "change_no", name="uq_code_file_changes_revision"
        ),
        Index("ix_code_file_changes_run_status", "run_id", "status"),
        CheckConstraint("change_no >= 1", name="ck_code_file_changes_change_no"),
        CheckConstraint(
            "length(expected_hash) = 64 AND length(before_hash) = 64 "
            "AND length(after_hash) = 64",
            name="ck_code_file_changes_hashes",
        ),
        CheckConstraint("length(path) > 0", name="ck_code_file_changes_path"),
    )
