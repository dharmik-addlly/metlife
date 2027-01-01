"""Exercise project-isolated coding projections and exact recovery identities."""

import hashlib
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.budget import request_payload_bytes
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.build.coding_agent import (
    _pack_coding_plan,
    _session_identity,
    _working_prefix,
)
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    EvidenceRead,
)
from core.v1.services.build.coding_tools import read_evidence
from core.v1.services.build.prompt_context import (
    _selected_fixtures,
    repair_context,
    verification_context,
)
from core.v1.services.build.request_scope import (
    TurnEvidence,
    checkpoint_policy,
    targeted_requests,
)
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import TaskBuildExecution
from core.v1.services.build.validation import files_hash
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile, profiled_project
from tests.prototype_fixture import prototype_plan


class BuildRequestScopeTests(unittest.TestCase):
    def test_coding_keeps_exact_task_once_and_respects_uncacheable_sources(self):
        from core.v1.services.agents.runtime.contracts import AIMessage
        from core.v1.services.build.coding_agent import _coding_request
        from core.v1.services.build.task_scope import coding_task
        from core.v1.services.planning.schemas import PlanningBundle

        base = initial_request(build_evidence())
        plan_source = next(
            s for s in base.sources if s.category == "implementation_plan"
        )
        plan = PlanningBundle.model_validate_json(plan_source.content)
        task = plan.plan.tasks[0]
        task.description = "Important detail " * 150
        metadata = TaskBuildExecution(
            task_id=task.task_id,
            title=task.title,
            requirement_ids=task.requirement_ids,
            completed_task_ids=[],
            active_test_ids=task.test_ids,
            pending_test_ids=[],
        )
        scope = AISource(
            uuid4(),
            "scope",
            "build_task_scope",
            "application/json",
            metadata.model_dump_json(),
        )
        extra = AISource(
            uuid4(), "note", "private_note", "text/plain", "private", cacheable=False
        )
        req = replace(
            base,
            sources=tuple(s for s in base.sources if s is not plan_source)
            + (replace(plan_source, content=plan.model_dump_json()), scope, extra),
            messages=(AIMessage("user", coding_task(task)),),
        )
        evidence = {}
        with targeted_requests.set(True):
            result = _coding_request(req, evidence)
            different = _coding_request(replace(req, messages=()), {})
        by_kind = {s.category: s for s in result.sources}
        self.assertTrue(by_kind["build_task_scope"].cacheable)
        self.assertFalse(by_kind["private_note"].cacheable)
        self.assertNotIn(task.description, by_kind["implementation_plan"].content)
        self.assertIn(task.description, result.messages[0].text)
        self.assertIn(str(plan_source.artifact_id), evidence)
        self.assertIn(
            task.description,
            next(
                s for s in different.sources if s.category == "implementation_plan"
            ).content,
        )

    def test_repair_context_pages_large_design_only_and_preserves_contract(self):
        from core.v1.services.build.request_scope import repair_prefix

        source = AISource(
            uuid4(),
            "prototype",
            "html_prototype",
            "application/json",
            json.dumps({"plan": {"description": "x" * 5000}}),
        )
        required = replace(source, artifact_id=uuid4(), category="test_case_baseline")
        request = replace(initial_request(build_evidence()), sources=(source, required))
        evidence = {}
        self.assertIs(repair_prefix(request, evidence, 10**6), request)
        reduced = repair_prefix(request, evidence, 1000)
        ref = json.loads(reduced.sources[0].content)
        self.assertEqual(
            read_evidence(evidence, EvidenceRead(artifact_id=ref["artifact_id"]))[
                "text"
            ],
            source.content,
        )
        self.assertEqual(reduced.sources[1], required)
        self.assertEqual(reduced.messages, request.messages)
        self.assertLess(request_payload_bytes(reduced), request_payload_bytes(request))

    def test_verifier_and_repair_keep_denials_linked_screens_and_full_css(self):
        baseline = (
            "TC-001: REQ-001: Confirm a contact\nTC-002: REQ-002: Open unrelated report"
        )
        plan = prototype_plan().model_dump()
        plan["independent_screens"] = True
        plan["browser_checks"] = []
        report = {
            **plan["screens"][0],
            "screen_id": "SCR-003",
            "route": "/report",
            "requirement_ids": ["REQ-002"],
            "states": ["normal"],
            "interactions": [],
        }
        plan["screens"].append(report)
        plan["coverage"].append(
            {
                "requirement_id": "REQ-002",
                "disposition": "screens",
                "screen_ids": ["SCR-003"],
                "rationale": "Independent report",
            }
        )
        css = "@media (max-width: 30em) { .row { display:block } }"
        prototype = json.dumps(
            {"plan": plan, "application": {"html": f"<style>{css}</style>"}}
        )
        sources = (
            AISource(uuid4(), "tests", "test_case_baseline", "text/plain", baseline),
            AISource(
                uuid4(),
                "approved prototype",
                "html_prototype",
                "application/json",
                prototype,
            ),
        )
        req = replace(initial_request(build_evidence()), sources=sources)
        with targeted_requests.set(True):
            for prepared in (
                verification_context(req, {"TC-001"}, include_visual_reference=True),
                repair_context(req, repair_cases={"TC-001"}),
            ):
                content = json.loads(
                    next(
                        s.content
                        for s in prepared.sources
                        if s.category == "html_prototype"
                    )
                )
                screens = content["plan"]["screens"]
                self.assertEqual(screens[0]["fields"], plan["screens"][0]["fields"])
                self.assertIn("denied", screens[0]["states"])
                self.assertEqual(
                    screens[1]["interactions"], plan["screens"][1]["interactions"]
                )
                self.assertNotIn("fields", screens[2])
                self.assertEqual(content["visual_reference_css"], css)
            plan["screens"][2]["states"].append("denied")
            updated = replace(
                req,
                sources=(
                    sources[0],
                    replace(sources[1], content=json.dumps({"plan": plan})),
                ),
            )
            prepared = verification_context(updated, {"TC-001"})
            self.assertIn(
                "fields", json.loads(prepared.sources[1].content)["plan"]["screens"][2]
            )

    def test_default_and_project_allowlist_do_not_share_policy(self):
        system = uuid4()
        settings = BuildConfig(
            _env_file=None, AIAE_BUILD_TARGETED_REQUEST_SYSTEM_IDS=[system]
        )
        self.assertFalse(checkpoint_policy())
        with targeted_requests.set(
            system in settings.AIAE_BUILD_TARGETED_REQUEST_SYSTEM_IDS
        ):
            self.assertEqual(checkpoint_policy(), {"request_policy": "targeted_v1"})
            with targeted_requests.set(
                uuid4() in settings.AIAE_BUILD_TARGETED_REQUEST_SYSTEM_IDS
            ):
                self.assertFalse(checkpoint_policy())
        self.assertFalse(checkpoint_policy())

    def test_diagnostic_displaced_by_history_remains_retrievable(self):
        request = initial_request(build_evidence())
        selector = TurnEvidence(request, ())
        detail = "begin" * 500 + "\ncritical failure\n" + "end" * 900
        evidence = {}
        rows = [
            CodingObservation(
                sequence=0,
                decision="continue",
                source_sha256="old",
                observations_json=json.dumps(
                    {"execution": {"exit_code": 1, "output": detail}}
                ),
                latency_ms=1,
            )
        ]
        rows += [
            rows[0].model_copy(
                update={"sequence": i, "observations_json": '{"reads":[]}'}
            )
            for i in range(1, 30)
        ]
        context = {}
        selector.apply(context, CodingSession(observations=rows), None, evidence)
        ref = context["latest_diagnostic"]
        self.assertEqual(ref["source_sha256"], "old")
        self.assertEqual(
            read_evidence(evidence, EvidenceRead(artifact_id=ref["artifact_id"]))[
                "text"
            ],
            detail,
        )
        self.assertLess(len(ref["detail"]), len(detail))
        self.assertIn("critical failure", ref["detail"])
        self.assertEqual(ref["sha256"], hashlib.sha256(detail.encode()).hexdigest())

    def test_scope_keeps_shared_owners_and_exact_file_sha(self):
        project = profiled_project()
        project.tasks.extend(
            [
                project.tasks[0].model_copy(
                    update={"task_id": "TASK-002", "paths": ["app.py"]}
                ),
                project.tasks[0].model_copy(
                    update={"task_id": "TASK-003", "paths": ["README.md"]}
                ),
            ]
        )
        scope = TaskBuildExecution(
            task_id="TASK-001",
            title="Edit",
            requirement_ids=["REQ-001"],
            completed_task_ids=[],
            active_test_ids=["TC-001"],
            pending_test_ids=[],
        )
        source = AISource(
            uuid4(),
            "scope",
            "build_task_scope",
            "application/json",
            scope.model_dump_json(),
        )
        request = replace(initial_request(build_evidence()), sources=(source,))
        context = {
            "task_mappings": [t.model_dump() for t in project.tasks],
            "source_sha256": files_hash(project.files),
        }
        store = {}
        TurnEvidence(request, ()).apply(context, CodingSession(), project, store)
        self.assertEqual(
            [r["task_id"] for r in context["task_mappings"]], ["TASK-001", "TASK-002"]
        )
        page = context["current_task_files"][0]
        self.assertEqual(
            page["sha256"],
            hashlib.sha256(project.files[0].content.encode()).hexdigest(),
        )
        other = read_evidence(
            store,
            EvidenceRead(
                artifact_id=context["other_task_mappings"]["artifact_id"],
                section="TASK-003",
            ),
        )
        self.assertEqual(json.loads(other["text"])["paths"], ["README.md"])
        wide = {
            "task_mappings": [t.model_dump() for t in project.tasks],
            "source_sha256": files_hash(project.files),
        }
        TurnEvidence(request, ("TASK-999",)).apply(wide, CodingSession(), project, {})
        self.assertEqual(len(wide["task_mappings"]), 3)
        self.assertNotIn("other_task_mappings", wide)

    def test_complete_css_pages_and_output_reserve(self):
        req = initial_request(build_evidence())
        css = (
            ".row { color: red }\n" * 500
            + "@media (max-width: 600px) { .row { width: 100% } }"
        )
        source = AISource(
            uuid4(),
            "prototype",
            "html_prototype",
            "application/json",
            json.dumps({"plan": {"screens": []}, "visual_reference_css": css}),
        )
        request = replace(req, sources=(source,))
        evidence = {}
        compact = _pack_coding_plan(request, 1, evidence)
        ref = json.loads(compact.sources[0].content)["visual_reference_css"]
        part = read_evidence(evidence, EvidenceRead(artifact_id=ref["artifact_id"]))
        final = read_evidence(
            evidence,
            EvidenceRead(artifact_id=ref["artifact_id"], offset=part["next_offset"]),
        )
        self.assertEqual(part["text"] + final["text"], css)
        self.assertEqual(
            json.loads(request.sources[0].content)["visual_reference_css"], css
        )

    def test_observation_measures_same_static_projection_as_the_targeted_arm(self):
        req = initial_request(build_evidence())
        plan = prototype_plan().model_dump()
        css = ".field { margin: 12px }\n" * 900
        source = AISource(
            uuid4(),
            "approved",
            "html_prototype",
            "application/json",
            json.dumps(
                {"plan": plan, "application": {"html": f"<style>{css}</style>"}}
            ),
        )
        req = replace(
            req,
            sources=(
                *[s for s in req.sources if s.category != "html_prototype"],
                source,
            ),
        )
        with targeted_requests.set(False):
            observe, delta = _working_prefix(req, {}, 1, False)
        with targeted_requests.set(True):
            targeted, actual_delta = _working_prefix(req, {}, 1, False)
        self.assertLess(delta, 0)
        self.assertEqual(actual_delta, 0)
        self.assertEqual(
            request_payload_bytes(observe) + delta, request_payload_bytes(targeted)
        )

    def test_targeted_receipt_requires_same_runtime_source_contract_and_policy(self):
        req = initial_request(build_evidence())
        profile = build_test_profile()
        workspace = SimpleNamespace(image_id="sha256:pinned")
        with targeted_requests.set(True):
            _, key = _session_identity(req, profile, workspace, "approved-a")
            _, repeat = _session_identity(req, profile, workspace, "approved-a")
            _, changed_image = _session_identity(
                req, profile, SimpleNamespace(image_id="sha256:other"), "approved-a"
            )
            _, changed_check = _session_identity(
                req,
                profile.model_copy(update={"commands": profile.commands[:-1]}),
                workspace,
                "approved-a",
            )
            _, changed_contract = _session_identity(
                replace(req, system_instruction="new approved contract"),
                profile,
                workspace,
                "approved-a",
            )
            _, changed_qa = _session_identity(req, profile, workspace, "approved-b")
            self.assertNotEqual(
                _session_identity(req, profile, workspace),
                _session_identity(req, profile, workspace),
            )
        self.assertEqual(key, repeat)
        self.assertEqual(
            len({key, changed_image, changed_check, changed_contract, changed_qa}), 5
        )

    def test_fixture_projection_retains_offsets_and_widens_for_shared_rows(self):
        data = {
            "scenario_coverage": [
                {
                    "test_id": "TC-001",
                    "seed_mode": "isolated",
                    "rows": [{"entity_id": "E", "row": 2}],
                }
            ],
            "tables": [
                {"entity_id": "E", "columns": ["id"], "rows": [["01"], ["02"], ["03"]]}
            ],
        }
        with targeted_requests.set(True):
            result = json.loads(_selected_fixtures(json.dumps(data), {"TC-001"}))
            self.assertEqual(result["tables"][0]["rows"], [None, ["02"]])
            data["scenario_coverage"][0]["seed_mode"] = "shared"
            grouped = json.loads(_selected_fixtures(json.dumps(data), {"TC-001"}))
            self.assertEqual(grouped["tables"], data["tables"])
