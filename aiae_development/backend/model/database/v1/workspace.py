"""Regional workspace boundaries for AIAE systems.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import JSON, Column, Index, String, UniqueConstraint

from model.database.v1.base import GUID, Base


class Workspace(Base):
    """Define the regional and environment boundary that owns AIAE systems.

    Attributes:
        id: Unique identifier for this record.
        workspace_key: Stable business key for the workspace.
        region_code: Region in which the workspace operates.
        environment: Deployment environment for the workspace.
        status: Current lifecycle state of the record.
    """

    __tablename__ = "workspaces"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_key = Column(String(80), nullable=False)
    region_code = Column(String(16), nullable=False)
    environment = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False)
    role_screens = Column(JSON(none_as_null=True), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "workspace_key",
            name="uq_workspaces_workspace_key",
        ),
        Index(
            "ix_workspaces_region_environment_status",
            "region_code",
            "environment",
            "status",
        ),
    )
