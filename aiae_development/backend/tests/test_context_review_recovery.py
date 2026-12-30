"""Exercise review recovery through the real Context audit and cache boundary."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
)
from core.v1.services.agents.runtime.schemas import ContextPackageOutput
from core.v1.services.context import context_package_service as service
from core.v1.services.context.permission_evidence import (
    PermissionEvidence,
    PermissionReview,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from utils.v1.errors import ProviderUnavailableError


class ContextReviewRecoveryTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2)
        )
        rule = "Editors can update assigned articles."
        source = AISource(uuid4(), "Policy", "source_document", "text/plain", rule)
        sources = SimpleNamespace(sources=(source,))
        self.request = service.ContextPackageService._provider_request(sources, ())
        self.evidence = PermissionEvidence(sources, (), ())
        self.package = ContextPackageOutput(
            sections=[
                dict(
                    heading="Rules",
                    statements=[
                        dict(
                            text=rule,
                            classification="supported",
                            source_references=[str(source.artifact_id)],
                        ),
                        dict(
                            text="Permission",
                            classification="supported",
                            source_references=[str(source.artifact_id)],
                            permission=dict(
                                role="Editor",
                                action="update",
                                scope="assigned articles",
                            ),
                        ),
                    ],
                )
            ]
        )
        self.policy = _agent_result(
            PermissionReview(
                decisions=[
                    dict(
                        grant_id="GRANT1",
                        status="supported",
                        evidence=["P1"],
                        reason="The policy allows this.",
                    )
                ]
            ),
            "policy",
        )
        self.coverage = _agent_result(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=rule,
                        candidate_location="/sections/0/statements/0/text",
                        candidate_quote=rule,
                        explanation="Matches the policy.",
                        status="covered",
                    )
                ],
                findings=[],
                decision_checks=[],
            ),
            "coverage",
        )
        self.provider = AsyncMock()
        self.storage = MemoryArtifactStorage()

    async def audit(self):
        async with asyncio.timeout(2):
            return await service._audit_package(
                self.provider,
                self.request,
                self.package,
                [],
                None,
                self.storage,
                has_cases=False,
                permission_evidence=self.evidence,
            )

    async def test_exhausted_permission_verdict_preserves_slow_coverage_for_resume(
        self,
    ):
        started = asyncio.Event()
        finished = asyncio.Event()
        attempts = 0
        calls = []

        async def generate(request):
            nonlocal attempts
            calls.append(request.response_schema)
            if request.response_schema is PermissionReview:
                await started.wait()
                attempts += 1
                if attempts <= 2:
                    invalid = self.policy.output.model_copy(deep=True)
                    invalid.decisions[0].grant_id = "GRANT9"
                    if attempts == 2:
                        finished.set()
                    return _agent_result(invalid, "invalid")
                return self.policy
            started.set()
            await finished.wait()
            # Yield until the invalid sibling verdict reaches the orchestrator.
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            return self.coverage

        self.provider.generate.side_effect = generate
        with self.assertRaises(InvalidReviewResponseError) as failed:
            await self.audit()
        self.assertEqual(failed.exception.diagnostics["category"], "grant_ids")
        self.assertEqual(attempts, 2)
        resumed = await self.audit()
        self.assertEqual(calls.count(ArtifactQualityReview), 1)
        self.assertEqual(attempts, 3)
        self.assertEqual(resumed.input_token_count, self.policy.input_token_count)
        self.assertFalse(resumed.output.findings)
        self.request = replace(
            self.request,
            sources=(
                replace(
                    self.request.sources[0],
                    content=self.request.sources[0].content + "\nUpdates are logged.",
                ),
            ),
        )
        self.evidence = PermissionEvidence(
            SimpleNamespace(sources=self.request.sources), (), ()
        )
        await self.audit()
        self.assertEqual(calls.count(ArtifactQualityReview), 2)
        self.assertEqual(attempts, 4)

    async def test_invalid_coverage_cannot_hide_behind_an_access_finding(self):
        complete = asyncio.Event()
        error = InvalidReviewResponseError(
            diagnostics={"category": "missing_review_ids"}
        )

        async def invalid(*args, **kwargs):
            raise error

        async def discrepancy(*args, **kwargs):
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            complete.set()
            raise QualityReviewError(self.coverage.output)

        with (
            patch.object(service, "_audit_coverage", invalid),
            patch.object(service, "review_permissions", discrepancy),
            self.assertRaises(InvalidReviewResponseError) as failed,
        ):
            await self.audit()
        self.assertIs(failed.exception, error)
        self.assertTrue(complete.is_set())

    async def test_transport_failure_still_cancels_and_drains_coverage(self):
        started, drained = asyncio.Event(), asyncio.Event()

        async def generate(request):
            if request.response_schema is PermissionReview:
                await started.wait()
                raise ProviderUnavailableError("provider_unavailable")
            started.set()
            try:
                await asyncio.Future()
            finally:
                drained.set()

        self.provider.generate.side_effect = generate
        with self.assertRaises(ProviderUnavailableError) as failed:
            await self.audit()
        self.assertEqual(failed.exception.error_code, "provider_unavailable")
        self.assertTrue(drained.is_set())

    async def test_serial_invalid_verdict_does_not_start_a_second_review(self):
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 1),
            patch.object(
                service, "_audit_coverage", side_effect=InvalidReviewResponseError()
            ),
            self.assertRaises(InvalidReviewResponseError),
        ):
            await self.audit()
        self.provider.generate.assert_not_awaited()

    async def test_external_cancellation_drains_both_running_reviewers(self):
        started = asyncio.Event()
        running = set()

        async def generate(request):
            running.add(request.response_schema)
            if len(running) == 2:
                started.set()
            try:
                await asyncio.Future()
            finally:
                running.remove(request.response_schema)

        self.provider.generate.side_effect = generate
        async with asyncio.timeout(2):
            task = asyncio.create_task(self.audit())
            await started.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertFalse(running)
        self.assertFalse(self.storage.values)
