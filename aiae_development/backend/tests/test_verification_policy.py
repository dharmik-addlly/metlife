"""A tool/review upgrade must not silently trust inherited weaker native QA."""

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.drafting import draft_build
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
