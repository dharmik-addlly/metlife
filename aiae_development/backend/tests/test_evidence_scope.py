"""Exercise context selection boundaries on initial drafts, recovery and repairs."""

import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.evidence_scope import draft_sources, repair_sources
from core.v1.services.data_design.flow_scope import compact_section_evidence
from core.v1.services.data_design.prompt_scope import scope_context
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    SyntheticDataset,
)
from core.v1.services.planning.schemas import TaskPlan
from core.v1.services.prototype.draft_cache import (
    _first_implementation_pass,
    reviewed_draft,
)
from core.v1.services.prototype.schemas import PrototypePlan
from core.v1.services.requirements.case_baseline import execution_controls
from tests.agent_stream_results import _agent_result


def source(category, content="approved"):
    return AISource(uuid4(), category, category, "text/plain", content)


def supported_context(*documents):
    rows = [
        f"- **Supported:** {line} [Brief | {doc.artifact_id}]"
        for doc in documents
        for line in doc.content.splitlines()
    ]
    register = [f"- Source: [Brief | {doc.artifact_id}]" for doc in documents]
    return source(
        "context_package",
        "# Context Package\n\n## Approved rules\n\n"
        + "\n".join(rows)
        + "\n\n## Source register\n"
        + "\n".join(register),
    )


class EvidenceScopeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.brd = source("business_requirements")
        self.rules = source("business_rules")
        self.extra = source("business_rules", b"binary")
        self.baseline = source("requirement_baseline")
        self.documents = (self.brd, self.rules, self.extra, source("data_dictionary"))
        self.sources = (self.baseline, *self.documents)

    def test_design_scope_preserves_complete_sections_and_falls_back_on_unknowns(self):
        text = """# Context Package

## REQ-001 Import

- **Supported:** Copy the record. [source 1]
- **Supported:** Reject invalid rows. [source 1]

## REQ-002 Export

- **Supported:** Export a report. [source 1]

## Shared

- **Supported:** Preserve audit history. [source 1]

## Access

- **Supported:** Permission · Viewer · Read · Assigned records only [source 1]

## Decisions

- **Supported:** Confirmed retention period. [source 2]

## Source register

- Source: [source 1] [Brief | 00000000-0000-4000-8000-000000000001]
- Formal answer: [source 2] [Response | 00000000-0000-4000-8000-000000000002]
"""
        context = source("context_package", text)
        inputs = (context, self.baseline)
        scoped, baseline = scope_context(inputs, owners={"REQ-001"})
        self.assertNotIn("Export a report", scoped.content)
        self.assertIn("Reject invalid rows", scoped.content)
        self.assertIn("Preserve audit history", scoped.content)
        self.assertIn("Assigned records only", scoped.content)
        self.assertIn("Confirmed retention period", scoped.content)
        self.assertIn("## Source register", scoped.content)
        self.assertFalse(scoped.cacheable)
        self.assertIs(baseline, self.baseline)
        self.assertEqual(context.content, text)
        self.assertIs(
            scope_context(inputs, owners={"REQ-001"}, references={"unknown"}),
            inputs,
        )
        self.assertIs(
            scope_context(
                inputs, owners={"REQ-001"}, references={"Shared; REQ-002 Export"}
            ),
            inputs,
        )
        pending = (replace(context, content=text.replace("Supported", "Open item", 1)),)
        self.assertIs(scope_context(pending, owners={"REQ-001"}), pending)

    def test_flow_sections_keep_every_supported_clause_and_protected_rule(self):
        rules = [f"Store the approved record {i}." for i in range(10)]
        rules.append("Do not grant permission without consent.")
        package = supported_context(source("business_rules", "\n".join(rules)))
        baseline = source("requirement_baseline", "# Requirement Story Baseline\n")
        grouped, unchanged = compact_section_evidence((package, baseline))
        self.assertIs(unchanged, baseline)
        self.assertLess(len(grouped.content), len(package.content))
        self.assertTrue(all(rule in grouped.content for rule in rules))
        self.assertIn("- **Supported:** " + rules[-1], grouped.content)
        self.assertIn("[source 1]", grouped.content)
        self.assertIn("- Source: [source 1] [Brief | ", grouped.content)
        self.assertIsNone(grouped.evidence_index)
        pending = replace(
            package,
            content=package.content.replace("**Supported:**", "**Open item:**", 1),
        )
        self.assertEqual(
            compact_section_evidence((pending, baseline)), (pending, baseline)
        )

    def test_design_preserves_uncited_documents(self):
        context = supported_context(self.brd)
        inputs = (context, *self.sources)
        self.assertEqual(
            draft_sources(
                inputs,
                {"context_package"},
                originals=self.documents,
            ),
            (context, self.baseline, *self.documents[1:]),
        )

    def test_source_register_or_partial_coverage_retains_new_rules(self):
        context = supported_context(self.brd)
        for text in (
            context.content.replace("approved [Brief", "older wording [Brief"),
            context.content.replace("**Supported:**", "**Assumption:**"),
            f"[BRD | {self.brd.artifact_id}]",
        ):
            inputs = (replace(context, content=text), *self.sources)
            self.assertEqual(
                draft_sources(inputs, set(), originals=self.documents), inputs
            )
        revised = replace(
            self.brd, content="approved\nExcept for withdrawn permission."
        )
        inputs = (context, self.baseline, revised)
        self.assertEqual(draft_sources(inputs, set(), originals=(revised,)), inputs)

    def test_initial_draft_requires_complete_contract_and_keeps_unrelated_inputs(self):
        for schema, kind in (
            (ArchitectureDesign, "data_flow_design"),
            (SyntheticDataset, "test_case_baseline"),
        ):
            inputs = (
                *self.sources,
                supported_context(self.brd, self.rules),
                source(kind),
                source("entity_relationship_design"),
            )
            request = AIRequest("draft", (), inputs, schema, "fixture", "v1", "low")
            draft = _first_implementation_pass(request, self.documents)
            self.assertEqual(draft.sources, (self.baseline, *inputs[3:]))
            self.assertEqual(request.sources, inputs)
            for other in (
                replace(request, recovery=True),
                replace(request, sources=inputs[:-1]),
                replace(request, sources=inputs[1:]),
                replace(request, sources=(*inputs, source("prior_design"))),
            ):
                self.assertEqual(
                    _first_implementation_pass(other, self.documents), other
                )

    def test_screen_planning_omits_only_previously_cited_business_text(self):
        inputs = (
            *self.sources,
            supported_context(self.rules),
            source("data_flow_design"),
            source("architecture_design"),
            source("test_case_baseline"),
            source("data_mapping_feasibility"),
            source("entity_relationship_design"),
        )
        request = AIRequest("draft", (), inputs, PrototypePlan, "fixture", "v1", "low")
        scoped = _first_implementation_pass(request, self.documents)
        self.assertIn(self.brd, scoped.sources)
        self.assertNotIn(self.rules, scoped.sources)

    def test_planner_links_the_exact_approved_rule_and_keeps_exceptions(self):
        quote = (
            "A withdrawal blocks any later release of the customer's approved email."
        )
        exception = "Release requires manual review [except for the sandbox queue]."
        document = source("business_rules", quote + "\n" + exception)
        context = supported_context(document)
        stories = source("requirement_baseline", "## REQ-001 · Release\n" + quote)
        row = dict(
            requirement_id="REQ-001", source_quote=quote, outcomes={"OBL-001": quote}
        )
        ledger = source("planning_obligations", json.dumps([row]))
        request = AIRequest(
            "draft",
            (),
            (context, document, stories, ledger),
            TaskPlan,
            "fixture",
            "v1",
            "low",
        )
        writer = _first_implementation_pass(request, (document,))
        ctx = next(s for s in writer.sources if s.category == "context_package")
        self.assertNotIn(document, writer.sources)
        self.assertNotIn(quote, ctx.content)
        self.assertIn(f"OBL-001 [Brief | {document.artifact_id}]", ctx.content)
        self.assertIn(exception, ctx.content)
        self.assertIn(quote, request.sources[0].content)
        for data in ([row, row], [dict(row, requirement_id="REQ-009")]):
            other = replace(
                request,
                sources=(context, stories, replace(ledger, content=json.dumps(data))),
            )
            self.assertEqual(
                _first_implementation_pass(other, ()).sources, other.sources
            )

    async def test_dataset_empty_focus_still_scopes_generation_and_reviews_originals(
        self,
    ):
        inputs = (
            *self.sources,
            supported_context(self.brd, self.rules),
            source("test_case_baseline"),
            source("entity_relationship_design"),
        )
        request = AIRequest(
            "draft", (), inputs, SyntheticDataset, "fixture", "v1", "low"
        )
        provider = AsyncMock()
        dataset = SyntheticDataset(
            title="Check access", tables=[], scenario_coverage=[], limitations=[]
        )
        provider.generate.return_value = _agent_result(dataset, "fixture")
        with patch("core.v1.services.prototype.draft_cache.review_artifact") as review:
            await reviewed_draft(
                provider,
                request,
                lambda _: None,
                "",
                [],
                None,
                review_request=request,
                original_documents=self.documents,
            )
        sent = provider.generate.await_args.args[0].sources
        self.assertNotIn(self.brd, sent)
        self.assertNotIn(self.rules, sent)
        self.assertIn(self.extra, sent)
        self.assertIn(self.brd, review.await_args.args[1].sources)
        self.assertIn(self.rules, review.await_args.args[1].sources)

    def test_unknown_repair_selection_keeps_all_evidence(self):
        for selected in (None, {str(uuid4()), str(self.brd.artifact_id)}):
            self.assertEqual(repair_sources(self.sources, selected), self.sources)
        self.assertEqual(
            repair_sources(self.sources, {str(self.rules.artifact_id)}),
            (self.baseline, self.rules, self.documents[-1]),
        )

    def test_legacy_calendar_setup_is_a_control_even_when_optional(self):
        section = (
            "## TC-027 · Local dates\n- **Mandatory:** No\n- **Preconditions:**\n"
            "- An authorized calendar and timezone test fixture is configured "
            "to offset the local calendar date from UTC.\n- **Steps:**\n1. Edit."
        )
        self.assertEqual(execution_controls({"TC-027": section}), {"TC-027"})

    def test_all_executable_cases_trigger_setup_repair(self):
        case = (
            "- **Mandatory:** Yes\n- **Preconditions:**\n"
            "- Test control: Inject a clock.\n- **Steps:**\n1. Advance time."
        )
        self.assertEqual(
            execution_controls(
                {
                    "active": case,
                    "optional": case.replace("Yes", "No"),
                    "blocked": case.replace(
                        "- Test", "- Blocked until: Policy approved.\n- Test"
                    ),
                    "deferred": case.replace(
                        "- Test", "- Post-deployment: Collect logs.\n- Test"
                    ),
                    "ordinary": case.replace("Test control:", "The user can"),
                }
            ),
            {"active", "optional"},
        )
