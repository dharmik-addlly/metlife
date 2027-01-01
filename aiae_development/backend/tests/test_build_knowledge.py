"""Characterize knowledge transfer, prompt limits and incremental verification."""

import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from core.v1.services.agents.runtime.budget import (
    input_allowance,
    request_payload_bytes,
)
from core.v1.services.agents.runtime.contracts import request_digest
from core.v1.services.build.coding_agent import (
    _coding_source,
    _inspected_lines,
    _pack_coding_plan,
    _turn_message,
    history_budget,
)
from core.v1.services.build.coding_contracts import CodingTurn
from core.v1.services.build.coding_memory import integrated_memory, relevant_notes
from core.v1.services.build.coding_tools import tool_context
from core.v1.services.build.incremental_checks import DeveloperChecks, affected_cases
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildBundle, TaskBuildExecution
from core.v1.services.build.structured_generation import BuildProvider
from core.v1.services.build.validation import files_hash
from tests.build_fixture import build_evidence
from tests.test_build import project, verification
from tests.test_build_resilience import check


class KnowledgeTests(unittest.TestCase):
    def test_turn_budget_counts_schema_envelope_and_shown_lines(self):
        req = replace(initial_request(build_evidence()), response_schema=CodingTurn)
        prefix = request_payload_bytes(req)
        self.assertEqual(prefix, input_allowance(req))
        self.assertGreater(
            prefix, len(json.dumps(CodingTurn.model_json_schema()).encode())
        )

        def read(i):
            page = {
                "path": f"{i}.py",
                "sha256": str(i),
                "start_line": 7,
                "text": "東京\n" * 200,
            }
            return {"sequence": i, "observations": {"reads": [page]}}

        context = {
            "memory": "Never drop the approval",
            "recent_tool_results": [read(1), read(2)],
        }
        target = prefix + 2250
        message = _turn_message(
            context, prefix_bytes=prefix, target_bytes=target, show_lines=True
        )
        final = replace(req, messages=(*req.messages, message))
        self.assertLessEqual(request_payload_bytes(final), target)
        self.assertEqual(json.loads(message.text), context)
        self.assertEqual(context["recent_tool_results"], [read(2)])
        self.assertEqual(context["inspected_lines"], {"2.py": [[7, 206]]})
        self.assertEqual(context["memory"], "Never drop the approval")
        self.assertLess(
            history_budget(18000, 21000, {}, output_tokens=7000),
            history_budget(18000, 21000, {}),
        )
        # Mandatory inputs survive even when the working target cannot fit them.
        overflow = _turn_message(
            context, prefix_bytes=prefix, target_bytes=100, show_lines=True
        )
        self.assertEqual(overflow.text, message.text)

    def test_large_coding_plan_packs_only_repeated_keys_and_preserves_references(self):
        req = initial_request(build_evidence())
        rows = [
            {"screen_id": f"SCR-{i:03}", "allowed_roles": ["Reviewer"], "title": "東京"}
            for i in range(20)
        ]
        data = {"plan": {"screens": rows}, "sha256": "immutable", "sections": ["css"]}
        source = replace(
            req.sources[0],
            category="html_prototype",
            content=json.dumps(data, separators=(",", ":")),
        )
        req = replace(req, sources=(source, *req.sources))
        self.assertIs(_pack_coding_plan(req, 10**8), req)
        packed = _pack_coding_plan(req, 100)
        self.assertLess(request_payload_bytes(packed), request_payload_bytes(req))
        self.assertEqual(packed.sources[1:], req.sources[1:])
        result = json.loads(packed.sources[0].content)
        table = result["plan"]["screens"]
        result["plan"]["screens"] = [
            dict(zip(table["columns"], r, strict=True)) for r in table["rows"]
        ]
        self.assertEqual(result, data)
        self.assertEqual(json.loads(source.content), data)

    def test_provider_meter_preserves_identity_without_cross_provider_hits(self):
        request = initial_request(build_evidence())
        first, second = AsyncMock(), object()
        self.assertEqual(
            request_digest(request, first),
            request_digest(request, BuildProvider(first, [])),
        )
        self.assertNotEqual(
            request_digest(request, BuildProvider(first, [])),
            request_digest(request, BuildProvider(second, [])),
        )

    def test_checked_lineage_survives_reload_but_invalidates_changed_interfaces(self):
        candidate = project()
        sha = files_hash(candidate.files)
        metadata = TaskBuildExecution(
            task_id="TASK-001",
            title="Registration",
            requirement_ids=["REQ-001"],
            completed_task_ids=[],
            active_test_ids=["TC-001"],
            pending_test_ids=[],
        )
        bundle = BuildBundle(
            prompt_version="test",
            inputs=[],
            status="checks_passed",
            project=candidate,
            verification=verification(),
            checks=[check().model_copy(update={"project_sha256": sha})],
            model_calls=2,
            latency_ms=10,
            workspace_key="a" * 32,
            task_execution=metadata,
            coding_observations=[
                dict(
                    source_sha256=sha,
                    observations_json=json.dumps(
                        {
                            "execution": {
                                "source_sha256": sha,
                                "commands": [{"index": 4, "exit_code": code}],
                            },
                            "finish": not code,
                            "handoff": "Call application() for registration.",
                        }
                    ),
                )
                for code in [1, 0]
            ],
        )
        self.assertNotIn("project_memory", bundle.model_dump())
        bundle.project_memory = integrated_memory(None, bundle)
        loaded = BuildBundle.model_validate_json(bundle.model_dump_json())
        candidate.files[-1].content += "\n"
        self.assertEqual(
            relevant_notes(loaded.project_memory, candidate, {"TASK-001"}),
            [
                {
                    "task_id": "TASK-001",
                    "summary": "Call application() for registration.",
                    "corrected_commands": [4],
                }
            ],
        )
        candidate.files[0].content += "\n"
        self.assertFalse(relevant_notes(loaded.project_memory, candidate, set()))
        self.assertFalse(integrated_memory(None, bundle))
        loaded.status = "checks_failed"
        self.assertFalse(integrated_memory(None, loaded))

    def test_oversized_evidence_leaves_current_source_visible(self):
        budget = history_budget(32000, 300000, {})
        body = "condition = True\n" * 200
        pages = [
            dict(path=f"{i}.py", sha256="abc", start_line=1, text=body)
            for i in range(12)
        ]
        data = json.loads(tool_context(json.dumps({"reads": pages}), limit=budget))
        shown = _inspected_lines([{"observations": data}])
        self.assertEqual(len(shown), len(pages))
        for page in data["reads"]:
            last = shown[page["path"]][0][-1]
            self.assertGreater(last, 40)
            self.assertEqual(last + 1, page["next_start_line"])

    def test_other_screen_details_retrievable_and_decisions_remain_inline(self):
        source = initial_request(build_evidence()).sources[0]
        plan = {
            "browser_checks": ["check"],
            "screens": [
                {
                    "screen_id": key,
                    "requirement_ids": owners,
                    "open_decisions": ["confirm"],
                    "fields": ["x" * 2500],
                }
                for key, owners in [("A", ["REQ-001"]), ("B", ["REQ-002"]), ("C", [])]
            ],
        }
        original = replace(
            source, category="html_prototype", content=json.dumps({"plan": plan})
        )
        evidence = {}
        result = _coding_source(
            original, evidence, scoped_task=True, requirements=frozenset({"REQ-001"})
        )
        first, other, unknown = json.loads(result.content)["plan"]["screens"]
        self.assertIn("fields", first)
        self.assertIn("fields", unknown)
        self.assertNotIn("fields", other)
        self.assertEqual(other["open_decisions"], ["confirm"])
        self.assertEqual(
            evidence[str(original.artifact_id)][other["details_section"]]["fields"],
            ["x" * 2500],
        )

    def test_large_prefix_reduces_history_without_losing_evidence_position(self):
        small = history_budget(10000, 200, {})
        large = history_budget(10000, 22000, {"memory": "x" * 3000})
        self.assertLess(large, small)
        raw = json.dumps(
            {
                "evidence_reads": [
                    {"artifact_id": "abc", "offset": 100, "text": "東京" * 4000}
                ]
            }
        )
        result = json.loads(tool_context(raw, limit=large))["evidence_reads"][0]
        self.assertLessEqual(len(result["text"].encode()), large)
        self.assertEqual(result["next_offset"], 100 + len(result["text"]))
        self.assertTrue(result["truncated"])

    def test_compaction_keeps_command_verdict_under_multibyte_pressure(self):
        data = {
            "execution": {
                "exit_code": 1,
                "commands": [
                    {"index": i, "exit_code": 1, "output_excerpt": "失敗" * 900}
                    for i in range(12)
                ],
                "output": "失敗" * 6000,
            }
        }
        text = tool_context(json.dumps(data), limit=4096)
        self.assertLessEqual(len(text.encode()), 4096)
        execution = json.loads(text)["execution"]
        self.assertEqual(execution["exit_code"], 1)
        self.assertEqual([r["index"] for r in execution["commands"]], list(range(12)))

    def test_new_task_and_shared_files_prioritized_without_mutating_suite(self):
        suite = verification()
        case = suite.cases[0]
        other = case.model_copy(
            update={
                "test_id": "TC-002",
                "test_name": "test_new",
                "requirement_ids": ["REQ-002"],
            }
        )
        suite.cases.append(other)
        snapshot = suite.model_dump_json()
        active = {case.test_id, other.test_id}
        self.assertEqual(
            affected_cases(project(), None, suite, set(), {case.test_id}),
            (case.test_name,),
        )
        names = affected_cases(project(404), project(), suite, {"TC-002"}, active)
        self.assertEqual(names, ("test_new", case.test_name))
        self.assertEqual(suite.model_dump_json(), snapshot)
        self.assertEqual(affected_cases(project(), project(), suite, set(), active), ())


class DeveloperCheckTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_unchanged_component_lint_is_reused_during_repairs(self):
        profile = BuildConfig(
            _env_file=None,
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "react-fastapi.json",
        ).AIAE_BUILD_PROFILES[0]
        commands = [
            i
            for i, c in enumerate(profile.commands)
            if c.stage in {"lint", "typecheck"}
        ]
        checks = DeveloperChecks(profile)
        turn = CodingTurn(
            decision="continue", rationale="Check changes", commands=commands
        )
        source = project()
        source.files[0].path = "backend/app.py"
        source.files[1].path = "frontend/src/view.ts"

        def execute(value, selected, timeout):
            return dict(
                source_sha256=files_hash(value.files),
                exit_code=0,
                timed_out=False,
                commands=[dict(index=i, exit_code=0) for i in selected],
            )

        workspace = AsyncMock()
        failed = execute(source, commands, 30)
        failed["exit_code"] = 1
        failed["commands"][0]["exit_code"] = 1
        failed["commands"][:0] = [
            {"index": i, "exit_code": 0}
            for i, cmd in enumerate(profile.commands)
            if cmd.stage in {"setup", "install"}
        ]
        workspace.execute.return_value = failed
        await checks.run(workspace, source, turn, 30, 0)
        workspace.execute.side_effect = execute
        source.files[0].content += "\n"
        changed = await checks.run(workspace, source, turn, 30, 1)
        omitted = {
            i
            for i in commands
            if profile.commands[i].stage in {"lint", "typecheck"}
            and profile.commands[i].cwd == "frontend"
        }
        self.assertTrue(omitted)
        self.assertEqual(
            checks.finish_commands(files_hash(source.files), []), sorted(omitted)
        )
        self.assertEqual(set(changed["reused_lint_steps"]), omitted)
        self.assertEqual(
            {c["index"] for c in changed["execution"]["commands"]},
            set(commands) - omitted,
        )
        finish = turn.model_copy(update={"decision": "finish"})
        await checks.run(workspace, source, finish, 30, 2)
        self.assertEqual(workspace.execute.await_args.args[1], commands)
        source.files[-1].content += "\n"
        await checks.run(workspace, source, turn, 30, 3)
        self.assertEqual(workspace.execute.await_args.args[1], commands)
