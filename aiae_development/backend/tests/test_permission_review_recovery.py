"""Exercise permission review corrections and resumable evidence binding offline."""

import json
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
)
from core.v1.services.agents.runtime.schemas import ContextPackageOutput
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    validation_summary,
)
from core.v1.services.context.context_evidence import ContextEvidence
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.permission_evidence import (
    PermissionClarificationRequired,
    PermissionEvidence,
    PermissionReview,
    review_permissions,
)
from core.v1.services.context.source_context_builder import SourceContext
from model.database.v1 import Message
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result


class PermissionRecoveryTests(IsolatedAsyncioTestCase):
    def setUp(self):
        policy = AISource(
            uuid4(),
            "Roles",
            "source_document",
            "text/plain",
            "Members can inspect tasks.\nOnly current assignments qualify.",
        )
        exception = replace(
            policy,
            artifact_id=uuid4(),
            display_name="Restriction",
            content="Suspended users cannot inspect tasks.",
        )
        sources = SourceContext(
            uuid4(),
            "test",
            (policy.artifact_id, exception.artifact_id),
            (policy, exception),
            (),
            (),
            None,
            (),
        )
        answer = Message(id=uuid4(), sequence_no=1, body="No access after withdrawal.")
        record = ContextEvidence._answer_record(answer, "What if consent is withdrawn?")
        self.evidence = PermissionEvidence(sources, (answer,), (record,))
        self.package = ContextPackageOutput(
            sections=[
                dict(
                    heading="Access",
                    statements=[
                        dict(
                            text="Permission",
                            classification="supported",
                            source_references=[str(policy.artifact_id), str(answer.id)],
                            permission=dict(
                                role=f"Team member {i}",
                                action="inspect",
                                scope="assigned tasks until withdrawal",
                                rule_id=f"R{i}",
                            ),
                        )
                        for i in range(1, 9)
                    ]
                    + [
                        dict(
                            text="Which teams are in scope?", classification="open_item"
                        )
                    ],
                )
            ]
        )
        self.storage = MemoryArtifactStorage()
        self.provider = AsyncMock()

    @staticmethod
    def reply(ids, *, missing=(), extra=(), denied=(), unassigned_actions=()):
        decisions = []
        for i in ids:
            selected = ["P1", "P2"]
            if i not in missing:
                selected.append("S2")
            if i in extra:
                selected.append("P3")
            decisions.append(
                dict(
                    grant_id=f"GRANT{i}",
                    status="denied" if i in denied else "supported",
                    evidence=["P3"] if i in denied else selected,
                    reason="Private reviewer reasoning.",
                )
            )
        return _agent_result(
            PermissionReview(
                decisions=decisions, unassigned_actions=list(unassigned_actions)
            ),
            "access",
        )

    async def review(self, *results, cached_only=False):
        self.provider.generate.side_effect = results
        request = ContextPackageService._provider_request(
            self.evidence.sources, self.evidence.answers, self.evidence.records
        )
        return await review_permissions(
            self.provider,
            request,
            self.package,
            evidence=self.evidence,
            storage=self.storage,
            cached_only=cached_only,
            full_coverage=True,
        )

    async def test_omitted_action_requires_a_bound_question_and_survives_retry(self):
        self.evidence = replace(self.evidence, clarify=True)
        trigger = "A supervisor may request rescheduling. A separate user confirms it."
        source = self.evidence.sources.sources[1]
        context = replace(
            self.evidence.sources,
            sources=(
                self.evidence.sources.sources[0],
                replace(source, content=trigger),
            ),
        )
        self.evidence = replace(self.evidence, sources=context)
        question = "Which role may confirm a rescheduling request?"
        first = self.reply(
            range(1, 9),
            missing=(8,),
            unassigned_actions=[
                dict(
                    question=question,
                    reason="The confirmer is unspecified.",
                    evidence=["P3"],
                )
            ],
        )
        second = self.reply((8,))
        for cached_only in (False, True):
            with self.assertRaises(PermissionClarificationRequired) as raised:
                await self.review(first, second, cached_only=cached_only)
            (gap,) = raised.exception.questions
            self.assertEqual(gap.question, question)
            self.assertTrue(gap.required)
            self.assertEqual(
                gap.source_references, [f"[Restriction | {source.artifact_id}]"]
            )
        self.assertEqual(self.provider.generate.await_count, 2)
        self.assertIn(
            "unassigned_actions",
            self.provider.generate.await_args.args[0].system_instruction,
        )
        self.assertEqual(len(self.package.sections[0].statements), 9)

    async def test_unassigned_action_blocks_deferred_revision_and_unbound_ids(self):
        gap = dict(
            question="Who may schedule an inspection?",
            reason="An inspection does not establish scheduling authority.",
            evidence=["P1"],
        )
        result = self.reply(range(1, 9), unassigned_actions=[gap])
        with self.assertRaises(QualityReviewError) as raised:
            await self.review(result)
        (finding,) = raised.exception.review.findings
        self.assertIn(gap["question"], finding.correction)
        self.assertIn("Members can inspect tasks.", finding.evidence)
        self.assertIn(
            str(self.evidence.sources.sources[0].artifact_id), finding.evidence
        )
        self.storage.values.clear()
        for ids in (["P999"], ["P1", "P1"]):
            result = self.reply(
                range(1, 9), unassigned_actions=[dict(gap, evidence=ids)]
            )
            with self.assertRaises(InvalidReviewResponseError) as invalid:
                await self.review(result, result)
            self.assertEqual(
                invalid.exception.diagnostics["category"], "action_evidence"
            )
        self.assertFalse(self.storage.values)

    async def test_four_then_three_failed_grants_keep_all_competing_evidence(self):
        result = await self.review(
            self.reply(range(1, 9), missing=(2, 4, 6), extra=(8,)),
            self.reply((2, 4, 6, 8), missing=(2, 4, 6)),
            self.reply((6, 4, 2)),
        )
        initial, second, third = [
            c.args[0] for c in self.provider.generate.await_args_list
        ]
        self.assertIn("extra S3", second.messages[-1].text)
        self.assertNotIn("GRANT8", third.messages[-1].text)
        for call, expected in ((second, [2, 4, 6, 8]), (third, [2, 4, 6])):
            self.assertTrue(call.recovery)
            self.assertIn("missing S2", call.messages[-1].text)
            self.assertEqual(initial.messages, call.messages[:-1])
            self.assertEqual(initial.system_instruction, call.system_instruction)
            self.assertEqual(initial.sources[:-1], call.sources[:-1])
            self.assertIn("P3\tSuspended users", call.sources[1].content)
            self.assertIn("What if consent is withdrawn?", call.messages[0].text)
            self.assertLess(
                len(call.sources[-1].content), len(initial.sources[-1].content)
            )
            candidate = json.loads(call.sources[-1].content)
            self.assertEqual(
                candidate["evidence_index"],
                {
                    "S1": [{"first_passage": 1, "last_passage": 2}],
                    "S2": [{"cite": "S2"}],
                    "S3": [{"first_passage": 3, "last_passage": 3}],
                },
            )
            self.assertNotIn("P1-P2", call.sources[-1].content)
            rows = candidate["sections"][0]["statements"]
            self.assertEqual(
                [r["grant_id"] for r in rows if "grant_id" in r],
                [f"GRANT{i}" for i in expected],
            )
            self.assertEqual(rows[0]["permission"]["role"], "Team member 1")
            self.assertEqual(rows[-1]["classification"], "open_item")
        self.assertEqual(result.input_token_count, 36)
        self.assertEqual(
            [c.candidate_location for c in result.output.coverage],
            [f"/sections/0/statements/{i}/text" for i in range(8)],
        )
        for check in result.output.coverage:
            self.assertIn(self.evidence.answers[0].body, check.evidence)

    async def exhaust(self):
        with self.assertRaises(InvalidReviewResponseError) as failed:
            await self.review(
                self.reply(range(1, 9), missing=(2, 4, 6, 8), denied=(1,)),
                self.reply((2, 4, 6, 8), missing=(2, 4, 6)),
                self.reply((2, 4, 6), missing=(2, 4, 6)),
            )
        self.assertEqual(self.provider.generate.await_count, 3)
        self.assertEqual(
            failed.exception.diagnostics, {"category": "supported_references"}
        )
        self.assertEqual(
            validation_summary(failed.exception),
            "Permission review could not verify 3 grants "
            "(citations did not match the listed sources).",
        )

    async def test_resume_rechecks_pending_only_and_preserves_adverse_findings(self):
        await self.exhaust()
        (payload,) = self.storage.values.values()
        self.assertEqual(
            {d["grant_id"] for d in json.loads(payload)["decisions"]},
            {"GRANT1", "GRANT3", "GRANT5", "GRANT7", "GRANT8"},
        )
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(cached_only=True)
        self.assertEqual(self.provider.generate.await_count, 3)
        with self.assertRaises(QualityReviewError) as resumed:
            await self.review(self.reply((2, 4, 6)))
        self.assertFalse(
            any("permission-partial/" in key for key in self.storage.values)
        )
        call = self.provider.generate.await_args.args[0]
        self.assertTrue(call.recovery)
        self.assertIn("GRANT2, GRANT4, GRANT6", call.messages[-1].text)
        (finding,) = resumed.exception.review.findings
        self.assertIn("denied", finding.correction)
        with self.assertRaises(QualityReviewError) as cached:
            await self.review(cached_only=True)
        self.assertEqual(cached.exception.review, resumed.exception.review)
        self.assertEqual(cached.exception.usage[0].input_token_count, 0)
        self.assertEqual(self.provider.generate.await_count, 4)

    async def test_tampered_checkpoint_and_changed_evidence_force_fresh_review(self):
        await self.exhaust()
        (key,) = self.storage.values
        original = self.storage.values[key]
        self.storage.values[key] = original.replace(b"Suspended users", b"Tampered")
        await self.review(self.reply(range(1, 9)))
        self.assertFalse(self.provider.generate.await_args.args[0].recovery)
        self.storage.values = {key: original}
        self.evidence.answers[0].body = "Only archived tasks after withdrawal."
        await self.review(self.reply(range(1, 9)))
        self.assertFalse(self.provider.generate.await_args.args[0].recovery)

    async def test_unscoped_schema_failure_gets_one_retry_and_safe_summary(self):
        error = StructuredResponseError(
            PermissionReview,
            "schema",
            "Private content",
            issues=[{"path": ["Private field"]}],
            raw="Private response",
        )
        with self.assertRaises(InvalidReviewResponseError) as failed:
            await self.review(error, error)
        self.assertEqual(self.provider.generate.await_count, 2)
        self.assertEqual(failed.exception.diagnostics, {"category": "schema"})
        self.assertNotIn("Private", validation_summary(failed.exception))
        self.assertFalse(self.storage.values)
