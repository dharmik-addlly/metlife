"""Stable defaults and event names for the foundation lifecycle.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""

from pathlib import Path

DEFAULT_WORKSPACE_KEY = "india"
DEFAULT_REGION_CODE = "IN"
DEFAULT_ENVIRONMENT = "development"
DEFAULT_ARTIFACT_STORAGE_ROOT = Path(".data/artifacts")
DEFAULT_MAX_ARTIFACT_SIZE_BYTES = 25 * 1024 * 1024
DEFAULT_ARTIFACT_STREAM_CHUNK_BYTES = 64 * 1024

DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 100
PROJECT_CONVERSATION_VIEW_KEY = "project-conversation"
SEPARATE_CONVERSATION_VIEW_KEY = "project-conversation:separate"
MAX_CONVERSATION_SECTION_KIND_LENGTH = 80
MAX_CONVERSATION_VIEW_KEY_LENGTH = (
    len(PROJECT_CONVERSATION_VIEW_KEY) + 1 + MAX_CONVERSATION_SECTION_KIND_LENGTH
)
REQUIREMENT_CHANGE_VIEW_PREFIX = "cr-"
REQUIREMENT_DRAFT_VIEW_PREFIX = "rd-"
MAX_MESSAGE_BODY_LENGTH = 10_000
MAX_WORK_ITEM_TITLE_LENGTH = 240
MAX_QUESTION_SUGGESTED_ANSWERS = 7

EVENT_WORKSPACE_SEEDED = "workspace.seeded"
EVENT_WORKSPACE_MEMBER_ADDED = "workspace.member_added"
EVENT_WORKSPACE_MEMBER_UPDATED = "workspace.member_updated"
EVENT_WORKSPACE_MEMBER_REACTIVATED = "workspace.member_reactivated"
EVENT_WORKSPACE_MEMBER_REVOKED = "workspace.member_revoked"
EVENT_SYSTEM_CREATED = "system.created"
EVENT_SYSTEM_UPDATED = "system.updated"
EVENT_SYSTEM_MEMBER_ADDED = "system.member_added"
EVENT_SYSTEM_MEMBER_REACTIVATED = "system.member_reactivated"
EVENT_SYSTEM_VERSION_CREATED = "system.version_created"
EVENT_SYSTEM_VERSION_ACTIVATED = "system.version_activated"
EVENT_ARTIFACT_UPLOADED = "artifact.uploaded"
EVENT_ARTIFACT_REMOVED = "artifact.removed"
EVENT_ARTIFACT_REMOVAL_REQUESTED = "artifact.removal_requested"
EVENT_ARTIFACT_SCAN_PASSED = "artifact.scan_passed"
EVENT_CONVERSATION_CREATED = "conversation.created"
EVENT_CONVERSATION_MESSAGE_CREATED = "conversation.message_created"
EVENT_CONVERSATION_RESOLVED = "conversation.resolved"
EVENT_CONVERSATION_REOPENED = "conversation.reopened"
EVENT_CLARIFICATION_BATCH_CREATED = "context.clarification_batch_created"
EVENT_CLARIFICATION_ANSWERS_SUBMITTED = "context.clarification_answers_submitted"
EVENT_CONTEXT_PACKAGE_CREATED = "context.package_created"
EVENT_CONTEXT_DECISION_RECORDED = "context.decision_recorded"
EVENT_REQUIREMENTS_BASELINE_CREATED = "requirements.baseline_created"
EVENT_REQUIREMENTS_CASES_CREATED = "requirements.cases_created"
EVENT_REQUIREMENTS_DECISION_RECORDED = "requirements.decision_recorded"
EVENT_DATA_DESIGN_ARTIFACT_CREATED = "data_design.artifact_created"
EVENT_DATA_DESIGN_DECISION_RECORDED = "data_design.decision_recorded"
