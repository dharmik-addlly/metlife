"""Keep revision and delivery reads constant as the item count grows."""

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from core.v1.services.auth import AuthService
from core.v1.services.data_design.evidence import DataDesignEvidenceService
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.github.task_delivery import aggregate_task_receipts
from core.v1.services.lifecycle.artifact_reader import ReviewedArtifactReader
from core.v1.services.lifecycle.evidence_queries import required_roles
from core.v1.services.system import SystemService
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import Artifact
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
)
from utils.v1.errors import ConflictError, NotFoundError


class BatchedArtifactReadTests(unittest.IsolatedAsyncioTestCase):
    async def test_revision_list_uses_three_queries_for_multiple_artifacts(self):
        class Reader(ReviewedArtifactReader):
            artifact_kind = "test"

        system_id, version_id = uuid4(), uuid4()
        artifacts = [
            SimpleNamespace(
                id=uuid4(), artifact_revision=number, uploaded_at=datetime.now(UTC)
            )
            for number in (3, 2, 1)
        ]
        executions = [
            SimpleNamespace(output_artifact_id=item.id, thread_id=str(uuid4()))
            for item in artifacts
        ]
        approvals = [
            SimpleNamespace(
                subject_id=item.id,
                required_role_key="reviewer",
                status="approved",
                comment=None,
                reviewer_ids=[],
                assigned_user_id=None,
                approver_id=None,
            )
            for item in artifacts
        ]
        session = SimpleNamespace(
            scalars=AsyncMock(side_effect=[artifacts, executions, approvals])
        )
        scope = SimpleNamespace(
            version=SimpleNamespace(id=version_id),
            system=SimpleNamespace(current_stage="build"),
        )
        with patch(
            "core.v1.services.lifecycle.artifact_reader."
            "ConversationScopeService.load_visible",
            AsyncMock(return_value=scope),
        ):
            rows = await Reader.versions(session, None, system_id)

        self.assertEqual(len(rows), 3)
        self.assertEqual(session.scalars.await_count, 3)
        self.assertTrue(all(len(row["approvals"]) == 1 for row in rows))

    async def test_revision_history_is_bounded_and_cursor_stays_in_scope(self):
        class Reader(ReviewedArtifactReader):
            artifact_kind = "test"

        scope = SimpleNamespace(
            version=SimpleNamespace(id=uuid4()),
            system=SimpleNamespace(current_stage="build"),
        )
        cursor = SimpleNamespace(id=uuid4(), artifact_revision=4)
        session = SimpleNamespace(
            scalar=AsyncMock(return_value=cursor),
            scalars=AsyncMock(return_value=[]),
        )
        with patch(
            "core.v1.services.lifecycle.artifact_reader."
            "ConversationScopeService.load_visible",
            AsyncMock(return_value=scope),
        ):
            self.assertEqual(
                await Reader.versions(
                    session, None, uuid4(), limit=2, before=cursor.id
                ),
                [],
            )
            page_query = session.scalars.await_args.args[0]
            self.assertEqual(page_query._limit_clause.value, 2)
            cursor_query = session.scalar.await_args.args[0]
            self.assertIn("artifacts.kind", str(cursor_query))
            with self.assertRaisesRegex(ValueError, "page size"):
                await Reader.versions(session, None, uuid4(), limit=101)

    async def test_task_receipts_use_one_query_and_preserve_chain(self):
        system_id, repository_id = uuid4(), 12
        first_id, second_id = uuid4(), uuid4()
        items = [
            SimpleNamespace(
                artifact_id=str(artifact_id),
                task_id=task_id,
                status="merged",
                merge_sha=merge_sha,
                source_sha256="source",
            )
            for artifact_id, task_id, merge_sha in (
                (first_id, "TASK-1", "merge-1"),
                (second_id, "TASK-2", "merge-2"),
            )
        ]
        rows = [
            SimpleNamespace(
                artifact_id=artifact_id,
                source_sha256="source",
                receipt={
                    "status": "merged",
                    "base_sha": base_sha,
                    "merge_sha": merge_sha,
                    "source_sha256": "source",
                    "tests_gate_source_sha256": "source",
                    "tests_gate_passed": True,
                },
            )
            for artifact_id, base_sha, merge_sha in (
                (first_id, "initial", "merge-1"),
                (second_id, "merge-1", "merge-2"),
            )
        ]
        bundle = SimpleNamespace(
            task_results=items,
            project=SimpleNamespace(
                tasks=[SimpleNamespace(task_id=item.task_id) for item in items],
                files=[],
            ),
        )
        session = SimpleNamespace(scalars=AsyncMock(return_value=rows))
        with patch(
            "core.v1.services.github.task_delivery.files_hash", return_value="source"
        ):
            receipt = await aggregate_task_receipts(
                session, system_id, repository_id, bundle
            )

            self.assertEqual(session.scalars.await_count, 1)
            self.assertEqual(len(receipt["task_receipts"]), 2)
            self.assertEqual(receipt["merge_sha"], "merge-2")
            self.assertTrue(receipt["tests_gate_passed"])

            rows[0].receipt["source_sha256"] = "different-source"
            rows[0].receipt["tests_gate_source_sha256"] = "different-source"
            with self.assertRaises(ConflictError):
                await aggregate_task_receipts(session, system_id, repository_id, bundle)

            del (
                rows[0].receipt["source_sha256"],
                rows[0].receipt["tests_gate_source_sha256"],
            )
            legacy = await aggregate_task_receipts(
                session, system_id, repository_id, bundle
            )
            self.assertFalse(legacy["tests_gate_passed"])

    async def test_data_design_inputs_batch_artifacts_and_approvals(self):
        kinds = (
            "context_package",
            "requirement_baseline",
            "data_source_catalog",
        )
        artifacts = {kind: SimpleNamespace(id=uuid4(), kind=kind) for kind in kinds}
        rows = [
            (artifacts[kind], SimpleNamespace(id=uuid4(), checksum_sha256="a" * 64))
            for kind in kinds
        ]
        approvals = [
            SimpleNamespace(
                subject_id=artifacts[kind].id,
                required_role_key=required_roles(kind)[0],
                status="approved",
            )
            for kind in kinds[:2]
        ]
        session = SimpleNamespace(
            execute=AsyncMock(side_effect=[rows, [(a, "a" * 64) for a in approvals]]),
            scalar=AsyncMock(return_value=uuid4()),
        )
        result = await DataDesignEvidenceService._input_rows(
            session, uuid4(), uuid4(), uuid4(), kinds
        )
        self.assertEqual(set(result), set(kinds))
        self.assertEqual(session.execute.await_count, 2)
        session.scalar.assert_awaited_once()


class RevisionPageIntegrationTests(
    FoundationDatabaseTestCase, unittest.IsolatedAsyncioTestCase
):
    async def asyncSetUp(self):
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        system = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"revision-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        self.system_id = system.id
        self.version_id = system.working_version_id
        self.session.add_all(
            Artifact(
                system_id=self.system_id,
                introduced_in_version_id=self.version_id,
                created_by_id=self.principal.user_id,
                kind="build_candidate",
                ingestion_method="generated",
                scan_status=ArtifactScanStatus.CLEAN,
                extraction_status=ArtifactExtractionStatus.COMPLETE,
                artifact_revision=number,
                classification=ArtifactClassification.INTERNAL,
            )
            for number in (1, 2, 3, 3, 4, 5)
        )
        await self.session.commit()

    async def asyncTearDown(self):
        await self.close_foundation_database()

    async def test_cursor_pages_exactly_once_and_rejects_wrong_scope(self):
        class Reader(ReviewedArtifactReader):
            artifact_kind = "build_candidate"

        first = await Reader.versions(
            self.session, self.principal, self.system_id, limit=2
        )
        second = await Reader.versions(
            self.session,
            self.principal,
            self.system_id,
            limit=2,
            before=UUID(first[-1]["artifact_id"]),
        )
        third = await Reader.versions(
            self.session,
            self.principal,
            self.system_id,
            limit=2,
            before=UUID(second[-1]["artifact_id"]),
        )
        self.assertEqual(
            [row["revision"] for row in first + second + third],
            [5, 4, 3, 3, 2, 1],
        )
        self.assertEqual(
            len({row["artifact_id"] for row in first + second + third}),
            6,
        )
        with self.assertRaises(NotFoundError):
            await Reader.versions(
                self.session,
                self.principal,
                self.system_id,
                limit=2,
                before=uuid4(),
            )
