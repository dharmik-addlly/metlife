"""Handover includes approved source lineage without sweeping rejected uploads."""

import unittest
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

from core.v1.services.build.handover_sources import source_documents
from core.v1.services.build.reader import BuildReader
from tests import test_context_package_api as context_fixture
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import ArtifactScanStatus


class HandoverSourceTests(FoundationDatabaseTestCase, unittest.IsolatedAsyncioTestCase):
    asyncSetUp = context_fixture.ContextPackageTests.asyncSetUp
    asyncTearDown = context_fixture.ContextPackageTests.asyncTearDown
    _add_current_understanding = (
        context_fixture.ContextPackageTests._add_current_understanding
    )
    _generate_package = context_fixture.ContextPackageTests._generate_package
    _package_output = context_fixture.ContextPackageTests._package_output
    _add_source = context_fixture.ContextPackageTests._add_source
    _refresh_understanding_fingerprint = (
        context_fixture.ContextPackageTests._refresh_understanding_fingerprint
    )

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
        await self._refresh_understanding_fingerprint()
        package = await self._generate_package()
        files = await source_documents(
            self.session,
            self.principal,
            self.system.id,
            SimpleNamespace(
                inputs=[
                    SimpleNamespace(
                        kind="context_package", artifact_id=package.artifact_id
                    )
                ]
            ),
            self.storage,
        )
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
