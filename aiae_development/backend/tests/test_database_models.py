import unittest
import warnings

from sqlalchemy import CheckConstraint, UniqueConstraint, exc
from sqlalchemy.dialects.postgresql import ARRAY

from model.database.v1 import (
    AIAE_TABLE_NAMES,
    EXTERNAL_STORAGE_BOUNDARIES,
    LANGGRAPH_TABLE_NAMES,
    AccessAssignment,
    Approval,
    Artifact,
    ArtifactObject,
    AuditEvent,
    Base,
    Conversation,
    EvidenceLink,
    Execution,
    Integration,
    Message,
    MonitoringObservation,
    Recommendation,
    RecommendationEvidence,
    Release,
    SourceCategory,
    System,
    SystemVersion,
    TestResult,
    TestRun,
    ToolInvocation,
    User,
    WorkItem,
    Workspace,
)

EXPECTED_AIAE_TABLES = {
    "users",
    "workspaces",
    "access_assignments",
    "systems",
    "system_versions",
    "conversations",
    "agent_runs",
    "agent_run_events",
    "code_runs",
    "code_run_events",
    "code_run_workspaces",
    "code_file_changes",
    "code_file_change_requirements",
    "code_check_results",
    "code_check_requirements",
    "code_review_packages",
    "work_item_dependencies",
    "approval_inputs",
    "delivery_candidates",
    "execution_operations",
    "execution_budgets",
    "data_retention_policies",
    "managed_resources",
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
}


def constraint_columns(table, constraint_name: str) -> tuple[str, ...]:
    constraint = next(
        item for item in table.constraints if item.name == constraint_name
    )
    return tuple(column.name for column in constraint.columns)


class DatabaseModelTests(unittest.TestCase):
    def test_identity_and_access_tables_have_exact_columns(self) -> None:
        expected_columns = {
            "users": {
                "id",
                "tenant_id",
                "object_id",
                "email",
                "status",
                "last_login_at",
            },
            "workspaces": {
                "id",
                "workspace_key",
                "region_code",
                "environment",
                "status",
            },
            "access_assignments": {
                "id",
                "user_id",
                "workspace_id",
                "system_id",
                "role_key",
                "is_primary",
                "status",
                "assigned_by_id",
                "assigned_at",
            },
        }

        tables = (User.__table__, Workspace.__table__, AccessAssignment.__table__)

        self.assertEqual({table.name for table in tables}, set(expected_columns))
        for table in tables:
            self.assertEqual(set(table.columns.keys()), expected_columns[table.name])

    def test_users_enforce_tenant_identity_and_email_uniqueness(self) -> None:
        table = User.__table__

        self.assertEqual(
            constraint_columns(table, "uq_users_tenant_object"),
            ("tenant_id", "object_id"),
        )
        self.assertEqual(
            constraint_columns(table, "uq_users_tenant_email"),
            ("tenant_id", "email"),
        )
        self.assertTrue(
            all(
                isinstance(constraint, UniqueConstraint)
                for constraint in table.constraints
                if constraint.name
                in {"uq_users_tenant_object", "uq_users_tenant_email"}
            )
        )

    def test_workspace_key_is_unique(self) -> None:
        self.assertEqual(
            constraint_columns(
                Workspace.__table__,
                "uq_workspaces_workspace_key",
            ),
            ("workspace_key",),
        )

    def test_access_assignments_reference_expected_scopes_and_users(self) -> None:
        table = AccessAssignment.__table__
        foreign_keys = {
            foreign_key.parent.name: foreign_key.target_fullname
            for foreign_key in table.foreign_keys
        }

        self.assertEqual(
            foreign_keys,
            {
                "user_id": "users.id",
                "workspace_id": "workspaces.id",
                "system_id": "systems.id",
                "assigned_by_id": "users.id",
            },
        )
        self.assertTrue(
            all(foreign_key.constraint.name for foreign_key in table.foreign_keys)
        )

    def test_access_assignment_requires_exactly_one_scope(self) -> None:
        constraint = next(
            item
            for item in AccessAssignment.__table__.constraints
            if item.name == "ck_access_assignments_exactly_one_scope"
        )

        self.assertIsInstance(constraint, CheckConstraint)
        self.assertEqual(
            str(constraint.sqltext),
            "(workspace_id IS NOT NULL) <> (system_id IS NOT NULL)",
        )

    def test_access_assignment_roles_are_unique_within_each_scope(self) -> None:
        indexes = {index.name: index for index in AccessAssignment.__table__.indexes}

        workspace_index = indexes["uq_access_assignments_user_workspace_role"]
        system_index = indexes["uq_access_assignments_user_system_role"]

        self.assertTrue(workspace_index.unique)
        self.assertEqual(
            tuple(column.name for column in workspace_index.columns),
            ("user_id", "workspace_id", "role_key"),
        )
        self.assertEqual(
            str(workspace_index.dialect_options["postgresql"]["where"]),
            "workspace_id IS NOT NULL",
        )
        self.assertTrue(system_index.unique)
        self.assertEqual(
            tuple(column.name for column in system_index.columns),
            ("user_id", "system_id", "role_key"),
        )
        self.assertEqual(
            str(system_index.dialect_options["postgresql"]["where"]),
            "system_id IS NOT NULL",
        )

    def test_lifecycle_tables_have_exact_columns(self) -> None:
        expected_columns = {
            "systems": {
                "id",
                "workspace_id",
                "created_by_id",
                "system_key",
                "market_code",
                "status",
                "current_stage",
                "lifecycle_template_key",
                "working_version_id",
                "live_version_id",
            },
            "system_versions": {
                "id",
                "system_id",
                "version_no",
                "based_on_id",
                "status",
                "created_by_id",
                "created_at",
            },
            "conversations": {
                "id",
                "system_id",
                "system_version_id",
                "created_by_id",
                "stage_key",
                "view_key",
                "status",
                "resolution_summary",
                "resolved_at",
                "created_at",
            },
            "messages": {
                "id",
                "conversation_id",
                "sender_id",
                "reply_to_message_id",
                "generated_by_execution_id",
                "sender_type",
                "sequence_no",
                "body",
                "message_kind",
                "question_batch_id",
                "question_topic",
                "question_reason",
                "question_answer_mode",
                "question_source_references_text",
                "suggested_answers_text",
                "is_required",
                "created_at",
            },
            "work_items": {
                "id",
                "system_version_id",
                "parent_id",
                "item_revision",
                "item_type",
                "item_key",
                "title",
                "description",
                "acceptance_criteria",
                "status",
            },
            "approvals": {
                "id",
                "approval_group_id",
                "system_id",
                "system_version_id",
                "gate_key",
                "subject_type",
                "subject_id",
                "required_role_key",
                "approver_id",
                "evidence_artifact_id",
                "authority_assignment_id",
                "requested_by_id",
                "status",
                "subject_hash",
                "input_fingerprint",
                "scope_text",
                "conditions_text",
                "decision_revision",
                "comment",
                "requested_at",
                "valid_from",
                "valid_until",
                "decided_at",
                "invalidated_at",
                "superseded_by_id",
            },
        }
        tables = (
            System.__table__,
            SystemVersion.__table__,
            Conversation.__table__,
            Message.__table__,
            WorkItem.__table__,
            Approval.__table__,
        )

        self.assertEqual({table.name for table in tables}, set(expected_columns))
        for table in tables:
            self.assertEqual(set(table.columns.keys()), expected_columns[table.name])

    def test_conversation_created_at_is_required_and_indexed_for_listing(self) -> None:
        table = Conversation.__table__

        self.assertFalse(table.c.created_at.nullable)
        self.assertIsNotNone(table.c.created_at.default)
        self.assertTrue(table.c.created_at.default.is_callable)
        indexes = {index.name: index for index in table.indexes}
        self.assertEqual(
            tuple(
                column.name
                for column in indexes["ix_conversations_version_created"].columns
            ),
            ("system_version_id", "created_at", "id"),
        )
        self.assertEqual(
            tuple(
                column.name
                for column in indexes["ix_conversations_version_stage_status"].columns
            ),
            ("system_version_id", "stage_key", "status"),
        )

    def test_message_context_columns_and_indexes(self) -> None:
        table = Message.__table__
        foreign_keys = {
            foreign_key.parent.name: (
                foreign_key.target_fullname,
                foreign_key.constraint.name,
            )
            for foreign_key in table.foreign_keys
        }

        self.assertTrue(
            any(
                key.target_fullname == "messages.id"
                and key.constraint.name == "fk_messages_reply_to_message_id_messages"
                for key in table.c.reply_to_message_id.foreign_keys
            )
        )
        self.assertEqual(
            foreign_keys["generated_by_execution_id"],
            (
                "executions.id",
                "fk_messages_generated_by_execution_id_executions",
            ),
        )
        for column_name in (
            "reply_to_message_id",
            "generated_by_execution_id",
            "question_batch_id",
            "question_topic",
            "question_reason",
            "question_answer_mode",
            "question_source_references_text",
            "suggested_answers_text",
            "is_required",
        ):
            self.assertTrue(table.c[column_name].nullable)

        indexes = {index.name: index for index in table.indexes}
        expected_indexes = {
            "ix_messages_reply_to_message_id": ("reply_to_message_id",),
            "ix_messages_generated_by_execution_id": ("generated_by_execution_id",),
            "ix_messages_conversation_question_batch": (
                "conversation_id",
                "question_batch_id",
            ),
        }
        for name, expected_columns in expected_indexes.items():
            self.assertEqual(
                tuple(column.name for column in indexes[name].columns),
                expected_columns,
            )

    def test_lifecycle_business_keys_are_unique(self) -> None:
        expected_constraints = {
            (System.__table__, "uq_systems_workspace_key"): (
                "workspace_id",
                "system_key",
            ),
            (SystemVersion.__table__, "uq_system_versions_system_version"): (
                "system_id",
                "version_no",
            ),
            (Message.__table__, "uq_messages_conversation_sequence"): (
                "conversation_id",
                "sequence_no",
            ),
            (WorkItem.__table__, "uq_work_items_version_type_key_revision"): (
                "system_version_id",
                "item_type",
                "item_key",
                "item_revision",
            ),
        }

        for (table, name), expected in expected_constraints.items():
            self.assertEqual(constraint_columns(table, name), expected)

    def test_lifecycle_lineage_uses_expected_self_references(self) -> None:
        version_parent = next(iter(SystemVersion.__table__.c.based_on_id.foreign_keys))
        work_item_parent = next(iter(WorkItem.__table__.c.parent_id.foreign_keys))

        self.assertEqual(version_parent.target_fullname, "system_versions.id")
        self.assertEqual(work_item_parent.target_fullname, "work_items.id")
        self.assertTrue(version_parent.constraint.name)
        self.assertTrue(work_item_parent.constraint.name)

    def test_system_version_pointers_are_deferred_and_named(self) -> None:
        for column_name in ("working_version_id", "live_version_id"):
            foreign_key = next(
                key
                for key in System.__table__.c[column_name].foreign_keys
                if key.name and key.name.endswith("_id_system_versions")
            )

            self.assertEqual(foreign_key.target_fullname, "system_versions.id")
            self.assertTrue(foreign_key.use_alter)
            self.assertTrue(foreign_key.name)

    def test_artifact_domain_tables_have_exact_columns(self) -> None:
        expected_columns = {
            "source_categories": {
                "id",
                "category_key",
                "label",
                "description",
                "allowed_extensions",
                "extraction_strategy",
                "requires_human_review",
                "active",
                "created_at",
            },
            "artifacts": {
                "id",
                "system_id",
                "introduced_in_version_id",
                "work_item_id",
                "origin_message_id",
                "source_category_id",
                "created_by_id",
                "kind",
                "ingestion_method",
                "original_filename",
                "media_type",
                "file_extension",
                "scan_status",
                "extraction_status",
                "artifact_revision",
                "classification",
                "uploaded_at",
            },
            "artifact_objects": {
                "id",
                "artifact_id",
                "container_name",
                "object_key",
                "blob_version_id",
                "checksum_sha256",
                "content_type",
                "size_bytes",
                "storage_status",
                "promoted_from_id",
                "retention_until",
                "legal_hold",
                "deletion_approval_id",
                "deleted_at",
                "created_at",
            },
            "evidence_links": {
                "id",
                "system_id",
                "work_item_id",
                "artifact_id",
                "artifact_object_id",
                "locator_type",
                "locator_value",
                "evidence_role",
                "excerpt_hash",
                "created_at",
            },
        }
        tables = (
            SourceCategory.__table__,
            Artifact.__table__,
            ArtifactObject.__table__,
            EvidenceLink.__table__,
        )

        self.assertEqual({table.name for table in tables}, set(expected_columns))
        for table in tables:
            self.assertEqual(set(table.columns.keys()), expected_columns[table.name])

    def test_source_category_uses_array_and_unique_key(self) -> None:
        table = SourceCategory.__table__

        self.assertIsInstance(table.c.allowed_extensions.type, ARRAY)
        self.assertEqual(
            constraint_columns(table, "uq_source_categories_category_key"),
            ("category_key",),
        )

    def test_artifact_object_versions_are_unique_and_traceable(self) -> None:
        table = ArtifactObject.__table__

        self.assertEqual(
            constraint_columns(table, "uq_artifact_objects_storage_version"),
            ("container_name", "object_key", "blob_version_id"),
        )
        promoted_from = next(iter(table.c.promoted_from_id.foreign_keys))
        self.assertEqual(promoted_from.target_fullname, "artifact_objects.id")
        self.assertTrue(promoted_from.constraint.name)

    def test_external_blob_storage_is_not_a_database_table(self) -> None:
        self.assertNotIn("blob_storage", Base.metadata.tables)

    def test_delivery_tables_have_exact_columns(self) -> None:
        expected_columns = {
            "integrations": {
                "id",
                "system_id",
                "integration_type",
                "provider_key",
                "endpoint_ref",
                "scope_text",
                "config_artifact_id",
                "secret_ref",
                "monitor_type",
                "source_kind",
                "source_name",
                "read_only",
                "freshness_limit_minutes",
                "last_checked_at",
                "check_status",
                "status",
            },
            "executions": {
                "id",
                "parent_execution_id",
                "system_id",
                "system_version_id",
                "run_type",
                "agent_key",
                "step_key",
                "status",
                "input_artifact_id",
                "output_artifact_id",
                "result_summary",
                "input_hash",
                "source_selection_text",
                "output_hash",
                "thread_id",
                "checkpoint_id",
                "correlation_id",
                "started_at",
                "completed_at",
                "provider_key",
                "model_name",
                "prompt_version",
                "input_token_count",
                "output_token_count",
                "latency_ms",
                "error_code",
                "state_version",
                "retry_count",
                "last_verified_step",
                "last_verified_at",
            },
            "tool_invocations": {
                "id",
                "execution_id",
                "integration_id",
                "tool_key",
                "operation",
                "request_hash",
                "response_hash",
                "status",
                "started_at",
                "completed_at",
            },
            "test_runs": {
                "id",
                "system_version_id",
                "execution_id",
                "candidate_id",
                "run_kind",
                "environment_key",
                "dataset_artifact_id",
                "evidence_artifact_id",
                "status",
                "started_at",
                "completed_at",
            },
            "test_results": {
                "id",
                "test_run_id",
                "system_version_id",
                "scenario_work_item_id",
                "status",
                "expected_summary",
                "actual_summary",
                "evidence_artifact_id",
                "executed_at",
            },
            "releases": {
                "id",
                "system_id",
                "system_version_id",
                "deployment_execution_id",
                "candidate_id",
                "package_ref",
                "package_digest",
                "status",
                "health_status",
                "runbook_artifact_id",
                "operations_owner_id",
                "released_at",
            },
        }
        tables = (
            Integration.__table__,
            Execution.__table__,
            ToolInvocation.__table__,
            TestRun.__table__,
            TestResult.__table__,
            Release.__table__,
        )

        self.assertEqual({table.name for table in tables}, set(expected_columns))
        for table in tables:
            self.assertEqual(set(table.columns.keys()), expected_columns[table.name])

    def test_execution_provider_metadata_columns(self) -> None:
        table = Execution.__table__
        expected_columns = {
            "provider_key",
            "model_name",
            "prompt_version",
            "input_token_count",
            "output_token_count",
            "latency_ms",
            "error_code",
        }

        self.assertTrue(expected_columns.issubset(table.columns.keys()))
        for column_name in expected_columns:
            self.assertTrue(table.c[column_name].nullable)

    def test_execution_hierarchy_and_checkpoint_references_are_separate(self) -> None:
        table = Execution.__table__
        parent = next(iter(table.c.parent_execution_id.foreign_keys))

        self.assertEqual(parent.target_fullname, "executions.id")
        self.assertTrue(parent.constraint.name)
        self.assertFalse(table.c.thread_id.foreign_keys)
        self.assertFalse(table.c.checkpoint_id.foreign_keys)
        self.assertTrue(
            all(
                not foreign_key.target_fullname.startswith("checkpoint")
                for foreign_key in table.foreign_keys
            )
        )

    def test_integration_stores_only_a_secret_reference(self) -> None:
        column_names = set(Integration.__table__.columns.keys())

        self.assertIn("secret_ref", column_names)
        self.assertTrue(
            all(
                forbidden not in column_name
                for column_name in column_names
                for forbidden in ("password", "token", "credential", "secret_value")
            )
        )

    def test_delivery_lookup_indexes_are_named(self) -> None:
        expected_indexes = {
            "executions": {
                "ix_executions_correlation_id",
                "ix_executions_thread_checkpoint",
            },
            "test_runs": {"ix_test_runs_version_status"},
            "releases": {"ix_releases_system_version"},
        }

        for table_name, names in expected_indexes.items():
            actual_names = {
                index.name for index in Base.metadata.tables[table_name].indexes
            }
            self.assertTrue(names.issubset(actual_names))

    def test_operations_tables_have_exact_columns(self) -> None:
        expected_columns = {
            "monitoring_observations": {
                "id",
                "system_id",
                "integration_id",
                "release_id",
                "observation_type",
                "metric_key",
                "numeric_value",
                "text_value",
                "source_record_ref",
                "window_start",
                "window_end",
                "observed_at",
                "freshness_status",
                "evidence_hash",
            },
            "recommendations": {
                "id",
                "system_id",
                "release_id",
                "recommendation_type",
                "title",
                "proposed_change",
                "expected_result",
                "status",
                "created_at",
            },
            "recommendation_evidence": {
                "recommendation_id",
                "observation_id",
                "evidence_role",
                "linked_at",
            },
            "audit_events": {
                "id",
                "workspace_id",
                "system_id",
                "user_id",
                "event_type",
                "subject_type",
                "subject_id",
                "correlation_id",
                "occurred_at",
            },
        }
        tables = (
            MonitoringObservation.__table__,
            Recommendation.__table__,
            RecommendationEvidence.__table__,
            AuditEvent.__table__,
        )

        self.assertEqual({table.name for table in tables}, set(expected_columns))
        for table in tables:
            self.assertEqual(set(table.columns.keys()), expected_columns[table.name])

    def test_recommendation_evidence_uses_composite_primary_key(self) -> None:
        primary_key_columns = tuple(
            column.name for column in RecommendationEvidence.__table__.primary_key
        )

        self.assertEqual(
            primary_key_columns,
            ("recommendation_id", "observation_id"),
        )

    def test_operations_lookup_indexes_are_named(self) -> None:
        expected_indexes = {
            "monitoring_observations": {
                "ix_monitoring_observations_system_release_observed",
                "ix_monitoring_observations_integration_observed",
            },
            "audit_events": {
                "ix_audit_events_workspace_system_occurred",
                "ix_audit_events_correlation_id",
            },
        }

        for table_name, names in expected_indexes.items():
            actual_names = {
                index.name for index in Base.metadata.tables[table_name].indexes
            }
            self.assertTrue(names.issubset(actual_names))


class DatabaseRegistryTests(unittest.TestCase):
    def test_registry_contains_exactly_the_aiae_owned_tables(self) -> None:
        self.assertEqual(set(AIAE_TABLE_NAMES), EXPECTED_AIAE_TABLES)
        self.assertEqual(set(Base.metadata.tables), EXPECTED_AIAE_TABLES)

    def test_external_ownership_names_are_not_application_tables(self) -> None:
        application_tables = set(Base.metadata.tables)

        self.assertTrue(set(LANGGRAPH_TABLE_NAMES).isdisjoint(application_tables))
        self.assertTrue(set(EXTERNAL_STORAGE_BOUNDARIES).isdisjoint(application_tables))

    def test_all_application_foreign_key_targets_resolve(self) -> None:
        for table in Base.metadata.tables.values():
            for foreign_key in table.foreign_keys:
                self.assertIsNotNone(foreign_key.column)

    def test_table_dependencies_sort_without_an_unresolved_cycle(self) -> None:
        with warnings.catch_warnings():
            warnings.simplefilter("error", exc.SAWarning)
            sorted_table_names = {table.name for table in Base.metadata.sorted_tables}

        self.assertEqual(sorted_table_names, EXPECTED_AIAE_TABLES)

    def test_constraint_and_index_names_fit_postgresql_limit(self) -> None:
        for table in Base.metadata.tables.values():
            named_items = (*table.constraints, *table.indexes)
            for item in named_items:
                if item.name is not None:
                    self.assertLessEqual(len(item.name), 63, item.name)


if __name__ == "__main__":
    unittest.main()
