"""Targeted context repair preserves good statements and real validation gates."""

import asyncio
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.context.context_package_service import (
    ContextPackageService,
    _review_level,
)
from core.v1.services.context.package_revision import (
    PackageRevision,
    StatementEdit,
    acceptance_cases,
    apply_revision,
    present_case_ids,
    revise_package,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from utils.v1.errors import ProviderUnavailableError


def statement(text):
    return ContextPackageStatementOutput(
        text=text, classification="supported", source_references=["source-id"]
    )


class ContextPackageRevisionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.package = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Rules",
                    statements=[
                        statement("Keep existing rule"),
                        statement("Correct this rule"),
                    ],
                )
            ]
        )

    def test_context_review_level_escalates_uncertain_or_complex_drafts(self):
        source = AISource(uuid4(), "Brief", "source_document", "text/plain", "Rules")
        answer = AIMessage("user", "Default to Low", ("Which priority?",))
        request = replace(
            initial_request(build_evidence()), messages=(answer,), sources=(source,)
        )
        self.assertEqual(
            _review_level(request, self.package, has_cases=False),
            gemini_config.GEMINI_THINKING_LEVEL,
        )
        for changed in (
            replace(request, recovery=True),
            replace(request, sources=(source, replace(source, artifact_id=uuid4()))),
            replace(request, sources=(replace(source, content="a" * 12_001),)),
            replace(request, sources=(replace(source, content=b"binary"),)),
            replace(request, messages=(AIMessage("user", "Not sure"),)),
        ):
            self.assertEqual(
                _review_level(changed, self.package, has_cases=False),
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            )
        self.assertEqual(
            _review_level(request, self.package, has_cases=True),
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        )
        self.package.sections[0].statements[0].classification = "open_item"
        self.assertEqual(
            _review_level(request, self.package, has_cases=False),
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        )

    async def test_later_reviews_keep_all_prior_findings_and_current_candidate(self):
        self.package.sections.extend(
            [
                ContextPackageSectionOutput(
                    heading="Related", statements=[statement("NEED-001 Related rule")]
                ),
                ContextPackageSectionOutput(
                    heading="Other", statements=[statement("Keep unrelated policy")]
                ),
            ]
        )

        def missing(evidence):
            return QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=evidence,
                            candidate_location="Rules",
                            status="missing",
                            explanation="Missing behavior",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
            )

        edits = [
            PackageRevision(
                edits=[
                    StatementEdit(
                        heading="Rules",
                        old_text=None,
                        statement=statement(text),
                    )
                ]
            )
            for text in (
                "Persist settings after restart",
                "NEED-001 Expire inactive leases",
            )
        ]
        provider = AsyncMock()
        provider.generate.side_effect = [_agent_result(edit, "edit") for edit in edits]
        clear = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Source",
                    candidate_location="Rules",
                    status="covered",
                    explanation="Both repairs checked",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        reviewer = AsyncMock(
            side_effect=[
                missing("Persistent settings required"),
                missing("Lease expiry required"),
                _agent_result(clear, "scoped"),
                _agent_result(clear, "review"),
            ]
        )
        request = initial_request(build_evidence())
        progress = []
        with (
            patch.object(
                ContextPackageService, "_provider_request", return_value=request
            ),
            patch.object(
                ContextPackageService,
                "_request_markdown",
                new=AsyncMock(
                    return_value=(_agent_result(self.package, "draft"), "draft"),
                ),
            ),
            patch.object(
                ContextPackageService, "_render_markdown", return_value="rendered"
            ),
            patch(
                "core.v1.services.context.context_package_service.review_artifact",
                reviewer,
            ),
        ):
            result, _ = await ContextPackageService._generate_markdown(
                provider,
                None,
                None,
                (),
                progress.append,
            )
        scoped, final = reviewer.call_args_list[-2:]
        self.assertFalse(scoped.kwargs["enforce_source_inventory"])
        self.assertEqual(
            [len(s.statements) for s in scoped.args[2].sections], [4, 1, 0]
        )
        self.assertEqual([len(s.statements) for s in final.args[2].sections], [4, 1, 1])
        self.assertFalse(final.kwargs["include_generation_contract"])
        self.assertTrue(final.kwargs["require_candidate_quotes"])
        self.assertIn("coverage", final.kwargs["review_instruction"].lower())
        self.assertEqual(
            final.kwargs["thinking_level"], gemini_config.GEMINI_REVIEW_THINKING_LEVEL
        )
        final_request = final.args[1]
        final_review_text = "\n".join(
            message.text for message in final_request.messages
        )
        self.assertIn("Persistent settings required", final_review_text)
        self.assertIn("Lease expiry required", final_review_text)
        self.assertIn("CURRENT candidate", final_review_text)
        self.assertEqual(
            [item.text for item in result.output.sections[0].statements][-2:],
            ["Persist settings after restart", "NEED-001 Expire inactive leases"],
        )
        self.assertEqual(sum(p["step"] == "refining" for p in progress), 2)

    def test_case_inventory_uses_table_rows_and_ignores_id_references(self):
        source = AISource(
            uuid4(),
            "brief.txt",
            "source_document",
            "text/plain",
            "Run T01 to T05.\n"
            "| Test ID | Setup | Expected decision |\n"
            "| --- | --- | --- |\n"
            "| Q-101 | Pending review | Hold |\n"
            "| C-106 | Saved decision | Replay |\n\n"
            "Case and rule\tWhat to test\tExpected outcome\n"
            "T01LN-01/02\tIntake\tOne lead\n"
            "T02\nLN-02/03\tReplay\tNo duplicate\n\n"
            "Rule\tOutcome\tTests\nLN-03\tHold\tT03",
        )
        self.assertEqual(
            list(acceptance_cases((source,))), ["Q-101", "C-106", "T01", "T02"]
        )

    async def test_missing_cases_are_batched_and_saved_before_full_review(self):
        ids = {f"AC-{i:03d}" for i in range(1, 50)}
        source = AISource(
            uuid4(),
            "brief.txt",
            "source_document",
            "text/plain",
            "Test ID\tExpected outcome\n"
            + "\n".join(f"{key}\tTest passes." for key in sorted(ids)),
        )
        request = replace(initial_request(build_evidence()), sources=(source,))
        provider = AsyncMock()
        request_batches = []
        pair_started = asyncio.Event()

        async def generate(request):
            batch = {
                line.split(":")[0]
                for line in request.messages[-1].text.splitlines()
                if line.startswith("AC-")
            }
            request_batches.append(batch)
            if len(request_batches) == 4:
                pair_started.set()
                raise ProviderUnavailableError("provider_timeout")
            # The fourth batch must start while the first is still waiting.
            if len(request_batches) == 1:
                await asyncio.wait_for(pair_started.wait(), 2)
            return _agent_result(
                PackageRevision(
                    edits=[
                        StatementEdit(
                            heading="Rules",
                            old_text=None,
                            statement=statement(f"{key}: Test passes.").model_copy(
                                update={"source_references": [str(source.artifact_id)]}
                            ),
                        )
                        for key in sorted(batch)
                    ]
                ),
                "repair",
            )

        def audit(_provider, audit_request, package, **_):
            self.assertEqual(present_case_ids(package), ids)
            return _agent_result(package, "full review")

        provider.generate.side_effect = generate
        draft = AsyncMock(return_value=(_agent_result(self.package, "draft"), "draft"))
        scope = (uuid4(), uuid4())
        options = dict(storage=MemoryArtifactStorage(), checkpoint_scope=scope)
        with (
            patch.object(
                ContextPackageService, "_provider_request", return_value=request
            ),
            patch.object(ContextPackageService, "_request_markdown", draft),
            patch.object(
                ContextPackageService, "_render_markdown", return_value="rendered"
            ),
            patch(
                "core.v1.services.context.context_package_service.review_artifact",
                side_effect=audit,
            ) as review,
            patch(
                "core.v1.services.context.context_package_service.InputFingerprint.build",
                return_value="approved",
            ),
        ):
            with self.assertRaises(ProviderUnavailableError):
                await ContextPackageService._generate_markdown(
                    provider, None, None, (), **options
                )
            review.assert_not_awaited()
            await ContextPackageService._generate_markdown(
                provider, None, None, (), **options
            )
        self.assertEqual([len(batch) for batch in request_batches], [16, 16, 16, 1, 1])
        self.assertEqual(request_batches[3], request_batches[4])
        self.assertTrue(request_batches[0].isdisjoint(request_batches[4]))
        self.assertEqual(set.union(*request_batches), ids)
        self.assertIn("AC-001", draft.await_args.args[1].messages[-1].text)
        draft.assert_awaited_once()
        review.assert_awaited_once()

    async def test_complete_oversized_patch_is_validated_in_bounded_groups(self):
        edits = [
            StatementEdit(
                heading="Rules", old_text=None, statement=statement(f"Add rule {i}.")
            ).model_dump(mode="json")
            for i in range(45)
        ]
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps({"edits": edits}), PackageRevision)
        provider = AsyncMock()
        provider.generate.side_effect = rejected.exception
        validated = []
        result = await revise_package(
            provider,
            initial_request(build_evidence()),
            self.package,
            "Add the missing rules.",
            validated.append,
        )
        self.assertEqual(len(result.output.sections[0].statements), 47)
        self.assertEqual(validated, [result])
        provider.generate.assert_awaited_once()

    async def test_oversized_patch_with_a_stale_anchor_is_not_partially_applied(self):
        edits = [
            StatementEdit(
                heading="Rules", old_text=None, statement=statement(f"Add rule {i}.")
            ).model_dump(mode="json")
            for i in range(40)
        ]
        edits.append(
            StatementEdit(
                heading="Rules", old_text="Missing anchor", statement=None
            ).model_dump(mode="json")
        )
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps({"edits": edits}), PackageRevision)
        provider = AsyncMock()
        provider.generate.side_effect = rejected.exception
        validated = []
        with self.assertRaisesRegex(ValueError, "uniquely match"):
            await revise_package(
                provider,
                initial_request(build_evidence()),
                self.package,
                "Repair.",
                validated.append,
            )
        self.assertEqual(len(self.package.sections[0].statements), 2)
        self.assertEqual(validated, [])

    async def test_review_timeout_resumes_the_validated_context_draft(self):
        provider = AsyncMock()
        draft = AsyncMock(return_value=(_agent_result(self.package, "draft"), "draft"))
        reviewed = AsyncMock(
            side_effect=[
                ProviderUnavailableError("provider_timeout"),
                _agent_result(self.package, "review"),
                _agent_result(self.package, "review after source change"),
            ]
        )
        with (
            patch.object(
                ContextPackageService,
                "_provider_request",
                return_value=initial_request(build_evidence()),
            ),
            patch.object(ContextPackageService, "_request_markdown", draft),
            patch.object(
                ContextPackageService, "_render_markdown", return_value="rendered"
            ),
            patch(
                "core.v1.services.context.context_package_service.review_artifact",
                reviewed,
            ),
            patch(
                "core.v1.services.context.context_package_service.InputFingerprint.build",
                side_effect=("approved", "approved", "changed"),
            ),
        ):
            options = dict(storage=MemoryArtifactStorage(), checkpoint_scope="attempt")
            with self.assertRaises(ProviderUnavailableError):
                await ContextPackageService._generate_markdown(
                    provider, None, None, (), **options
                )
            result, _ = await ContextPackageService._generate_markdown(
                provider, None, None, (), **options
            )
            draft.assert_awaited_once()
            await ContextPackageService._generate_markdown(
                provider, None, None, (), **options
            )
        self.assertEqual(result.output, self.package)
        self.assertEqual(draft.await_count, 2)
        self.assertEqual(reviewed.await_count, 3)

    def test_patch_preserves_unrelated_content_and_does_not_mutate_original(self):
        result = apply_revision(
            self.package,
            PackageRevision(
                edits=[
                    StatementEdit(
                        heading="Rules",
                        old_text="Correct this rule",
                        statement=statement("Fixed rule"),
                    )
                ]
            ),
        )
        self.assertEqual(
            result.sections[0].statements[0], self.package.sections[0].statements[0]
        )
        self.assertEqual(
            self.package.sections[0].statements[1].text, "Correct this rule"
        )
        self.assertEqual(result.sections[0].statements[1].text, "Fixed rule")

    def test_missing_anchor_and_duplicate_append_are_rejected(self):
        for edit in [
            StatementEdit(heading="Rules", old_text="stale", statement=None),
            StatementEdit(
                heading="Unknown", old_text="stale", statement=statement("New")
            ),
            StatementEdit(
                heading="Rules",
                old_text=None,
                statement=statement("Keep existing rule"),
            ),
        ]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                apply_revision(self.package, PackageRevision(edits=[edit]))

    def test_missing_evidence_can_be_added_under_a_new_topic(self):
        topic = "Reminders and notifications"
        result = apply_revision(
            self.package,
            PackageRevision(
                edits=[
                    StatementEdit(
                        heading=topic,
                        old_text=None,
                        statement=statement(
                            "Users can choose when to receive a reminder"
                        ),
                    )
                ]
            ),
        )

        self.assertEqual(result.sections[0], self.package.sections[0])
        self.assertEqual([item.heading for item in result.sections], ["Rules", topic])

    async def test_rejected_edit_is_retried_and_assembled_package_is_validated(self):
        bad = PackageRevision(
            edits=[StatementEdit(heading="Rules", old_text="stale", statement=None)]
        )
        good = PackageRevision(
            edits=[
                StatementEdit(
                    heading="Rules", old_text=None, statement=statement("Missing rule")
                )
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            ProviderUnavailableError("provider_invalid_response"),
            _agent_result(bad, "bad"),
            _agent_result(good, "good"),
        ]
        validated = []
        request = replace(
            initial_request(build_evidence()),
            messages=(AIMessage(role="user", text="Approved context"),),
        )
        result = await revise_package(
            provider, request, self.package, "Missing rule", validated.append
        )
        self.assertEqual(len(validated), 1)
        self.assertIs(validated[0].output, result.output)
        self.assertEqual(len(result.output.sections[0].statements), 3)
        self.assertEqual(provider.generate.await_count, 3)
        followup = provider.generate.call_args_list[2].args[0]
        self.assertIs(followup.response_schema, PackageRevision)
        self.assertIn("uniquely match", followup.messages[-1].text)
