"""Central AIAE model registry used by application code and Alembic.

This module marks the v1 package and exposes its supported public interface to
callers.
"""

from model.database.v1.access_assignment import AccessAssignment
from model.database.v1.agent_head import AgentHead
from model.database.v1.agent_run import AgentRun, AgentRunEvent
from model.database.v1.approval import Approval
from model.database.v1.approval_input import ApprovalInput
from model.database.v1.artifact import Artifact
from model.database.v1.artifact_change_request import ArtifactChangeRequest
from model.database.v1.artifact_object import ArtifactObject
from model.database.v1.audit_event import AuditEvent
from model.database.v1.base import GUID, Base
from model.database.v1.code_check_result import CodeCheckResult
from model.database.v1.code_file_change import CodeFileChange
from model.database.v1.code_run import CodeRun, CodeRunEvent
from model.database.v1.conversation import Conversation
from model.database.v1.evidence_link import EvidenceLink
from model.database.v1.execution import Execution
from model.database.v1.execution_operation import ExecutionOperation
from model.database.v1.github import (
    GitHubAuthFlow,
    GitHubConnection,
    GitHubWebhookDelivery,
)
from model.database.v1.github_delivery import GitHubDelivery
from model.database.v1.governance import DataRetentionPolicy, ManagedResource
from model.database.v1.lifecycle_budget import LifecycleBudget
from model.database.v1.message import Message
from model.database.v1.notification import Notification, NotificationOutbox
from model.database.v1.refresh_session import RefreshSession
from model.database.v1.requirement_draft_item import RequirementDraftItem
from model.database.v1.source_category import SourceCategory
from model.database.v1.system import System
from model.database.v1.system_version import SystemVersion
from model.database.v1.user import User
from model.database.v1.work_item import WorkItem
from model.database.v1.work_item_dependency import WorkItemDependency
from model.database.v1.workspace import Workspace

CODE_CHANGE_TABLE_NAMES = (
    "code_runs",
    "code_run_events",
    "code_file_changes",
    "code_check_results",
)

AGENT_RUN_TABLE_NAMES = (
    "agent_heads",
    "lifecycle_budgets",
    "agent_runs",
    "agent_run_events",
)

DELIVERY_CONTROL_TABLE_NAMES = (
    "work_item_dependencies",
    "approval_inputs",
    "execution_operations",
    "data_retention_policies",
    "managed_resources",
)

GITHUB_TABLE_NAMES = (
    "github_deliveries",
    "github_connections",
    "github_auth_flows",
    "github_webhook_deliveries",
)

AIAE_TABLE_NAMES = (
    *GITHUB_TABLE_NAMES,
    "notifications",
    "notification_outbox",
    "users",
    "refresh_sessions",
    "workspaces",
    "access_assignments",
    "systems",
    "system_versions",
    "conversations",
    *AGENT_RUN_TABLE_NAMES,
    *CODE_CHANGE_TABLE_NAMES,
    "messages",
    "work_items",
    "work_item_dependencies",
    "approvals",
    "approval_inputs",
    "source_categories",
    "artifacts",
    "artifact_objects",
    "artifact_change_requests",
    "requirement_draft_items",
    "evidence_links",
    "executions",
    "execution_operations",
    "audit_events",
    "data_retention_policies",
    "managed_resources",
)

LANGGRAPH_TABLE_NAMES = (
    "checkpoint_migrations",
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
)

EXTERNAL_STORAGE_BOUNDARIES = ("blob_storage",)

__all__ = [
    "Notification",
    "NotificationOutbox",
    "RefreshSession",
    "GITHUB_TABLE_NAMES",
    "GitHubConnection",
    "GitHubDelivery",
    "GitHubAuthFlow",
    "GitHubWebhookDelivery",
    "AIAE_TABLE_NAMES",
    "AGENT_RUN_TABLE_NAMES",
    "CODE_CHANGE_TABLE_NAMES",
    "DELIVERY_CONTROL_TABLE_NAMES",
    "EXTERNAL_STORAGE_BOUNDARIES",
    "LANGGRAPH_TABLE_NAMES",
    "AccessAssignment",
    "AgentHead",
    "LifecycleBudget",
    "AgentRun",
    "AgentRunEvent",
    "Approval",
    "ApprovalInput",
    "Artifact",
    "ArtifactChangeRequest",
    "RequirementDraftItem",
    "ArtifactObject",
    "AuditEvent",
    "Base",
    "Conversation",
    "DataRetentionPolicy",
    "CodeRun",
    "CodeRunEvent",
    "CodeFileChange",
    "CodeCheckResult",
    "EvidenceLink",
    "Execution",
    "ExecutionOperation",
    "GUID",
    "Message",
    "ManagedResource",
    "SourceCategory",
    "System",
    "SystemVersion",
    "User",
    "WorkItem",
    "WorkItemDependency",
    "Workspace",
]
