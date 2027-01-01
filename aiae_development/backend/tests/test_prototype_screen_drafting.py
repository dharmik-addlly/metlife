"""Check independent writers through the ordinary application draft pipeline."""

import asyncio
import base64
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.prototype.controls import (
    application_instruction,
    assemble_controls,
    brand_mark,
    compact_controls,
    status_guidance,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan
from core.v1.services.prototype.screen_drafting import ScreenModule
from core.v1.services.prototype.validation import validate_navigation, validate_plan
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.prototype_fixture import application_output, prototype_plan


class IndependentScreenTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.calls = []
        self.instructions = {}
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
        self.instructions[screen.screen_id] = (
            request.system_instruction,
            local.design_guidance,
        )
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

    def test_brand_uses_the_workspace_asset_and_round_trips_for_repair(self):
        mark = brand_mark()
        encoded = mark.split("data:image/svg+xml;base64,")[1].split('"')[0]
        asset = (
            Path(__file__).resolve().parents[2] / "frontend/src/assets/metlife-logo.svg"
        )
        self.assertEqual(base64.b64decode(encoded), asset.read_bytes())
        slot = "<!--aiae:brand-->"
        source = application_output()
        original = source.html.replace(
            "<body>", f"<body><header>{slot}Policies</header>"
        )
        app = assemble_controls(
            source.model_copy(update={"html": original.replace(slot, slot * 2)})
        )
        self.assertEqual(app.html.count(mark), 1)
        self.assertEqual(compact_controls(app.html), original)
        self.assertEqual(assemble_controls(app), app)
        self.assertIn(slot, application_instruction(self.plan))
        validate_navigation(app, prototype_plan(), defer_rendered_navigation=True)

    async def test_independent_screens_share_one_escaped_product_identity(self):
        self.plan.title = "Claims & Care <West>"
        app = await self.draft()
        self.assertEqual(app.html.count(brand_mark()), 1)
        self.assertIn("<bdi>Claims &amp; Care &lt;West&gt;</bdi>", app.html)
        self.assertIn("--accent: #0b57ae", app.html)
        self.assertNotIn("<!--aiae:brand-->", app.html)

    def test_status_symbols_are_local_reversible_and_embedded_once(self):
        slot = "<!--aiae:status-icons-->"
        html = (
            "<!doctype html><html><head><title>Health</title></head>"
            f'<body>{slot}<svg aria-hidden="true"><use href="#aiae-clock"></use></svg>'
            "Delayed</body></html>"
        )
        app = assemble_controls(PrototypeApplication(html=html.replace(slot, slot * 2)))
        self.assertEqual(app.html.count('data-aiae-control="status-icons"'), 1)
        self.assertEqual(app.html.count('<symbol id="aiae-'), 7)
        self.assertIn("Copyright (c) Tailwind Labs", app.html)
        self.assertEqual(compact_controls(app.html), html)
        self.assertEqual(assemble_controls(app), app)

    async def test_only_monitoring_screens_receive_defaults_and_keep_the_users_design(
        self,
    ):
        self.plan.design_guidance = "Use our dark plum brand and wide rows."
        self.plan.screens[1].purpose = "Look up the status of one order"
        self.assertNotIn("system_status", self.plan.model_dump_json())
        self.assertNotIn(status_guidance(), application_instruction(self.plan))
        self.plan.screens[0].system_status = True
        instruction = application_instruction(self.plan)
        self.assertEqual(instruction.count(status_guidance()), 1)
        self.assertIn("Heroicons", instruction)
        self.assertIn("320, 768 and 1440px", instruction)
        app = await self.draft()
        self.assertEqual(app.html.count('data-aiae-control="status-icons"'), 1)
        for key, (instruction, guidance) in self.instructions.items():
            self.assertEqual(status_guidance() in instruction, key == "SCR-001")
            self.assertEqual(guidance, self.plan.design_guidance)
        self.assertEqual(set(self.instructions), {"SCR-001", "SCR-002"})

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
