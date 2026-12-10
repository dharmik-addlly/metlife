"""Shared string enums for the AIAE foundation APIs.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""

from enum import StrEnum


class AuthMode(StrEnum):
    """List the supported values for auth mode."""

    DEVELOPMENT = "development"
    PASSWORD = "password"
    ENTRA = "entra"


class UserStatus(StrEnum):
    """List the supported values for user status."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DISABLED = "disabled"


class WorkspaceStatus(StrEnum):
    """List the supported values for workspace status."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class AssignmentStatus(StrEnum):
    """List the supported values for assignment status."""

    PENDING = "pending"
    ACTIVE = "active"
    REVOKED = "revoked"


class RoleKey(StrEnum):
    """List the supported values for role key."""

    WORKSPACE_ADMIN = "workspace_admin"
    PROJECT_OWNER = "project_owner"
    BUSINESS_OWNER = "business_owner"
    DATA_OWNER = "data_owner"
    TECHNICAL_OWNER = "technical_owner"
    QA_LEAD = "qa_lead"
    REVIEWER = "reviewer"
    OPERATIONS_OWNER = "operations_owner"


class SystemStatus(StrEnum):
    """List the supported values for system status."""

    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"
    DELETED = "deleted"


class LifecycleStage(StrEnum):
    """List the supported values for lifecycle stage."""

    INTAKE = "intake"
    CONTEXT = "context"
    REQUIREMENTS = "requirements"
    DATA_DESIGN = "data_design"
    SOLUTION_DESIGN = "solution_design"
    TEST_CASES = "test_cases"
    INTERACTIVE_PROTOTYPE = "interactive_prototype"
    SYNTHETIC_DATA = "synthetic_data"
    PLANNING = "planning"
    BUILD = "build"
    TEST = "test"
    UAT = "uat"
    RELEASE = "release"
    LIVE = "live"
    MONITORING = "monitoring"


class SystemVersionStatus(StrEnum):
    """List the supported values for system version status."""

    DRAFT = "draft"
    REVIEW = "review"
    APPROVED = "approved"
    RELEASED = "released"
    SUPERSEDED = "superseded"


class ConversationStatus(StrEnum):
    """List the supported values for conversation status."""

    OPEN = "open"
    RESOLVED = "resolved"


class MessageSenderType(StrEnum):
    """List the supported values for message sender type."""

    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class MessageKind(StrEnum):
    """List the supported values for message kind."""

    COMMENT = "comment"
    CLARIFICATION_QUESTION = "clarification_question"
    CLARIFICATION_ANSWER = "clarification_answer"
    AGENT_RESPONSE = "agent_response"
    UNDERSTANDING = "understanding"


class QuestionAnswerMode(StrEnum):
    """List the supported values for question answer mode."""

    SINGLE_CHOICE = "single_choice"
    MULTIPLE_CHOICE = "multiple_choice"
    FREE_TEXT = "free_text"


class ApprovalStatus(StrEnum):
    """List the supported values for approval status."""

    PENDING = "pending"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    REJECTED = "rejected"
    INVALIDATED = "invalidated"


class ReviewGate(StrEnum):
    """Identify the independently configurable human reviews in the lifecycle."""

    CONTEXT = "context"
    REQUIREMENTS = "requirements"
    DATA_MAPPING = "data_mapping"
    DATA_FLOW = "data_flow"
    DATA_MODEL = "data_model"
    ARCHITECTURE = "architecture"
    TEST_CASES = "test_cases"
    PROTOTYPE = "prototype"
    SYNTHETIC_DATA = "synthetic_data"
    IMPLEMENTATION_PLANNING = "implementation_planning"
    BUILD = "build"
    FINAL_TESTS = "final_tests"


class ContextDecision(StrEnum):
    """List the supported values for context decision."""

    APPROVE = "approve"
    REQUEST_CHANGES = "request_changes"


class ArtifactClassification(StrEnum):
    """List the supported values for artifact classification."""

    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"

    @classmethod
    def most_restrictive(
        cls, *values: ArtifactClassification
    ) -> ArtifactClassification:
        """Keep the strongest input classification, defaulting to internal."""
        rank = {cls.INTERNAL: 0, cls.CONFIDENTIAL: 1, cls.RESTRICTED: 2}
        return max(values, key=rank.__getitem__, default=cls.INTERNAL)


class ArtifactScanStatus(StrEnum):
    """List the supported values for artifact scan status."""

    NOT_SCANNED = "not_scanned"
    CLEAN = "clean"
    REJECTED = "rejected"


class ArtifactExtractionStatus(StrEnum):
    """List the supported values for artifact extraction status."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETE = "complete"
    FAILED = "failed"


class ArtifactStorageStatus(StrEnum):
    """List the supported values for artifact storage status."""

    AVAILABLE = "available"
    QUARANTINED = "quarantined"
    DELETED = "deleted"
