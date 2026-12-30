"""Pydantic response contracts for governed source artifacts.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
)


class SourceResponse(BaseModel):
    """Describe the API response returned for source response."""

    model_config = ConfigDict(from_attributes=True)


class SourceCategoryResponse(SourceResponse):
    """Return source category data through the API."""

    id: UUID
    category_key: str
    label: str
    description: str
    allowed_extensions: list[str]
    requires_human_review: bool
    active: bool


class ArtifactObjectResponse(SourceResponse):
    """Return artifact object data through the API."""

    id: UUID
    blob_version_id: str
    checksum_sha256: str
    content_type: str
    size_bytes: int
    storage_status: ArtifactStorageStatus
    created_at: datetime


class PreviewSheet(SourceResponse):
    """Bounded display cells, keeping the position of every blank."""

    name: str
    columns: list[str]
    rows: list[list[str]]
    truncated: bool


class ArtifactPreview(SourceResponse):
    """Inert document text and optional worksheet data for the Files panel."""

    text: str
    sheets: list[PreviewSheet] | None = None


class ArtifactResponse(SourceResponse):
    """Return artifact data through the API."""

    id: UUID
    system_id: UUID
    introduced_in_version_id: UUID
    source_category: SourceCategoryResponse | None
    created_by_id: UUID
    kind: str
    ingestion_method: str
    original_filename: str | None
    media_type: str | None
    file_extension: str | None
    scan_status: ArtifactScanStatus
    extraction_status: ArtifactExtractionStatus
    artifact_revision: int
    classification: ArtifactClassification
    uploaded_at: datetime
    current_object: ArtifactObjectResponse
    context_refresh_run_id: UUID | None = None
    superseded: bool = False
    is_attachment: bool = False
    removal_pending: bool = False


class DocumentRemovalResponse(SourceResponse):
    """Identify the retired upload or the Context review required to retire it."""

    artifact_id: UUID
    context_refresh_run_id: UUID | None = None
