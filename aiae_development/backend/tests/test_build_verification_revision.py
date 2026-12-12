"""Separate diagnosed QA corrections from application edits and acceptance scope."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import (
    BuildDiagnosis,
    ProjectFile,
    VerificationFileRepair,
)
from core.v1.services.build.verification_revision import (
    check_inherited_fixtures,
    inherited_test_diagnosis,
    revise_verification,
)
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile
from tests.test_build import verification
from utils.v1.errors import ProviderUnavailableError


class VerificationRevisionTests(unittest.IsolatedAsyncioTestCase):
    def fixture(self, path=None):
        suite = verification()
        selected = path or suite.files[0].path
        previous = SimpleNamespace(
            verification=suite,
            checks=[
                SimpleNamespace(
                    image_id="sha256:test",
                    log="Actual native strict-mode error",
                    model_dump=lambda: {"log": "Actual native strict-mode error"},
                )
            ],
            diagnoses=[
                BuildDiagnosis(
                    category="verification",
                    explanation="Ambiguous observable locator",
                    evidence="Actual native strict-mode error",
                    affected_paths=["verification/" + selected],
                )
            ],
        )
        repair = VerificationFileRepair(
            files=[
                ProjectFile(
                    path=selected,
                    content=suite.files[0].content + "\n# corrected locator\n",
                )
            ],
            explanation="Select the public status element without changing assertions",
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=repair))
        )
        return previous, provider

    def test_inherited_date_failure_targets_only_the_affected_file(self):
        previous, _ = self.fixture()
        suite = previous.verification
        broken = ProjectFile(
            path="part-001/test_clock.py",
            content='fixture = {"due_date": "2026-03-29T17:00:00Z"}',
        )
        suite = suite.model_copy(update={"files": [*suite.files, broken]})
        request = initial_request(build_evidence())
        with self.assertRaises(QualityReviewError) as failure:
            check_inherited_fixtures(suite, request)
        diagnosis = inherited_test_diagnosis(suite, failure.exception)
        self.assertIsNotNone(diagnosis)
        self.assertEqual(
            diagnosis.affected_paths, ["verification/part-001/test_clock.py"]
        )
        self.assertIn("2026-03-29", diagnosis.evidence)

    async def test_reviewed_revision_preserves_contract_identity_and_original_bytes(
        self,
    ):
        previous, provider = self.fixture()
        old = previous.verification.model_dump_json()
        with (
            TemporaryDirectory() as tmp,
            patch(
                "core.v1.services.build.verification_revision.check_verification",
                new_callable=AsyncMock,
            ) as reviewed,
        ):
            args = (
                provider,
                initial_request(build_evidence()),
                previous,
                {"TC-001"},
                {"REQ-001"},
                None,
                Path(tmp),
            )
            suite, revision = await revise_verification(*args)
            again, receipt = await revise_verification(*args)
            reviewed.assert_awaited_once()
            provider.generate.assert_awaited_once()
            request = provider.generate.call_args.args[0]
            evidence = next(
                source.content
                for source in request.sources
                if source.category == "original_verification_and_diagnosis"
            )
            self.assertNotIn(evidence, request.messages[0].text)
            self.assertIn("Actual native strict-mode error", evidence)
        self.assertEqual(suite, again)
        self.assertEqual(revision, receipt)
        self.assertEqual(suite.contract, previous.verification.contract)
        self.assertEqual(suite.cases, previous.verification.cases)
        self.assertNotEqual(revision.previous_sha256, revision.revised_sha256)
        self.assertEqual(previous.verification.model_dump_json(), old)

    async def test_inherited_revision_cannot_omit_a_rejected_file(self):
        previous, provider = self.fixture()
        second = ProjectFile(path="test_extra.py", content="def test_extra(): pass")
        previous.verification.files.append(second)
        previous.diagnoses[0].affected_paths.append("verification/test_extra.py")
        with patch(
            "core.v1.services.build.verification_revision.check_verification",
            new_callable=AsyncMock,
        ) as review:
            with self.assertRaises(ProviderUnavailableError):
                await revise_verification(
                    provider,
                    initial_request(build_evidence()),
                    previous,
                    {"TC-001"},
                    {"REQ-001"},
                    None,
                    require_all_paths=True,
                )
            review.assert_not_awaited()
        self.assertIn(
            "test_extra.py", provider.generate.call_args.args[0].messages[-1].text
        )

    async def test_application_or_unrelated_paths_cannot_enter_qa_revision(self):
        previous, provider = self.fixture()
        provider.generate.return_value.output.files[0].path = "app.py"
        with patch(
            "core.v1.services.build.verification_revision.check_verification",
            new_callable=AsyncMock,
        ) as review:
            with self.assertRaises(ProviderUnavailableError):
                await revise_verification(
                    provider,
                    initial_request(build_evidence()),
                    previous,
                    {"TC-001"},
                    {"REQ-001"},
                    None,
                )
            review.assert_not_awaited()

    async def test_repairing_a_shared_fixture_reviews_the_tests_that_use_it(self):
        previous, provider = self.fixture("conftest.py")
        previous.verification.files.append(
            ProjectFile(path="conftest.py", content="import unavailable_fixture\n")
        )
        provider.generate.return_value.output.files[0].content = "import pytest\n"
        profile = build_test_profile()
        profile.verification_file_globs = ["test_*.py", "conftest.py"]
        with patch(
            "core.v1.services.build.verification_revision.check_verification",
            new_callable=AsyncMock,
        ) as reviewed:
            revised, _ = await revise_verification(
                provider,
                initial_request(build_evidence()),
                previous,
                {"TC-001"},
                {"REQ-001"},
                profile,
            )
        self.assertEqual(reviewed.await_args.args[2].files, revised.files)
        self.assertEqual(reviewed.await_args.args[3], {"TC-001"})

    async def test_independent_rejection_cannot_mutate_or_cache_original_qa(self):
        previous, provider = self.fixture()
        old = previous.verification.model_dump_json()
        with (
            TemporaryDirectory() as tmp,
            patch(
                "core.v1.services.build.verification_revision.check_verification",
                new_callable=AsyncMock,
                side_effect=ValueError("Acceptance was weakened"),
            ),
        ):
            with self.assertRaises(ProviderUnavailableError):
                await revise_verification(
                    provider,
                    initial_request(build_evidence()),
                    previous,
                    {"TC-001"},
                    {"REQ-001"},
                    None,
                    Path(tmp),
                )
            self.assertEqual(list(Path(tmp).iterdir()), [])
        self.assertEqual(previous.verification.model_dump_json(), old)
