"""Handover includes approved source lineage without sweeping rejected uploads."""

import hashlib
import unittest
from datetime import UTC, datetime
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4
from zipfile import ZipFile

from core.v1.services.build.handover_sources import (
    read_source_documents,
    source_document_refs,
)
from core.v1.services.build.reader import BuildReader
from core.v1.services.context.context_evidence import ContextEvidence
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.source_context_builder import SourceContextBuilder
from model.database.v1 import Artifact, ArtifactObject, Execution, Message
from tests import test_context_package_api as context_fixture
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    MessageKind,
    MessageSenderType,
)


class HandoverSourceTests(FoundationDatabaseTestCase, unittest.IsolatedAsyncioTestCase):
    asyncSetUp = context_fixture.ContextPackageTests.asyncSetUp
    asyncTearDown = context_fixture.ContextPackageTests.asyncTearDown
    _seed_clarification = context_fixture.ContextPackageTests._seed_clarification
    _add_source = context_fixture.ContextPackageTests._add_source

    async def _seed_archived_context(self):
        sources = await SourceContextBuilder().build(
            self.session, self.principal, self.system.id, self.version_id, self.storage
        )
        grounding = await ContextEvidence.load_grounding(
            self.session, self.conversation.id
        )
        understanding_execution = Execution(
            id=uuid4(),
            system_id=self.system.id,
            system_version_id=self.version_id,
            run_type="context_understanding",
            agent_key="understanding_agent",
            step_key="context.understanding",
            status="succeeded",
            input_hash=InputFingerprint.build(sources, grounding.records),
            thread_id=str(self.conversation.id),
            provider_key="fake-provider",
            model_name="gemini-test",
            prompt_version="understanding-v7",
            correlation_id=uuid4(),
            completed_at=datetime.now(UTC),
        )
        understanding = Message(
            id=uuid4(),
            conversation_id=self.conversation.id,
            sender_type=MessageSenderType.AGENT,
            sequence_no=4,
            body="# Understanding\n\n## Journeys\n\n- Dormant revival.",
            message_kind=MessageKind.UNDERSTANDING,
            generated_by_execution_id=understanding_execution.id,
        )
        understanding_execution.checkpoint_id = str(understanding.id)
        artifact = Artifact(
            id=uuid4(),
            system_id=self.system.id,
            introduced_in_version_id=self.version_id,
            created_by_id=self.principal.user_id,
            kind="understanding",
            ingestion_method="generated",
            original_filename="context-understanding.md",
            media_type="text/markdown",
            file_extension=".md",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.COMPLETE,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
        )
        data = understanding.body.encode()
        object_key = f"generated/{uuid4()}.md"
        self.storage.values[object_key] = data
        artifact_object = ArtifactObject(
            id=uuid4(),
            artifact_id=artifact.id,
            container_name="memory",
            object_key=object_key,
            blob_version_id=uuid4().hex,
            checksum_sha256=hashlib.sha256(data).hexdigest(),
            content_type="text/markdown",
            size_bytes=len(data),
            storage_status=ArtifactStorageStatus.AVAILABLE,
        )
        understanding_execution.output_artifact_id = artifact.id
        self.session.add_all(
            [understanding_execution, understanding, artifact, artifact_object]
        )
        await self.session.commit()

        package = Artifact(
            id=uuid4(),
            system_id=self.system.id,
            introduced_in_version_id=self.version_id,
            created_by_id=self.principal.user_id,
            kind="context_package",
            ingestion_method="generated",
            original_filename="context-package.md",
            media_type="text/markdown",
            file_extension=".md",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.COMPLETE,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
        )
        self.session.add_all(
            [
                package,
                Execution(
                    id=uuid4(),
                    system_id=self.system.id,
                    system_version_id=self.version_id,
                    run_type="context_package",
                    agent_key="discovery_agent",
                    step_key="context.package",
                    status="succeeded",
                    input_hash=InputFingerprint.build(
                        sources, (*grounding.records, understanding)
                    ),
                    thread_id=str(self.conversation.id),
                    provider_key="fake-provider",
                    model_name="gemini-test",
                    prompt_version="context-package-v11",
                    correlation_id=uuid4(),
                    started_at=datetime.now(UTC),
                    completed_at=datetime.now(UTC),
                    output_artifact_id=package.id,
                ),
            ]
        )
        await self.session.commit()
        return package.id

    async def test_sources_and_understanding_are_exported_but_rejected_uploads_are_not(
        self,
    ):
        data = b"Approved synthetic source document."
        used, _ = await self._add_source(data, filename="brief.txt")
        second, _ = await self._add_source(
            b"Second approved source.", filename="rules.txt"
        )
        held, _ = await self._add_source(b"rejected", filename="held.txt")
        held.scan_status = ArtifactScanStatus.REJECTED
        await self.session.commit()
        package_id = await self._seed_archived_context()
        refs = await source_document_refs(
            self.session,
            self.principal,
            self.system.id,
            SimpleNamespace(
                inputs=[SimpleNamespace(kind="context_package", artifact_id=package_id)]
            ),
            self.storage,
        )
        files = await read_source_documents(self.storage, refs)
        by_path = {path: content for path, content, _ in files}
        self.assertEqual(by_path["sources/" + str(used.id) + "-brief.txt"], data)
        self.assertEqual(
            by_path["sources/" + str(second.id) + "-rules.txt"],
            b"Second approved source.",
        )
        self.assertIn("documents/understanding.md", by_path)
        self.assertFalse(any(str(held.id) in path for path in by_path))
        archive = BuildReader._zip([("sources/example.xlsx", b"\x00\xffbinary", False)])
        with ZipFile(BytesIO(archive)) as zipped:
            self.assertEqual(zipped.read("sources/example.xlsx"), b"\x00\xffbinary")
