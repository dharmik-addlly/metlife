"""Check independent writers through the ordinary application draft pipeline."""

import asyncio
from unittest import IsolatedAsyncioTestCase
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.prototype.controls import application_instruction
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan
from core.v1.services.prototype.screen_drafting import ScreenModule
from core.v1.services.prototype.validation import validate_navigation, validate_plan
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.prototype_fixture import application_output


class IndependentScreenTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.calls = []
        self.active = self.peak = 0
        self.checked = []
        self.usage = []
        self.bad_module = False
        screens = []
        checks = []
        coverage = []
        for i in (1, 2):
            key = f"SCR-00{i}"
            target = 3 - i
            screens.append(
                dict(
                    screen_id=key,
                    title=f"Tool {i}",
                    route=f"/tool-{i}",
                    purpose=f"Calculate estimate {i}",
                    roles=["Guest"],
                    requirement_ids=[f"REQ-00{i}"],
                    states=["normal"],
                    fields=[],
                    open_decisions=[],
                    interactions=[
                        dict(
                            label=f"Tool {target}",
                            target_screen_id=f"SCR-00{target}",
                            shared_navigation=True,
                            behavior="Open the other tool",
                        ),
                        dict(label="Calculate", behavior=f"Display result {i}"),
                    ],
                )
            )
            steps = (
                [dict(action="click", selector=f'button[data-screen-target="{key}"]')]
                if i == 2
                else []
            )
            steps.extend(
                [
                    dict(action="click", selector=f'[data-screen-id="{key}"] button'),
                    dict(
                        action="text",
                        selector=f'[data-screen-id="{key}"] output',
                        value=str(i),
                    ),
                ]
            )
            checks.append(dict(title=f"Calculate {i}", steps=steps))
            coverage.append(
                dict(
                    requirement_id=f"REQ-00{i}",
                    disposition="screens",
                    rationale="A separate tool",
                    screen_ids=[key],
                )
            )
        self.plan = PrototypePlan(
            title="Estimates",
            summary="Independent tools",
            design_guidance="Simple",
            screens=screens,
            coverage=coverage,
            open_decisions=[],
            independent_screens=True,
            browser_checks=checks,
            journeys=[
                dict(
                    actor="Guest",
                    goal="Use each tool",
                    entry_condition="Open",
                    screen_ids=["SCR-001", "SCR-002"],
                    success_signal="Result",
                )
            ],
        )
        validate_plan(self.plan, {"REQ-001", "REQ-002"})

    def test_application_only_includes_applicable_control_guides(self):
        instruction = application_instruction(self.plan)
        self.assertIn("previewRuntime(", instruction)
        self.assertIn("Bind each rendered action", instruction)
        for control in (
            "previewIntake(",
            "previewDecision(",
            "previewTable(",
            "previewErrors(",
        ):
            self.assertNotIn(control, instruction)
        self.plan.screens[0].interactions[
            1
        ].behavior = "Confirm deletion of selected rows"
        instruction = application_instruction(self.plan, "<!--aiae:intake-->")
        for control in ("previewIntake(", "previewDecision(", "previewTable("):
            self.assertIn(control, instruction)
        self.assertNotIn("previewErrors(", instruction)

    async def generate(self, request):
        self.calls.append(request.response_schema)
        if request.response_schema is PrototypeApplication:
            return _agent_result(application_output(), "fallback")
        self.assertIs(request.response_schema, ScreenModule)
        self.active += 1
        self.peak = max(self.peak, self.active)
        await asyncio.sleep(0)
        self.active -= 1
        source = next(
            s for s in request.sources if s.category == "prototype_screen_plan"
        )
        local = PrototypePlan.model_validate_json(source.content)
        self.assertEqual(len(local.browser_checks), 1)
        (screen,) = local.screens
        return _agent_result(
            ScreenModule(
                screen_id=screen.screen_id,
                markup="<script></script>"
                if self.bad_module
                else '<button type="button">Calculate</button><output></output>',
                script="root.querySelector('button').addEventListener('click', () => "
                f"root.querySelector('output').textContent = '{screen.screen_id[-1]}')",
            ),
            "module",
        )

    async def draft(self):
        source = AISource(
            uuid4(),
            "plan.json",
            "prototype_screen_plan",
            "application/json",
            self.plan.model_dump_json(exclude_defaults=True),
        )
        request = AIRequest(
            "Preview", (), (source,), PrototypeApplication, "fake", "v1", "low"
        )
        return await reviewed_draft(
            self,
            request,
            self.checked.append,
            None,
            self.usage,
            None,
            MemoryArtifactStorage(),
            prototype_scope="scope",
            edit_prior=False,
        )

    async def test_parallel_screens_merge_before_regular_check(self):
        app = await self.draft()
        self.assertEqual(self.peak, 2)
        self.assertEqual(self.calls, [ScreenModule, ScreenModule])
        self.assertEqual(self.checked, [app])
        self.assertEqual(len(self.usage), 2)
        validate_navigation(app, self.plan, defer_rendered_navigation=True)
        self.assertIn('data-screen-id="SCR-002" hidden', app.html)
        self.assertEqual(app.html.count('data-aiae-control="runtime"'), 1)
        self.assertIn("runtime.navigate(link.dataset.screenTarget)", app.html)

    async def test_shared_requirements_keep_connected_writer(self):
        self.plan.screens[1].requirement_ids.append("REQ-001")
        await self.draft()
        self.assertEqual(self.calls, [PrototypeApplication])

    async def test_unsafe_module_uses_connected_writer(self):
        self.bad_module = True
        app = await self.draft()
        self.assertEqual(self.calls, [ScreenModule, ScreenModule, PrototypeApplication])
        self.assertEqual(self.checked, [app])
