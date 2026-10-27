"""Central AIAE model registry used by application code and Alembic."""

from model.database.v1.access_assignment import AccessAssignment
from model.database.v1.approval import Approval
from model.database.v1.artifact import Artifact
from model.database.v1.artifact_object import ArtifactObject
from model.database.v1.audit_event import AuditEvent
from model.database.v1.base import GUID, Base
from model.database.v1.code_run import CodeRun, CodeRunEvent
from model.database.v1.conversation import Conversation
from model.database.v1.evidence_link import EvidenceLink
from model.database.v1.execution import Execution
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
from model.database.v1.tool_invocation import ToolInvocation
from model.database.v1.user import User
from model.database.v1.work_item import WorkItem
from model.database.v1.workspace import Workspace

AIAE_TABLE_NAMES = (
    "users",
    "workspaces",
    "access_assignments",
    "systems",
    "system_versions",
    "conversations",
    "code_runs",
    "code_run_events",
    "messages",
    "work_items",
    "approvals",
    "source_categories",
    "artifacts",
    "artifact_objects",
    "evidence_links",
    "integrations",
    "executions",
    "tool_invocations",
    "test_runs",
    "test_results",
    "releases",
    "monitoring_observations",
    "recommendations",
    "recommendation_evidence",
    "audit_events",
)

LANGGRAPH_TABLE_NAMES = (
    "checkpoint_migrations",
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
)

EXTERNAL_STORAGE_BOUNDARIES = ("blob_storage",)

__all__ = [
    "AIAE_TABLE_NAMES",
    "EXTERNAL_STORAGE_BOUNDARIES",
    "LANGGRAPH_TABLE_NAMES",
    "AccessAssignment",
    "Approval",
    "Artifact",
    "ArtifactObject",
    "AuditEvent",
    "Base",
    "Conversation",
    "CodeRun",
    "CodeRunEvent",
    "EvidenceLink",
    "Execution",
    "GUID",
    "Integration",
    "Message",
    "MonitoringObservation",
    "Recommendation",
    "RecommendationEvidence",
    "Release",
    "SourceCategory",
    "System",
    "SystemVersion",
    "TestResult",
    "TestRun",
    "ToolInvocation",
    "User",
    "WorkItem",
    "Workspace",
]
