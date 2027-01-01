"""A tool/review upgrade must not silently trust inherited weaker native QA."""

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.drafting import _prepare_verification, draft_build
from core.v1.services.build.model_generation import check_verification
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import input_manifest
from core.v1.services.build.verification_generation import (
    verification_checkpoint,
    verification_policy,
)
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile, profiled_project
from tests.test_build import verification
from tests.test_build_resilience import check
from utils.v1.errors import ConflictError


class VerificationPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def test_assembly_review_gets_the_runner_and_setup_contract(self):
        profile = BuildConfig(
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "react-fastapi.json",
            AIAE_BUILD_PROFILES=[],
        ).AIAE_BUILD_PROFILES[0]
        suite = verification()
        suite.files[0].path = "part-000/test_http.py"
        request = initial_request(build_evidence())
        with patch(
            "core.v1.services.agents.runtime.quality_review.review_artifact",
            new_callable=AsyncMock,
        ) as reviewer:
            await check_verification(
                AsyncMock(),
                request,
                suite,
                {"TC-001"},
                {"REQ-001"},
                profile,
                partitions_reviewed=True,
            )
        focus = reviewer.await_args.kwargs["focus"]
        self.assertIn('"--import-mode=importlib"', focus)
        self.assertIn("collects equal basenames at distinct paths", focus)
        self.assertIn("AIAE_ACCEPTANCE_ADMIN_EMAIL", focus)
        self.assertIn("subprocess launches of application-local commands", focus)
        sent = reviewer.await_args.args[1]
        self.assertNotIn(
            "html_prototype", {s.category for s in sent.sources}
        )

    async def test_a_disputed_case_receives_a_scoped_semantic_review(self):
        evidence = build_evidence(
            cases={
                "TC-001": "REQ-001: GET / succeeds with status 200.",
                "TC-002": "REQ-001: Reject an invalid payload.",
            }
        )
        feedback = AIMessage(role="user", text="TC-001: The setup discarded its error.")
        request = initial_request(replace(evidence, review_messages=(feedback,)))
        suite = verification()
        suite.files[0].path = "part-000/test_http.py"
        suite.files.append(
            suite.files[0].model_copy(
                update={
                    "path": "part-001/test_other.py",
                    "content": suite.files[0].content.replace(
                        "test_home", "test_other"
                    ),
                }
            )
        )
        suite.cases.append(
            suite.cases[0].model_copy(
                update={
                    "test_id": "TC-002",
                    "test_name": "test_other",
                }
            )
        )
        with patch(
            "core.v1.services.agents.runtime.quality_review.review_artifact",
            new_callable=AsyncMock,
        ) as reviewer:
            await check_verification(
                AsyncMock(),
                request,
                suite,
                {"TC-001", "TC-002"},
                {"REQ-001"},
                build_test_profile(),
                partitions_reviewed=True,
                review_case_ids={"TC-001"},
            )
        _, scoped, candidate = reviewer.await_args.args
        options = reviewer.await_args.kwargs
        self.assertEqual(options["required_coverage_ids"], {"TC-001"})
        self.assertIn(
            "Review only these selected original cases: TC-001.", options["focus"]
        )
        self.assertNotIn(
            "The independent partition reviews already checked", options["focus"]
        )
        self.assertEqual([case.test_id for case in candidate.cases], ["TC-001"])
        self.assertEqual(candidate.files, suite.files[:1])
        baseline = next(s for s in scoped.sources if s.category == "test_case_baseline")
        self.assertNotIn("TC-002", baseline.content)
        self.assertTrue(any(feedback.text in s.content for s in scoped.sources))

    async def test_review_feedback_reopens_inherited_and_cached_case_review(self):
        evidence = build_evidence()
        original = initial_request(evidence)
        feedback = AIMessage(
            role="user",
            text="TC-002: The setup returns an error. Verify its result before use.",
        )
        request = initial_request(replace(evidence, review_messages=(feedback,)))
        suite = verification()
        suite.files[0].path = "part-000/test_http.py"
        suite.files.append(
            suite.files[0].model_copy(
                update={
                    "path": "part-001/test_other.py",
                    "content": suite.files[0].content.replace(
                        "test_home", "test_other"
                    ),
                }
            )
        )
        suite.cases.append(
            suite.cases[0].model_copy(
                update={"test_id": "TC-002", "test_name": "test_other"}
            )
        )
        profile = build_test_profile()
        previous = BuildBundle(
            prompt_version="fixture",
            inputs=input_manifest(evidence),
            status="checks_passed",
            project=profiled_project(),
            runtime=profile,
            verification=suite,
            verification_policy_sha256=verification_policy(original, suite, profile),
            checks=[check()],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
        )
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.drafting.check_verification",
                new_callable=AsyncMock,
            ) as review,
        ):
            root = Path(directory)
            settings = BuildConfig(_env_file=None, AIAE_BUILD_ROOT=root)
            save_snapshot(
                verification_checkpoint(
                    original, profile, root / "verification-cache", "image"
                ),
                suite,
            )
            args = (
                AsyncMock(),
                request,
                profile,
                previous,
                settings,
                "image",
                {"TC-001", "TC-002"},
                {"REQ-001"},
                lambda *_: None,
                None,
            )
            for _ in range(2):
                result, revisions = await _prepare_verification(
                    *args, task_id="TASK-001", task_test_ids={"TC-001"}
                )
                self.assertEqual((result, revisions), (suite, []))
            review.assert_awaited_once()
            checked = review.await_args
            self.assertEqual(checked.kwargs["review_case_ids"], {"TC-001", "TC-002"})
            self.assertTrue(
                any(
                    feedback.text in source.content
                    for source in checked.args[1].sources
                )
            )

    def test_saved_decisions_are_shared_with_qa_and_bind_the_cache(self):
        evidence = build_evidence()
        decision = AIMessage(role="user", text="Use an immutable account identifier.")
        previous = initial_request(evidence)
        decided = initial_request(replace(evidence, decision_messages=(decision,)))
        source = next(
            source
            for source in decided.sources
            if source.category == "recorded_project_decisions"
        )
        self.assertEqual(source.content, decision.text)
        suite = verification()
        self.assertNotEqual(
            verification_policy(previous, suite, None),
            verification_policy(decided, suite, None),
        )
        root = Path("fixtures")
        self.assertNotEqual(
            verification_checkpoint(previous, None, root, "image"),
            verification_checkpoint(decided, None, root, "image"),
        )

    def test_policy_changes_when_controller_rules_change(self):
        request = initial_request(build_evidence())
        suite = verification()
        path = "core.v1.services.build.verification_generation."
        with patch(path + "verification_policy_identity", return_value="old"):
            old = verification_policy(request, suite, None)
        with patch(path + "verification_policy_identity", return_value="new"):
            self.assertNotEqual(old, verification_policy(request, suite, None))

    def test_case_review_prompt_change_expires_an_inherited_pass(self):
        request = initial_request(build_evidence())
        suite = verification()
        original = verification_policy(request, suite, None)
        from core.v1.services.build import verification_generation as qa

        read = qa._load_templates

        def revised_prompt(document: str) -> dict[str, str]:
            templates = read(document)
            if document == "build/verification_review_messages":
                return {k: v + " Check prerequisites." for k, v in templates.items()}
            return templates

        with patch.object(qa, "_load_templates", revised_prompt):
            self.assertEqual(original, verification_policy(request, suite, None))
            refreshed = qa._verification_policy()
        with patch.object(qa, "_VERIFICATION_POLICY", refreshed):
            self.assertNotEqual(original, verification_policy(request, suite, None))

    def test_resident_policy_is_stable_until_a_new_worker_loads_changed_code(self):
        from core.v1.services.build import verification_generation as qa

        current = qa.verification_policy_identity()
        original = Path.read_bytes

        def changed(path: Path) -> bytes:
            body = original(path)
            if path.name == "native_contract.py":
                return body + b"\n# New validator"
            return body

        with patch.object(Path, "read_bytes", changed):
            self.assertEqual(current, qa.verification_policy_identity())
            self.assertNotEqual(current, qa._verification_policy())

    def test_feature_assignment_change_expires_inherited_verification(self):
        request = initial_request(build_evidence())
        suite = verification()
        before = verification_policy(request, suite, None)
        with patch(
            "core.v1.services.build.verification_generation._case_features",
            return_value={"TC-001": ["Different requirement"]},
        ):
            self.assertNotEqual(before, verification_policy(request, suite, None))

    def test_delivery_changes_invalidate_build_recovery_but_not_qa(self):
        request = initial_request(build_evidence())
        suite = verification()
        root = Path("fixtures")
        path = (
            "core.v1.services.build.verification_generation.generation_policy_identity"
        )
        with patch(path, return_value="delivery-old"):
            cached_policy = verification_policy(request, suite, None)
            cached_suite = verification_checkpoint(request, None, root, "image")
            saved_build = verification_checkpoint(
                request, None, root, "image", for_build_recovery=True
            )
        with patch(path, return_value="delivery-new"):
            self.assertEqual(cached_policy, verification_policy(request, suite, None))
            self.assertEqual(
                cached_suite, verification_checkpoint(request, None, root, "image")
            )
            self.assertNotEqual(
                saved_build,
                verification_checkpoint(
                    request, None, root, "image", for_build_recovery=True
                ),
            )

    def test_policy_binds_test_bytes_and_ignores_coding_only_messages(self):
        request = initial_request(build_evidence())
        suite = verification()
        old = verification_policy(request, suite, None)
        suite.files[0].content += "\n# controlled QA correction\n"
        self.assertNotEqual(old, verification_policy(request, suite, None))
        self.assertEqual(
            verification_policy(request, suite, None),
            verification_policy(
                replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(role="user", text="Implement next feature"),
                    ),
                ),
                suite,
                None,
            ),
        )

    async def test_legacy_qa_is_requalified_before_any_application_execution(self):
        evidence = build_evidence()
        profile = build_test_profile()
        previous = BuildBundle(
            prompt_version="legacy",
            inputs=input_manifest(evidence),
            status="checks_failed",
            project=profiled_project(),
            runtime=profile,
            verification=verification(),
            checks=[check()],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
        )
        path = "core.v1.services.build.drafting."
        with (
            TemporaryDirectory() as directory,
            patch(path + "previous_build", return_value=previous),
            patch(path + "assess_readiness", new=AsyncMock(return_value=None)),
            patch(
                path + "image_identity", new=AsyncMock(return_value="sha256:fixture")
            ),
            patch(path + "runtime_seeds", new=AsyncMock(return_value=[])),
            patch(
                path + "check_verification",
                new=AsyncMock(
                    side_effect=ConflictError("QA review rejected inherited suite")
                ),
            ) as review,
            patch(path + "DockerBuildRunner") as runner,
        ):
            with self.assertRaisesRegex(ConflictError, "QA review rejected"):
                await draft_build(
                    AsyncMock(),
                    evidence,
                    BuildConfig(
                        _env_file=None,
                        AIAE_BUILD_ENABLED=True,
                        AIAE_BUILD_ROOT=Path(directory),
                        AIAE_BUILD_PROFILES=[profile],
                    ),
                )
            review.assert_awaited_once()
            runner.assert_not_called()
