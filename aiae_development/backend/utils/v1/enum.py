"""Shared string enums for the AIAE foundation APIs."""

from enum import StrEnum


class AuthMode(StrEnum):
    DEVELOPMENT = "development"
    ENTRA = "entra"


class UserStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DISABLED = "disabled"


class WorkspaceStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class AssignmentStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    REVOKED = "revoked"


class RoleKey(StrEnum):
    WORKSPACE_ADMIN = "workspace_admin"
    BUSINESS_OWNER = "business_owner"
    DATA_OWNER = "data_owner"
    TECHNICAL_OWNER = "technical_owner"
    REVIEWER = "reviewer"
    OPERATIONS_OWNER = "operations_owner"


class SystemStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"


class LifecycleStage(StrEnum):
    INTAKE = "intake"
    CONTEXT = "context"
    REQUIREMENTS = "requirements"
    DATA_DESIGN = "data_design"
    SOLUTION_DESIGN = "solution_design"
    PLANNING = "planning"
    BUILD = "build"
    TEST = "test"
    UAT = "uat"
    RELEASE = "release"
    LIVE = "live"
    MONITORING = "monitoring"


class SystemVersionStatus(StrEnum):
    DRAFT = "draft"
    REVIEW = "review"
    APPROVED = "approved"
    RELEASED = "released"
    SUPERSEDED = "superseded"


class ArtifactClassification(StrEnum):
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class ArtifactScanStatus(StrEnum):
    NOT_SCANNED = "not_scanned"
    CLEAN = "clean"
    REJECTED = "rejected"


class ArtifactExtractionStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETE = "complete"
    FAILED = "failed"


class ArtifactStorageStatus(StrEnum):
    AVAILABLE = "available"
    QUARANTINED = "quarantined"
    DELETED = "deleted"
