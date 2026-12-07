"""Targeted context repair preserves good statements and real validation gates."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.package_revision import (
    PackageRevision,
    StatementEdit,
    apply_revision,
    revise_package,
)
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

    async def test_later_reviews_keep_all_prior_findings_and_current_candidate(self):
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
            for text in ("Persist settings after restart", "Expire inactive leases")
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
        final_request = reviewer.call_args.args[1]
        final_review_text = "\n".join(
            message.text for message in final_request.messages
        )
        self.assertIn("Persistent settings required", final_review_text)
        self.assertIn("Lease expiry required", final_review_text)
        self.assertIn("CURRENT candidate", final_review_text)
        self.assertEqual(
            [item.text for item in result.output.sections[0].statements][-2:],
            ["Persist settings after restart", "Expire inactive leases"],
        )
        self.assertEqual(sum(p["step"] == "refining" for p in progress), 2)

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
