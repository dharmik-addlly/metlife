"""Central AIAE model registry used by application code and Alembic.

This module marks the v1 package and exposes its supported public interface to
callers.
"""

from model.database.v1.access_assignment import AccessAssignment
from model.database.v1.agent_run import AgentRun, AgentRunEvent
from model.database.v1.approval import Approval
from model.database.v1.approval_input import ApprovalInput
from model.database.v1.artifact import Artifact
from model.database.v1.artifact_object import ArtifactObject
from model.database.v1.audit_event import AuditEvent
from model.database.v1.base import GUID, Base
from model.database.v1.code_check_result import CodeCheckRequirement, CodeCheckResult
from model.database.v1.code_file_change import (
    CodeFileChange,
    CodeFileChangeRequirement,
)
from model.database.v1.code_review_package import CodeReviewPackage
from model.database.v1.code_run import CodeRun, CodeRunEvent
from model.database.v1.conversation import Conversation
from model.database.v1.delivery_candidate import DeliveryCandidate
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
from model.database.v1.integration import Integration
from model.database.v1.message import Message
from model.database.v1.monitoring_observation import MonitoringObservation
from model.database.v1.recommendation import Recommendation
from model.database.v1.recommendation_evidence import RecommendationEvidence
from model.database.v1.release import Release
from model.database.v1.source_category import SourceCategory
from model.database.v1.system import System
from model.database.v1.system_version import SystemVersion
from model.database.v1.test_result import TestResult
from model.database.v1.test_run import TestRun
from model.database.v1.user import User
from model.database.v1.work_item import WorkItem
from model.database.v1.work_item_dependency import WorkItemDependency
from model.database.v1.workspace import Workspace

CODE_CHANGE_TABLE_NAMES = (
    "code_runs",
    "code_run_events",
    "code_file_changes",
    "code_file_change_requirements",
    "code_check_results",
    "code_check_requirements",
    "code_review_packages",
)

AGENT_RUN_TABLE_NAMES = (
    "agent_runs",
    "agent_run_events",
)

DELIVERY_CONTROL_TABLE_NAMES = (
    "work_item_dependencies",
    "approval_inputs",
    "delivery_candidates",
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
    "users",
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
    "evidence_links",
    "integrations",
    "executions",
    "execution_operations",
    "test_runs",
    "test_results",
    "delivery_candidates",
    "releases",
    "monitoring_observations",
    "recommendations",
    "recommendation_evidence",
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
    "AgentRun",
    "AgentRunEvent",
    "Approval",
    "ApprovalInput",
    "Artifact",
    "ArtifactObject",
    "AuditEvent",
    "Base",
    "Conversation",
    "DataRetentionPolicy",
    "DeliveryCandidate",
    "CodeRun",
    "CodeRunEvent",
    "CodeFileChange",
    "CodeFileChangeRequirement",
    "CodeCheckResult",
    "CodeCheckRequirement",
    "CodeReviewPackage",
    "EvidenceLink",
    "Execution",
    "ExecutionOperation",
    "GUID",
    "Integration",
    "Message",
    "ManagedResource",
    "MonitoringObservation",
    "Recommendation",
    "RecommendationEvidence",
    "Release",
    "SourceCategory",
    "System",
    "SystemVersion",
    "TestResult",
    "TestRun",
    "User",
    "WorkItem",
    "WorkItemDependency",
    "Workspace",
]
