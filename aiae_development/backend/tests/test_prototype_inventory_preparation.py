"""Verify the Test Case review gate prepares only the matching Prototype writer."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.quality_review import ArtifactQualityReview
from core.v1.services.prototype.application_revision import PrototypePlanRevision
from core.v1.services.prototype.drafting import (
    draft_prototype,
    prepare_screen_inventory,
)
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeBrowserCheck,
    PrototypePlan,
)
from core.v1.services.requirements.rendering import RequirementsRenderer
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    test_cases_result,
)
from tests.build_fixture import build_evidence
from tests.prototype_fixture import application_output, prototype_plan
from utils.v1.errors import ProviderUnavailableError


class PrototypeInventoryPreparationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        evidence = build_evidence()
        self.evidence = replace(
            evidence,
            additional=tuple(
                item
                for item in evidence.additional
                if item.source.category
                not in {"implementation_plan", "synthetic_dataset", "html_prototype"}
            ),
        )
        source = AISource(
            uuid4(), "brief.md", "source_document", "text/plain", "Project brief"
        )
        self.documents = (source,)
        self.storage = MemoryArtifactStorage()

    async def test_case_gate_prepares_one_writer_and_prototype_rechecks_its_plan(self):
        plan = prototype_plan()
        prepare = LifecycleProvider([_agent_result(plan, "inventory")])
        prepare.generate = AsyncMock(wraps=prepare.generate)
        await prepare_screen_inventory(
            prepare, self.evidence, self.storage, self.documents
        )
        await prepare_screen_inventory(
            prepare, self.evidence, self.storage, self.documents
        )
        prepare.generate.assert_awaited_once()
        first_request = prepare.generate.await_args.args[0]
        self.assertIs(first_request.response_schema, PrototypePlan)
        changed_cases = replace(
            self.evidence,
            additional=tuple(
                replace(item, object_id=uuid4())
                if item.source.category == "test_case_baseline"
                else item
                for item in self.evidence.additional
            ),
        )
        for label, current, originals, reuse in (
            ("unchanged", self.evidence, self.documents, True),
            ("case version", changed_cases, self.documents, False),
            (
                "documents",
                self.evidence,
                (replace(self.documents[0], content="Revised brief"),),
                False,
            ),
            (
                "decisions",
                replace(
                    self.evidence,
                    decision_messages=(AIMessage("user", "Use two approvals."),),
                ),
                self.documents,
                False,
            ),
        ):
            with self.subTest(label=label):
                writes = [] if reuse else [_agent_result(plan, "fresh")]
                foreground = LifecycleProvider(
                    [*writes, _agent_result(application_output(), "html")]
                )
                foreground.generate = AsyncMock(wraps=foreground.generate)
                result = await draft_prototype(
                    foreground,
                    current,
                    storage=self.storage,
                    source_documents=originals,
                )
                self.assertEqual(result.output.plan.title, plan.title)
                calls = [
                    call.args[0].response_schema
                    for call in foreground.generate.await_args_list
                ]
                self.assertEqual(calls.count(PrototypePlan), 0 if reuse else 1)
                self.assertEqual(calls.count(PrototypeApplication), 1)
                if reuse:
                    self.assertIn(ArtifactQualityReview, calls)
                if label == "case version":
                    self.assertEqual(foreground.requests[0], first_request)

    async def test_missing_transition_and_mandatory_reload_share_one_repair(self):
        cases = test_cases_result().output
        cases.cases = cases.cases[:1]
        cases.cases[0].steps.append("Reload the page.")
        baseline = RequirementsRenderer.test_cases(
            cases, {"REQ-001"}, {"REQ-001-SC-01"}
        ).markdown
        evidence = replace(
            self.evidence,
            additional=tuple(
                replace(item, source=replace(item.source, content=baseline))
                if item.source.category == "test_case_baseline"
                else item
                for item in self.evidence.additional
            ),
        )
        bad = prototype_plan()
        bad.screens[0].interactions.clear()
        fixed = prototype_plan()
        fixed.browser_checks = [
            PrototypeBrowserCheck(
                title="Verify saved consent",
                screen_ids=["SCR-001"],
                test_ids=["TC-001"],
                steps=[
                    dict(action="click", selector="#save"),
                    dict(action="reload", selector="#consent"),
                    dict(action="text", selector="#consent", value="Confirmed"),
                ],
            )
        ]
        provider = LifecycleProvider(
            [
                _agent_result(bad, "inventory"),
                _agent_result(fixed, "repair"),
                _agent_result(application_output(), "app"),
            ]
        )
        with (
            patch("core.v1.services.prototype.drafting.prepare_prototype_browser"),
            patch(
                "core.v1.services.prototype.drafting.verify_rendered_navigation",
                return_value=(),
            ),
        ):
            await draft_prototype(provider, evidence)
        repairs = [
            r for r in provider.requests if r.response_schema is PrototypePlanRevision
        ]
        self.assertEqual(len(repairs), 1)
        feedback = repairs[0].messages[-1].text
        self.assertIn("has no planned transition from SCR-001 to SCR-002", feedback)
        self.assertIn(
            "actual browser reload and assert the approved result for TC-001", feedback
        )
        self.assertIn("test_case_baseline", {s.category for s in repairs[0].sources})

    async def test_reload_check_uses_the_linked_requirement_when_case_is_silent(self):
        cases = test_cases_result().output
        cases.cases = cases.cases[:1]
        baseline = RequirementsRenderer.test_cases(
            cases, {"REQ-001"}, {"REQ-001-SC-01"}
        ).markdown
        plan = prototype_plan()
        plan.coverage.append(
            plan.coverage[0].model_copy(
                update={
                    "requirement_id": "REQ-002",
                    "disposition": "no_ui",
                    "screen_ids": [],
                }
            )
        )
        plan.browser_checks = [
            PrototypeBrowserCheck(
                title="Review saved permission",
                screen_ids=["SCR-001"],
                test_ids=["TC-001"],
                steps=[
                    dict(action="click", selector="#save"),
                    dict(action="reload", selector="#consent"),
                    dict(action="text", selector="#consent", value="Confirmed"),
                ],
            )
        ]
        inputs = tuple(
            replace(item, source=replace(item.source, content=baseline))
            if item.source.category == "test_case_baseline"
            else item
            for item in self.evidence.additional
        )
        for rule, accepted in (
            ("The saved permission survives a page refresh.", True),
            ("The session token refreshes automatically.", False),
            ("The saved permission survives sign-out.", False),
        ):
            with self.subTest(rule=rule):
                source = replace(
                    self.evidence.source,
                    content=f"## REQ-001\n- **Data (specified):** {rule}\n"
                    "## REQ-002\n- **Data (specified):** Page refresh.",
                )
                evidence = replace(self.evidence, source=source, additional=inputs)

                async def review(provider, request, check, *args, **kwargs):
                    if request.response_schema is PrototypePlan:
                        check(plan)
                        return plan
                    return application_output()

                with (
                    patch("core.v1.services.prototype.drafting.reviewed_draft", review),
                    patch(
                        "core.v1.services.prototype.drafting.prepare_prototype_browser"
                    ),
                    patch(
                        "core.v1.services.prototype.drafting.verify_rendered_navigation",
                        return_value=(),
                    ),
                ):
                    if accepted:
                        await draft_prototype(AsyncMock(), evidence)
                    else:
                        with self.assertRaises(ProviderUnavailableError) as error:
                            await draft_prototype(AsyncMock(), evidence)
                        self.assertIn("reload", error.exception.detail)

    async def test_approval_joins_the_writer_then_repairs_invalid_inventory(self):
        bad = prototype_plan()
        bad.screens[0].route = "/invalid route"
        background = LifecycleProvider([_agent_result(bad, "inventory")])
        foreground = LifecycleProvider(
            [
                _agent_result(prototype_plan(), "repair"),
                _agent_result(application_output(), "app"),
            ]
        )
        case_id = next(
            item.artifact_id
            for item in self.evidence.additional
            if item.source.category == "test_case_baseline"
        )

        async def finish_writer(stage, key):
            self.assertEqual((stage, key), ("prototype", str(case_id)))
            await prepare_screen_inventory(
                background, self.evidence, self.storage, self.documents
            )
            return True

        with patch(
            "core.v1.services.agents.runtime.review_work.join_review_draft",
            side_effect=finish_writer,
        ) as join:
            result = await draft_prototype(
                foreground,
                self.evidence,
                storage=self.storage,
                source_documents=self.documents,
            )
        join.assert_awaited_once()
        self.assertEqual(
            [r.response_schema for r in background.requests], [PrototypePlan]
        )
        self.assertEqual(
            [r.response_schema for r in foreground.requests],
            [PrototypePlanRevision, PrototypeApplication],
        )
        self.assertEqual(
            result.output.plan.screens[0].route, prototype_plan().screens[0].route
        )
