"""Separate diagnosed QA corrections from application edits and acceptance scope."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.native_contract import cited_developer_test_names
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import (
    BuildDiagnosis,
    ProjectFile,
    VerificationFileRepair,
    VerificationRevision,
)
from core.v1.services.build.validation import files_hash
from core.v1.services.build.verification_revision import (
    check_inherited_fixtures,
    inherited_test_diagnosis,
    reject_dropped_mapping_assertions,
    reject_unsupported_control_paths,
    revise_verification,
)
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile
from tests.test_build import project, verification
from tests.test_build_resilience import check
from utils.v1.errors import ProviderUnavailableError


class VerificationRevisionTests(unittest.IsolatedAsyncioTestCase):
    def test_repair_rejects_invented_control_routes_but_keeps_supported_setup(self):
        source = (
            "import os\n"
            'CONTROL_URL = os.environ["AIAE_ACCEPTANCE_CONTROL_URL"]\n'
            "def test_home(client):\n"
            '    client.get(f"{CONTROL_URL}/storage?file=app.db")\n'
            '    client.post(CONTROL_URL + "/clock/advance?seconds=60")\n'
            '    client.post(CONTROL_URL + "/session-clock/freeze")\n'
            '    client.post(CONTROL_URL + "/session-clock/advance?seconds=60")\n'
            '    client.post("/api/v1/import/history")\n'
        )
        file = ProjectFile(path="part-016/test_fixture.py", content=source)
        reject_unsupported_control_paths(file)
        for call in (
            '    client.post(f"{CONTROL_URL}/sql?file=app.db")\n',
            '    client.post(CONTROL_URL + "/storage/execute")\n',
        ):
            with self.subTest(call=call):
                unsupported = file.model_copy(update={"content": source + call})
                with self.assertRaisesRegex(ValueError, "unsupported QA control path"):
                    reject_unsupported_control_paths(unsupported)

    table_case = (
        "def test_home():\n"
        "    samples = {'abc': 'ABC', 'def': 'DEF'}\n"
        "    for key, result in samples.items():\n"
        "        actual = key.upper()\n"
        "        assert actual == result\n"
    )

    def test_delegated_result_requires_an_unambiguous_pass_in_the_cited_report(self):
        body = ['check("proof.xml", "test_expected")']

        def references(content, report="proof.xml"):
            return cited_developer_test_names(
                {"developer/" + report: "<testsuite>" + content + "</testsuite>"},
                ["proof.xml"],
                body,
            )

        passed = '<testcase name="test_expected"/>'
        self.assertEqual(references(passed), {"test_expected"})
        for content in (
            passed + passed,
            '<testcase name="test_elsewhere"/>',
            '<testcase name="test_expected"><failure/></testcase>',
            '<testcase name="test_expected"><skipped/></testcase>',
            "broken <xml",
        ):
            self.assertEqual(references(content), set())
        self.assertEqual(references(passed, "other.xml"), set())

    def test_repair_preserves_previously_compared_mapping_values(self):
        previous = self.table_case
        dropped = previous.replace("actual == result", "actual.isupper()")
        with self.assertRaisesRegex(ValueError, "each mapped value 'result'"):
            reject_dropped_mapping_assertions(
                previous, dropped, "test.py", {"test_home"}
            )
        for comparison in ("result == actual.strip()", "actual == samples[key]"):
            with self.subTest(comparison=comparison):
                revised = previous.replace("actual == result", comparison)
                reject_dropped_mapping_assertions(
                    previous, revised, "test.py", {"test_home"}
                )

    def test_existing_unused_indices_and_other_test_functions_are_ignored(self):
        previous = self.table_case
        dropped = previous.replace("actual == result", "actual.isupper()")
        reject_dropped_mapping_assertions(previous, dropped, "test.py", {"test_other"})
        for original, revised in (
            (dropped, dropped + "        assert key\n"),
            (
                previous.replace(
                    "assert actual", "result = key.upper()\n        assert actual"
                ),
                dropped,
            ),
            (
                "def test_home():\n    for i, x in enumerate(['a']):\n"
                "        assert i == x.count('b')\n",
                "def test_home():\n    for i, x in enumerate(['a']):\n"
                "        assert x\n",
            ),
        ):
            reject_dropped_mapping_assertions(
                original, revised, "test.py", {"test_home"}
            )

    async def test_stale_cached_and_fresh_weak_repairs_are_corrected(self):
        previous, provider = self.fixture()
        file = previous.verification.files[0]
        file.content = self.table_case
        bad = VerificationFileRepair(
            files=[
                ProjectFile(
                    path=file.path,
                    content=file.content.replace(
                        "actual == result", "actual.isupper()"
                    ),
                )
            ],
            explanation="Check an incidental property",
        )
        good = VerificationFileRepair(
            files=[
                ProjectFile(
                    path=file.path,
                    content=file.content.replace(
                        "actual == result", "actual.strip() == result"
                    ),
                )
            ],
            explanation="Normalize whitespace while retaining each expected result",
        )
        silent_setup = good.model_copy(
            update={
                "files": [
                    good.files[0].model_copy(
                        update={
                            "content": good.files[0].content.replace(
                                "def test_home():\n",
                                "import urllib.request\n"
                                "def test_home():\n"
                                "    try:\n"
                                "        urllib.request.urlopen(setup_request)\n"
                                "    except Exception:\n"
                                "        pass\n",
                            )
                        }
                    )
                ]
            }
        )
        provider.generate.side_effect = [
            SimpleNamespace(output=bad),
            SimpleNamespace(output=silent_setup),
            SimpleNamespace(output=good),
        ]
        with TemporaryDirectory() as tmp:
            cache = Path(tmp) / "revision.json"
            cache.write_text(bad.model_dump_json())
            with (
                patch(
                    "core.v1.services.build.verification_revision.verification_checkpoint",
                    return_value=cache,
                ),
                patch(
                    "core.v1.services.build.verification_revision.check_verification",
                    new_callable=AsyncMock,
                ) as review,
            ):
                suite, _ = await revise_verification(
                    provider,
                    initial_request(build_evidence()),
                    previous,
                    {"TC-001"},
                    {"REQ-001"},
                    None,
                    Path(tmp),
                )
            self.assertEqual(
                VerificationFileRepair.model_validate_json(cache.read_bytes()), good
            )
        self.assertEqual(suite.files, good.files)
        self.assertEqual(provider.generate.await_count, 3)
        review.assert_awaited_once()

    def fixture(self, path=None):
        suite = verification()
        selected = path or suite.files[0].path
        previous = SimpleNamespace(
            verification=suite,
            verification_revisions=[],
            project=project(),
            checks=[
                SimpleNamespace(
                    image_id="sha256:test",
                    project_sha256="prior",
                    attempt=0,
                    failed_test_names=[suite.cases[0].test_name],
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

    async def test_repair_review_can_compare_source_bound_alternative_proof(self):
        previous, provider = self.fixture()
        previous.verification.files[
            0
        ].content += (
            '  assert_developer_result("internal.xml", "test_controlled_response")\n'
        )
        test = ProjectFile(
            path="tests/test_private.py",
            content=(
                "def test_controlled_response():\n"
                "    assert receipt.value == expected\n"
            ),
        )
        unrelated = ProjectFile(
            path="tests/test_other.py", content="def test_extra(): pass"
        )
        previous.project.files.extend([test, unrelated])
        report = '<testsuite><testcase name="test_controlled_response"/></testsuite>'
        completed = check(passed=False).model_copy(
            update={
                "project_sha256": files_hash(previous.project.files),
                "test_reports": {"developer/internal.xml": report},
            }
        )
        previous.checks = [completed]
        revised = provider.generate.return_value.output
        verdict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001 GET / succeeds",
                    status="covered",
                    explanation="The original response remains required.",
                    candidate_location="test_http.py",
                    candidate_quote="self.assertEqual(status[0],'200 OK')",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        profile = build_test_profile().model_copy(
            update={
                "acceptance_server": ["python", "app.py"],
                "developer_reports": ["internal.xml"],
                "developer_test_globs": ["tests/test_*.py"],
            }
        )
        provider.generate.side_effect = [
            _agent_result(revised, "repair"),
            _agent_result(verdict, "review"),
            _agent_result(revised, "repair"),
            _agent_result(verdict, "review"),
        ]
        args = (
            provider,
            initial_request(build_evidence()),
            previous,
            {"TC-001"},
            {"REQ-001"},
            profile,
        )
        for same_source in (True, False):
            if not same_source:
                previous.project.files[
                    0
                ].content += "\n# candidate edited after execution\n"
            await revise_verification(*args)
            writer, reviewer = [
                call.args[0] for call in provider.generate.await_args_list[-2:]
            ]
            for request in (writer, reviewer):
                sources = {src.category: src.content for src in request.sources}
                diagnosed = json.loads(sources["original_verification_and_diagnosis"])
                with self.subTest(
                    schema=request.response_schema.__name__, same_source=same_source
                ):
                    self.assertEqual(
                        diagnosed["original_files"][0]["content"],
                        previous.verification.files[0].content,
                    )
                    self.assertIn("TC-001", sources["test_case_baseline"])
                    self.assertEqual(
                        json.loads(diagnosed["actual_execution"])["test_reports"][
                            "developer/internal.xml"
                        ],
                        report,
                    )
                    self.assertEqual(
                        diagnosed["checked_developer_test_files"],
                        [test.model_dump()] if same_source else [],
                    )
                    self.assertIn(
                        "every passing branch",
                        " ".join(m.text for m in request.messages),
                    )
            candidate = next(
                src
                for src in reviewer.sources
                if src.category == "candidate_for_review"
            )
            self.assertEqual(
                json.loads(candidate.content)["files"][0]["content"],
                revised.files[0].content,
            )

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
            check_inherited_fixtures(
                suite, request, SimpleNamespace(id="react-fastapi")
            )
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
        previous.diagnoses[0].explanation += " Inspect app.py:4 for the setup."
        previous.verification_revisions = [
            VerificationRevision(
                previous_sha256="previous",
                revised_sha256="revised",
                changed_paths=[previous.verification.files[0].path],
                explanation="Alternate setup left the precondition unmet.",
            )
        ]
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
                build_test_profile().model_copy(
                    update={
                        "acceptance_server": ["python", "application.py"],
                        "developer_reports": ["internal-checks.xml"],
                    }
                ),
                Path(tmp),
            )
            suite, revision = await revise_verification(*args)
            again, receipt = await revise_verification(*args)
            reviewed.assert_awaited_once()
            provider.generate.assert_awaited_once()
            request = provider.generate.call_args.args[0]
            self.assertIn("controlled transport", request.system_instruction)
            self.assertIn("outbound network access", request.system_instruction)
            self.assertIn(
                "live integration remains unverified", request.system_instruction
            )
            self.assertIn("internal-checks.xml", request.system_instruction)
            evidence = next(
                source.content
                for source in request.sources
                if source.category == "original_verification_and_diagnosis"
            )
            self.assertNotIn(evidence, request.messages[0].text)
            self.assertIn("Actual native strict-mode error", evidence)
            diagnosed = json.loads(evidence)
            self.assertEqual(
                diagnosed["recent_case_failures"],
                [
                    {
                        "check_run": 1,
                        "test_names": [previous.verification.cases[0].test_name],
                    }
                ],
            )
            self.assertTrue(
                any(
                    row["path"] == "app.py"
                    for row in diagnosed["candidate_setup_evidence"]
                )
            )
            self.assertEqual(
                diagnosed["previous_fixture_revisions"][0]["explanation"],
                previous.verification_revisions[0].explanation,
            )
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
