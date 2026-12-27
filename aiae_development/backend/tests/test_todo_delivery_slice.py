"""Offline Todo contract test. Only trusted, literal fixture code executes here."""

import asyncio
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from uuid import uuid4

from core.v1.services.agents.runtime.controller import Controller, MemoryStore, Routes
from core.v1.services.agents.runtime.schemas import RequirementsBaselineOutput
from core.v1.services.build.schemas import BuildProject, VerificationSuite
from core.v1.services.build.validation import (
    files_hash,
    validate_project,
    validate_suite,
)
from core.v1.services.data_design.rendering import DataDesignRenderer
from core.v1.services.data_design.schemas import DataFlowDesign
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.requirements.rendering import RequirementsRenderer
from tests.build_fixture import build_evidence
from tests.test_lifecycle_budget import FakeBudget

RULE = "Each signed-in person sees only their own tasks."
SOURCE = """def visible(user, tasks):
    return [title for owner, title in tasks if user and owner == user]
"""
QA = """import unittest
from app import visible

class TaskPrivacy(unittest.TestCase):
    def test_owner(self):
        self.assertEqual(visible('a', [('a','Buy milk')]), ['Buy milk'])

    def test_other(self):
        self.assertEqual(visible('b', [('a','Buy milk')]), [])
"""
DEVELOPER = """import unittest
from app import visible

class Smoke(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(visible('a', []), [])
"""


def todo_source(broken: bool) -> str:
    return SOURCE.replace("owner == user", "True") if broken else SOURCE


async def run_fixture(root: Path, broken: bool) -> tuple[int, str]:
    """Run only this module's fixture, never uploaded or model-generated code."""
    source = todo_source(broken)
    (root / "app.py").write_text(source)
    (root / "test_privacy.py").write_text(QA)
    (root / "test_smoke.py").write_text(DEVELOPER)
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-B",
        "-m",
        "unittest",
        "test_privacy",
        "test_smoke",
        cwd=root,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, output = await asyncio.wait_for(process.communicate(), 10)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    return process.returncode, output.decode()


class TodoDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_resume_from_a_failed_ownership_check_with_frozen_qa(self):
        evidence = build_evidence(
            requirements={"REQ-001": RULE},
            cases={
                "TC-001": "REQ-001: owner sees task",
                "TC-002": "REQ-001: other user sees none",
            },
            ui=False,
        )
        routes, store = Routes(), MemoryStore()
        calls = []
        frozen = {}
        scope = SimpleNamespace(budget=FakeBudget())
        scenarios = [
            ("positive", "Owner", "Show the task"),
            ("permission", "Another user", "Hide the task"),
        ]

        async def requirements(state, step):
            calls.append(step.name)
            result = RequirementsBaselineOutput(
                requirements=[
                    dict(
                        requirement_id="REQ-001",
                        title="Personal tasks",
                        description=(
                            "As a user, I want my own task list "
                            "so that my tasks stay private."
                        ),
                        requirement_type="control",
                        priority="must",
                        implementation_details=[
                            dict(area="business_rule", detail=RULE, status="specified")
                        ],
                        acceptance_scenarios=[
                            dict(
                                scenario_id=f"REQ-001-SC-{i:02}",
                                scenario_type=kind,
                                coverage_status="specified",
                                coverage_rationale=RULE,
                                title=label,
                                given="A saved task",
                                when=label + " opens tasks",
                                then=result,
                            )
                            for i, (kind, label, result) in enumerate(scenarios, 1)
                        ],
                        source_references=[str(evidence.artifact_id)],
                    )
                ]
            )
            baseline = RequirementsRenderer.requirements(result, evidence)
            self.assertIn(RULE, baseline.markdown)
            return {
                "requirements": [r.item_key for r in baseline.work_items],
                "scenarios": [
                    c.scenario_id for c in result.requirements[0].acceptance_scenarios
                ],
            }

        async def flow(state, step):
            calls.append(step.name)
            keys = state["scenarios"]
            graph = DataFlowDesign(
                start_step_id="STEP-001",
                unresolved_questions=[],
                steps=[
                    dict(
                        step_id=f"STEP-{i:03}",
                        kind="decision" if i == 1 else "outcome",
                        actor="System",
                        name=name,
                        description=name,
                        input_ids=["ENT-001"],
                        output_ids=[],
                        rules=[RULE],
                        failure_handling=["Hide the task"],
                        requirement_ids=state["requirements"],
                        evidence=[
                            dict(artifact_id=evidence.artifact_id, locator="REQ-001")
                        ],
                        transitions=[
                            dict(condition=label, to_step_id=f"STEP-{j:03}")
                            for j, (_, label, _) in enumerate(scenarios, 2)
                        ]
                        if i == 1
                        else [],
                    )
                    for i, name in enumerate(
                        ["Check task owner", "Show the task", "Hide the task"], 1
                    )
                ],
                scenario_paths=[
                    dict(
                        scenario_id=key,
                        trigger_step_id="STEP-001",
                        result_step_ids=[f"STEP-{i:03}"],
                    )
                    for i, key in enumerate(keys, 2)
                ],
                workflows=[
                    dict(
                        label="Read tasks",
                        entry_step_id="STEP-001",
                        branches=[
                            dict(from_step_id="STEP-001", condition=label)
                            for _, label, _ in scenarios
                        ],
                    )
                ],
            )
            DataDesignRenderer.flow(
                graph, set(state["requirements"]), {"ENT-001"}, scenario_ids=set(keys)
            )
            return {"flow_checked": True}

        async def tests(state, step):
            calls.append(step.name)
            self.assertTrue(state["flow_checked"])
            suite = VerificationSuite(
                contract=RULE,
                files=[dict(path="test_privacy.py", content=QA)],
                cases=[
                    dict(
                        test_id=f"TC-{i:03}",
                        requirement_ids=state["requirements"],
                        test_name=name,
                    )
                    for i, name in enumerate(("test_owner", "test_other"), 1)
                ],
            )
            validate_suite(suite, {"TC-001", "TC-002"}, set(state["requirements"]))
            digest = files_hash(suite.files)
            frozen[digest] = suite
            return {"frozen": digest}

        async def build(state, step):
            calls.append(step.name)
            suite = frozen[state["frozen"]]
            self.assertEqual(files_hash(suite.files), state["frozen"])
            broken = calls.count("build_agent") == 1
            project = BuildProject(
                title="Task privacy",
                runtime_id="python-stdlib",
                limitations=[],
                files=[
                    dict(
                        path="app.py",
                        content=todo_source(broken),
                    ),
                    dict(path="README.md", content=RULE),
                    dict(path="tests/test_smoke.py", content=DEVELOPER),
                ],
                tasks=[
                    dict(
                        task_id="TASK-001",
                        paths=["app.py"],
                        requirement_ids=state["requirements"],
                        explanation=RULE,
                    )
                ],
            )
            validate_project(
                project,
                PlanningBundle.model_validate_json(
                    evidence.additional[-1].source.content
                ),
            )
            with TemporaryDirectory() as tmp:
                code, log = await run_fixture(Path(tmp), broken)
            if code:
                self.assertIn("FAIL: test_other", log)
                self.assertIn("failures=1", log)
                raise ValueError("Ownership regression")
            self.assertIn("Ran 3 tests", log)
            await step.context.budget.checkpoint("TASK-001", str(uuid4()))
            return {"checked_source": files_hash(project.files)}

        prev = "__start__"
        for name, fn in (
            ("requirements_agent", requirements),
            ("data_flow_agent", flow),
            ("executable_tests", tests),
            ("build_agent", build),
        ):
            routes.add_node(name, fn)
            routes.add_edge(prev, name)
            prev = name
        routes.add_edge(prev, "__end__")
        controller = Controller(
            routes,
            store,
            steps=6,
            seconds=30,
            validate=dict,
            describe_error=lambda e: type(e).__name__,
        )
        with self.assertRaisesRegex(ValueError, "Ownership regression"):
            async for _ in controller.run("todo", "start", None, scope, initial={}):
                pass
        failed = await store.read("todo")
        self.assertEqual(failed.kind, "failed")
        self.assertNotIn("checked_source", failed.values)
        self.assertFalse(scope.budget.ledger.verified)
        async for _ in controller.run("todo", "retry", failed, scope):
            pass
        result = await store.read("todo")
        self.assertEqual(result.kind, "completed")
        self.assertEqual(result.values["frozen"], failed.values["frozen"])
        self.assertEqual(
            calls,
            [
                "requirements_agent",
                "data_flow_agent",
                "executable_tests",
                "build_agent",
                "build_agent",
            ],
        )
        self.assertIn("TASK-001", scope.budget.ledger.verified)
