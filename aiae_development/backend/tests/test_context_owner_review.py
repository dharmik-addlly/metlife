"""Exercise owner revision review with the published record and real proof caches."""

import json
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    ContextPermission,
    SourceInventoryItem,
)
from core.v1.services.context.context_evidence import GroundingRecord
from core.v1.services.context.context_package_service import (
    ContextPackageService,
    _audit_owner_revision,
    _ContextUsage,
)
from core.v1.services.context.context_records import (
    read_context_record,
    save_context_record,
)
from core.v1.services.context.package_review import (
    ContextChange,
    unchanged_inventory_proofs,
)
from core.v1.services.context.package_revision import (
    PackageRevision,
    StatementEdit,
    saved_package,
)
from core.v1.services.context.permission_evidence import (
    PermissionEvidence,
    PermissionReview,
)
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.requirements.generation_service import _reviewed_change
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from utils.v1.enum import MessageSenderType

PATH = "/sections/0/statements/0/text"


class OwnerReviewTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.old = "Use a blue sidebar."
        self.new = "Use a navy sidebar."
        self.rule = "Members can read their own records."
        self.source = AISource(
            uuid4(),
            "Brief.txt",
            "source_document",
            "text/plain",
            self.old + "\n" + self.rule,
        )
        self.sources = SourceContext(
            uuid4(),
            "test",
            (self.source.artifact_id,),
            (self.source,),
            (),
            (),
            None,
            (),
        )
        self.note = GroundingRecord(uuid4(), 1, self.new, MessageSenderType.USER)
        self.permission = ContextPermission(
            role="Member", action="read", scope="own records"
        )
        self.draft = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Design", statements=[self.row(self.old)]
                ),
                ContextPackageSectionOutput(
                    heading="Permissions",
                    statements=[self.row("Permission", permission=self.permission)],
                ),
            ]
        )
        self.storage = MemoryArtifactStorage()
        self.artifact = uuid4()
        self.calls = []
        self.markdown = None
        self.append = False
        self.workflow_detail = None
        self.provider = AsyncMock()
        self.provider.generate.side_effect = self.generate
        self.meter = _ContextUsage(self.provider)
        _, self.markdown = await ContextPackageService._generate_markdown(
            self.meter,
            self.sources,
            self.sources,
            (),
            storage=self.storage,
        )
        await self.publish()
        self.assertCountEqual(self.calls, ["draft", "access", "coverage"])
        self.calls.clear()

    def row(self, text, **extra):
        return ContextPackageStatementOutput(
            text=text,
            classification="supported",
            source_references=[str(self.source.artifact_id)],
            **extra,
        )

    async def publish(self, grounding=()):
        await save_context_record(
            self.storage,
            self.artifact,
            self.markdown,
            self.sources,
            (),
            grounding,
            [],
            self.meter.review,
            owner_review=self.meter.owner_review,
        )

    async def generate(self, request):
        if request.response_schema is PermissionReview:
            phase = "access"
            output = PermissionReview(
                decisions=[
                    dict(
                        grant_id="GRANT1",
                        status="supported",
                        authority=self.permission,
                        evidence=[
                            dict(
                                reference=str(self.source.artifact_id), quote=self.rule
                            )
                        ],
                        reason="The role and scope are explicit.",
                    )
                ]
            )
        elif request.response_schema is PackageRevision:
            phase = "edit"
            row = self.row(self.new)
            if not self.append:
                original = saved_package(self.markdown).sections[0].statements[0]
                row.source_references = list(original.source_references)
            row.source_references.append(str(self.note.id))
            output = PackageRevision(
                edits=[
                    StatementEdit(
                        heading="UI inspiration" if self.append else "Design",
                        old_text=None if self.append else self.old,
                        statement=row,
                    )
                ]
            )
            if self.workflow_detail:
                workflow = self.row(self.workflow_detail)
                workflow.source_references.append(str(self.note.id))
                output.edits.append(
                    StatementEdit(heading="Design", old_text=None, statement=workflow)
                )
        elif request.response_schema is ContextPackageOutput:
            phase, output = "draft", self.draft
        else:
            phase = (
                "focused"
                if "For every EDIT" in request.system_instruction
                else "coverage"
            )
            quote = self.new if self.markdown else self.old
            ids = ["Sidebar"]
            if self.markdown:
                ids = (
                    ["CONTEXT-CHANGE", "EDIT1"]
                    if phase == "focused"
                    else ["CONTEXT-CHANGE"]
                )
                if self.workflow_detail:
                    ids.append("CONTEXT-CHANGE-2")
            output = ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=key,
                        status="covered",
                        candidate_quote=self.workflow_detail
                        if key == "CONTEXT-CHANGE-2"
                        else quote,
                        candidate_location="/sections/0/statements/1/text"
                        if key == "CONTEXT-CHANGE-2"
                        else "/sections/2/statements/0/text"
                        if self.append
                        else PATH,
                        explanation="Verified against the evidence.",
                    )
                    for key in ids
                ],
                findings=[],
                decision_checks=[],
            )
        self.calls.append(phase)
        return _agent_result(output, phase)

    async def revise(self, *older, preview=None):
        _, markdown = await ContextPackageService._generate_markdown(
            self.meter,
            self.sources,
            self.sources,
            (),
            grounding=(*older, self.note),
            prior_artifact_id=self.artifact,
            prior_markdown=self.markdown,
            feedback_id=self.note.id,
            storage=self.storage,
            preview=preview,
        )
        self.assertIn(self.new, markdown)
        self.assertIn(self.permission.as_text(), markdown)
        return markdown

    async def test_inventory_revision_rechecks_dependent_cases_and_changed_access(self):
        rules = [
            "R-01: Members may read their own records.",
            "R-02: Members may export one record.",
            "TC-01: Verify R-02 on a single record.",
            "TC-02: Verify TC-01 after reopening the page.",
            "TC-03: Check the read permission under R-01.",
        ]
        self.source = replace(self.source, content="\n".join(rules))
        self.sources = replace(self.sources, sources=(self.source,))
        ref = str(self.source.artifact_id)
        before = ContextPackageOutput(
            sections=[
                dict(
                    heading="Rules",
                    statements=[
                        *(self.row(text) for text in rules),
                        self.row(
                            "Permission",
                            permission=self.permission.model_copy(
                                update={"rule_id": "R-01"}
                            ),
                        ),
                        self.row(
                            "Permission",
                            permission=ContextPermission(
                                role="Member",
                                action="export",
                                scope="one record",
                                rule_id="R-02",
                            ),
                        ),
                    ],
                )
            ],
            source_inventory=[
                SourceInventoryItem(
                    identifier=text.split(":")[0],
                    quote=text,
                    source_reference=ref,
                    kind="case" if text.startswith("TC") else "need",
                )
                for text in rules
            ],
        )
        rows = before.sections[0].statements

        def proof(index, key):
            return dict(
                evidence=key,
                candidate_location=f"/sections/0/statements/{index}/text",
                candidate_quote=rows[index].text,
                status="covered",
                explanation="Verified.",
            )

        previous = ArtifactQualityReview(
            coverage=[
                *(proof(i, text.split(":")[0]) for i, text in enumerate(rules)),
                *(
                    proof(
                        i + 5,
                        f"GRANT{i + 1} "
                        + json.dumps([dict(reference=ref, quote=rules[i])]),
                    )
                    for i in range(2)
                ),
            ],
            findings=[],
            decision_checks=[],
        )
        note = replace(self.note, body="Limit export to one approved record.")
        after = before.model_copy(deep=True)
        edited = after.sections[0].statements
        edited[1].text = "R-02: Members may export one approved record."
        edited[1].source_references.append(str(note.id))
        edited[6] = self.row(
            "Permission",
            permission=ContextPermission(
                role="Member",
                action="export",
                scope="one approved record",
                rule_id="R-02",
            ),
        )
        edited[6].source_references.append(str(note.id))
        retained = unchanged_inventory_proofs(before, after, previous, note.body)
        self.assertEqual(set(retained), {"R-01", "TC-03"})
        self.assertFalse(
            unchanged_inventory_proofs(
                before,
                after,
                previous.model_copy(update={"coverage": previous.coverage[1:]}),
                note.body,
            )
        )
        self.assertFalse(
            unchanged_inventory_proofs(before, after, previous, "Also revise R-01.")
        )
        request = ContextPackageService._provider_request(
            self.sources, (), (note,), note.id
        )
        change = ContextChange.between(before, after)
        evidence = PermissionEvidence(self.sources, (), (note,))
        md = ContextPackageService._render_markdown(
            _agent_result(before, "old"), self.sources, ()
        )
        await save_context_record(
            self.storage,
            self.artifact,
            md,
            self.sources,
            (),
            (),
            before.source_inventory,
            previous,
        )
        record = await read_context_record(self.storage, self.artifact, md)

        async def review(sent):
            if sent.response_schema is PermissionReview:
                data = json.loads(sent.sources[-1].content)
                grants = data["sections"][0]["statements"]
                self.assertEqual(grants[0]["previous_grant_id"], "GRANT1")
                self.assertEqual(grants[1]["grant_id"], "GRANT2")
                return _agent_result(
                    PermissionReview(
                        decisions=[
                            dict(
                                grant_id="GRANT2",
                                status="supported",
                                authority=edited[6].permission,
                                evidence=[
                                    dict(reference=ref, quote=rules[1]),
                                    dict(reference=str(note.id), quote=note.body),
                                ],
                                reason="The owner narrowed the export scope.",
                            )
                        ]
                    ),
                    "access",
                )
            self.assertIn("TC-03", "\n".join(m.text for m in sent.messages))
            self.assertIn("TC-02", sent.sources[-1].content)
            refs = {}
            for message in sent.messages:
                if "Candidate field references: " in message.text:
                    refs = {
                        path: key
                        for key, path in json.loads(
                            message.text.split("Candidate field references: ")[-1]
                        ).items()
                    }
            matches = [
                dict(evidence=key, ref=refs[f"/sections/0/statements/{i}/text"])
                for i, key in [
                    (1, "R-02"),
                    (2, "TC-01"),
                    (3, "TC-02"),
                    (1, "CONTEXT-CHANGE"),
                    (6, "CONTEXT-CHANGE-2"),
                ]
            ]
            return _agent_result(
                sent.response_schema(matches=matches, gaps=[], decision_checks=[]),
                "coverage",
            )

        provider = AsyncMock()
        provider.generate.side_effect = review
        result = await _audit_owner_revision(
            provider,
            request,
            evidence,
            note.id,
            before,
            after,
            change,
            record,
            MemoryArtifactStorage(),
        )
        self.assertEqual(provider.generate.await_count, 2)
        change.require_proof(result.output)
        self.assertEqual(len(result.output.coverage), 9)
        self.assertEqual(
            sum(row.evidence.startswith("GRANT") for row in result.output.coverage), 2
        )
        self.assertTrue(
            all(check in result.output.coverage for check in retained.values())
        )

    async def test_unchanged_grants_and_full_coverage_are_reused_only_once(self):
        self.markdown = await self.revise()
        self.assertEqual(self.calls, ["edit", "focused"])
        self.assertEqual(
            {row.evidence for row in self.meter.review.coverage},
            {"CONTEXT-CHANGE", "EDIT1"},
        )
        old_note = self.note
        self.artifact = uuid4()
        await self.publish((old_note,))
        self.old, self.new = self.new, "Use a green sidebar."
        self.note = replace(self.note, id=uuid4(), sequence_no=2, body=self.new)
        self.calls.clear()
        await self.revise(old_note)
        self.assertCountEqual(self.calls, ["edit", "coverage", "access"])

    async def test_multi_edit_revision_prepares_before_review_and_reuses_exact_proofs(
        self,
    ):
        self.workflow_detail = "Show agent activity and who may approve release."
        self.note = replace(self.note, body=self.new + " " + self.workflow_detail)
        preview = Mock(starters={})
        preview.offer.side_effect = lambda *args, **kwargs: self.calls.append("plan")
        self.markdown = await self.revise(preview=preview)
        self.assertEqual(self.calls[:2], ["edit", "plan"])
        preview.offer.assert_called_once_with(
            self.markdown, stories=(), hold_writers=True
        )
        self.artifact = uuid4()
        await self.publish((self.note,))
        record = await read_context_record(self.storage, self.artifact, self.markdown)
        self.assertTrue(_reviewed_change(record, self.markdown))
        proof = next(
            c for c in record.review.coverage if c.evidence == "CONTEXT-CHANGE-2"
        )
        proof.candidate_location = PATH
        self.assertFalse(_reviewed_change(record, self.markdown))

    async def test_clean_full_mixed_revision_becomes_the_next_visual_baseline(self):
        self.workflow_detail = "Show agent activity and who may approve release."
        mixed_note = replace(self.note, body=self.new + " " + self.workflow_detail)
        self.note = mixed_note
        self.markdown = await self.revise()
        self.assertIn(self.workflow_detail, self.markdown)
        self.assertCountEqual(self.calls, ["edit", "coverage", "access"])
        self.assertEqual(self.meter.owner_review.feedback_id, mixed_note.id)
        self.artifact = uuid4()
        await self.publish((mixed_note,))
        self.workflow_detail = None
        self.old, self.new = self.new, "Use a green sidebar."
        self.note = replace(self.note, id=uuid4(), sequence_no=2, body=self.new)
        self.calls.clear()
        await self.revise(mixed_note)
        self.assertEqual(self.calls, ["edit", "focused"])
        self.assertIsNone(self.meter.owner_review)
        self.calls.clear()
        amended = replace(mixed_note, body=mixed_note.body + " Supervisors only.")
        await self.revise(amended)
        self.assertCountEqual(self.calls, ["edit", "coverage", "access"])

    async def test_changed_policy_in_candidate_requires_full_review_even_for_style_note(
        self,
    ):
        self.new = self.new + " Viewers may release email."
        await self.revise()
        self.assertCountEqual(self.calls, ["edit", "coverage", "access"])

    async def test_added_decision_does_not_match_prior_review(self):
        decision = replace(self.note, id=uuid4(), body="Only Supervisors may approve.")
        await self.revise(decision)
        self.assertCountEqual(self.calls, ["edit", "coverage", "access"])

    async def test_missing_permission_proof_requires_full_review(self):
        (key,) = [
            k
            for k, v in self.storage.values.items()
            if k.startswith("review-cache/") and b'"grant_id"' in v
        ]
        del self.storage.values[key]
        await self.revise()
        self.assertCountEqual(self.calls, ["edit", "coverage", "access"])

    async def test_appended_design_section_is_independently_checked(self):
        self.append = True
        markdown = await self.revise()
        self.assertIn("## UI inspiration", markdown)
        self.assertEqual(self.calls, ["edit", "focused"])

    async def test_stale_source_bytes_require_full_review(self):
        changed = replace(
            self.source, content=self.source.content + "\nReview updated."
        )
        self.sources = replace(self.sources, sources=(changed,))
        await self.revise()
        self.assertCountEqual(self.calls, ["edit", "coverage", "access"])

    def test_owning_paths_matches_markdown_table_row_identifiers(self):
        from core.v1.services.context.source_inventory import owning_paths

        pkg = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Account Access",
                    statements=[
                        self.row(
                            "| TD-01 | **Account access.** Sign up and sign in. |"
                        ),
                        self.row("TD-02: Privacy rules apply to every task."),
                        self.row("See TD-03 for deadline rules."),
                        self.row(
                            "Permission",
                            permission=ContextPermission(
                                role="User",
                                action="sign in",
                                scope="own account",
                                rule_id="TD-01",
                            ),
                        ),
                    ],
                )
            ]
        )
        paths = owning_paths(pkg, {"TD-01", "TD-02", "TD-03"})
        self.assertEqual(
            paths["TD-01"],
            {"/sections/0/statements/0/text", "/sections/0/statements/3/text"},
        )
        self.assertEqual(paths["TD-02"], {"/sections/0/statements/1/text"})
        self.assertNotIn("TD-03", paths)
