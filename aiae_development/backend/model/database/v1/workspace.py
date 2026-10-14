"""Regional workspace boundaries for AIAE systems."""

import uuid

from sqlalchemy import Column, Index, String

from model.database.v1.base import GUID, Base


class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_key = Column(String(80), nullable=False, unique=True)
    region_code = Column(String(16), nullable=False)
    environment = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False)

    __table_args__ = (
        Index(
            "ix_workspaces_region_environment_status",
            "region_code",
            "environment",
            "status",
        ),
    )
