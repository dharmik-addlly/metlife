"""Exercise the Catalog and Architecture draft entry points.

Keep the approved baseline and context available to their independent reviewers.
"""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.data_design.catalog_repair import (
    catalog_draft_request,
    compact_catalog_sources,
)
from core.v1.services.data_design.schemas import DataSourceCatalog
from core.v1.services.delivery_stages.service import _draft_architecture
from tests.agent_stream_results import LifecycleProvider
from tests.delivery_stage_results import azure_architecture


class DesignWriterContextTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        doc, formal = uuid4(), uuid4()
        self.ui = [
            f"On screen {n}, keep the selected customer visible in the header "
            "while their task list is being prepared."
            for n in range(6)
        ]
        self.data = "Record the original receipt date for every distinct enquiry."
        self.deny = (
            "Deny staff outside the approved workspace access to customer initials."
        )
        self.decision = (
            "Hold the second enquiry on the same active lead "
            "until the first workflow finishes."
        )
        self.clauses = self.ui + [self.data]
        body = "\n".join(
            f"- **Supported:** {clause} [source 1]" for clause in self.clauses
        )
        self.context = AISource(
            uuid4(),
            "context-package.md",
            "context_package",
            "text/markdown",
            "# Context Package\n\n## Application\n\n"
            + body
            + "\n\n## Access and decisions\n\n- **Supported:** "
            + self.deny
            + " [source 1]\n- **Supported:** "
            + self.decision
            + " [source 2]\n"
            + "\n## Source register\n\n"
            + f"- Source: [source 1] [Brief | {doc}]\n"
            + f"- Formal answer: [source 2] [Intake | {formal}]",
        )
        self.baseline = AISource(
            uuid4(),
            "baseline.md",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n\n## REQ-001 · Screen actions\n\n"
            "- **Evidence:** [Approved Context Package]\n"
            "- **Implementation details:**\n"
            + "\n".join(
                f"- **User Experience (specified):** {quote}" for quote in self.ui
            )
            + f"\n- **Data (specified):** {self.data}\n\n## Evidence Source\n\n"
            + f"- [Approved Context Package]: [{self.context.display_name} "
            + f"| {self.context.artifact_id}]",
        )

    def assert_packet(self, sources):
        context = next(s for s in sources if s.category == "context_package")
        baseline = next(s for s in sources if s.category == "requirement_baseline")
        self.assertEqual(context.artifact_id, self.context.artifact_id)
        self.assertIn("See REQ-001 User Experience 6", context.content)
        for quote in self.ui:
            self.assertNotIn(quote, context.content)
            self.assertIn(quote, baseline.content)
        self.assertIn(self.data, context.content)
        self.assertIn("- **Supported:** " + self.deny, context.content)
        self.assertIn("- **Supported:** " + self.decision, context.content)
        self.assertLess(
            len(context.content.encode()), len(self.context.content.encode())
        )

    def test_catalog_uses_verified_rule_owners_only_on_the_first_draft(self):
        request = AIRequest(
            "Inventory",
            (),
            (self.context, self.baseline),
            DataSourceCatalog,
            "fake",
            "v1",
            "low",
        )
        self.assert_packet(catalog_draft_request(request).sources)
        for source, baseline in (
            (
                self.context,
                replace(
                    self.baseline,
                    content=self.baseline.content.replace(
                        str(self.context.artifact_id), str(uuid4())
                    ),
                ),
            ),
            (
                replace(
                    self.context,
                    content=self.context.content.replace(
                        "- **Supported:**", "- **Assumption:**", 1
                    ),
                ),
                self.baseline,
            ),
        ):
            candidate = replace(request, sources=(source, baseline))
            self.assertEqual(
                catalog_draft_request(candidate).sources,
                compact_catalog_sources(candidate.sources),
            )
        self.assertEqual(
            catalog_draft_request(replace(request, recovery=True)).sources,
            request.sources,
        )

    async def test_architecture_writer_uses_packet_and_reviewer_receives_all_clauses(
        self,
    ):
        evidence = SimpleNamespace(
            source=self.baseline,
            additional=(SimpleNamespace(source=self.context),),
            prior=None,
            generation_messages=(),
            review_messages=(),
        )

        async def review(provider, request, *args, review_request, **kwargs):
            self.assert_packet(request.sources)
            checked = next(
                s for s in review_request.sources if s.category == "context_package"
            )
            self.assertEqual(checked.content, self.context.content)
            return azure_architecture()

        with patch(
            "core.v1.services.delivery_stages.service.reviewed_draft",
            side_effect=review,
        ) as call:
            await _draft_architecture(
                evidence, LifecycleProvider([]), None, (), [], None
            )
        call.assert_awaited_once()

    def test_shared_denial_and_ambiguous_owners_keep_qualifying_rules_inline(self):
        text = self.context.content.replace(
            "\n\n## Access and decisions",
            "\n- **Supported:** "
            + self.deny
            + " [source 1]\n\n## Access and decisions",
        )
        context = replace(self.context, content=text)
        joins = self.baseline.content.replace(
            "\n## Evidence Source",
            "\n## REQ-002 · Shared operation\n\n"
            + f"- **User Experience (specified):** {self.ui[0]}\n\n## Evidence Source",
        )
        for original, baseline, needed in (
            (context, self.baseline, self.ui),
            (self.context, replace(self.baseline, content=joins), self.ui[:1]),
        ):
            candidate = AIRequest(
                "Inventory",
                (),
                (original, baseline),
                DataSourceCatalog,
                "fake",
                "v1",
                "low",
            )
            prepared = catalog_draft_request(candidate)
            for quote in needed:
                self.assertIn(quote, prepared.sources[0].content)
