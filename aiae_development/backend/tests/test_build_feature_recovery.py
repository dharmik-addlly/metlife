"""Exercise first feature ownership after inspection and recovery exhaust."""

import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.build import drafting
from core.v1.services.build.checkpoint import BuildCheckpoint
from core.v1.services.build.coding_agent import CodingStalled
from core.v1.services.build.editing import FeaturePatch, apply_repair
from core.v1.services.build.schemas import BuildBundle, ProjectFile
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.build.validation import (
    input_manifest,
    reuse_approved_preview,
    source_contract,
)
from core.v1.services.planning.schemas import TestPrerequisite
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import (
    ProfiledBuildProvider,
    build_test_profile,
    profiled_project,
)
from tests.test_build import verification
from tests.test_build_resilience import check


class FeatureRecoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        evidence = build_evidence(
            requirements={"REQ-001": "Open workspace.", "REQ-002": "List records."},
            cases={
                "TC-001": "REQ-001: Open workspace.",
                "TC-002": "REQ-002: List records.",
            },
        )
        plan, _ = source_contract(evidence)
        first, later = plan.plan.tasks
        first.test_ids, later.test_ids = ["TC-001"], ["TC-002"]
        later.depends_on = [first.task_id]
        plan.test_dependencies = [
            TestPrerequisite(
                test_id=t.test_ids[0],
                test_quote=t.description,
                required_task_ids=[*t.depends_on, t.task_id],
                reason=t.description,
            )
            for t in (first, later)
        ]
        content = plan.model_dump_json()
        original = evidence.additional[-1]
        self.evidence = replace(
            evidence,
            additional=(
                *evidence.additional[:-1],
                replace(
                    original,
                    source=replace(original.source, content=content),
                    checksum_sha256=sha256(content.encode()).hexdigest(),
                ),
            ),
        )
        suite = verification()
        suite.files[0].content += "\ndef test_records():\n    assert len([1]) == 1\n"
        suite.cases.append(
            suite.cases[0].model_copy(
                update=dict(
                    test_id="TC-002",
                    requirement_ids=["REQ-002"],
                    test_name="test_records",
                )
            )
        )
        _, meta = TaskBuildScope(task=first, completed_task_ids=()).constrain(
            plan, {"TC-001", "TC-002"}
        )
        self.previous = BuildBundle(
            prompt_version="unit",
            inputs=input_manifest(self.evidence),
            status="checks_passed",
            project=reuse_approved_preview(profiled_project(), self.evidence),
            verification=suite,
            runtime=build_test_profile(),
            checks=[check().model_copy(update={"executed_test_ids": ["TC-001"]})],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
            task_execution=meta,
        )
        self.scope = TaskBuildScope(
            task=later, completed_task_ids=(first.task_id,), previous=self.previous
        )
        self.feature = FeaturePatch(
            new_files=[
                dict(path="records.py", content="def records():\n    return []\n")
            ],
            tasks=[
                dict(
                    task_id=later.task_id,
                    requirement_ids=later.requirement_ids,
                    paths=["records.py"],
                    explanation="List records",
                )
            ],
        )

    async def test_feature_patch_corrects_missing_route_before_native_check(self):
        profile = build_test_profile().model_copy(update={"id": "react-fastapi"})
        self.previous.runtime = profile
        base = self.previous.project
        base.runtime_id = profile.id
        base.files.append(
            ProjectFile(
                path="backend/api.py",
                content='@router.get("/api/home")\ndef home(): pass\n',
            )
        )
        suite = self.previous.verification
        suite.contract = "GET /api/records"
        suite.files[0].content = (
            "def test_home(): pass\n"
            "def test_records():\n"
            "    assert client.get('/api/records').status_code == 200\n"
        )
        fixed = self.feature.model_copy(deep=True)
        fixed.new_files.append(
            ProjectFile(
                path="backend/records.py",
                content='@router.get("/api/records")\ndef records(): return []\n',
            )
        )
        fixed.tasks[0].paths.append("backend/records.py")
        provider = ProfiledBuildProvider(
            [_agent_result(p, "patch") for p in (self.feature, fixed)]
        )
        with (
            TemporaryDirectory() as temp,
            patch.object(drafting, "select_runtime", return_value=profile),
            patch.object(drafting, "image_identity", return_value="sha256:t"),
            patch.object(drafting, "runtime_seeds", return_value=[]),
            patch.object(
                drafting, "format_project", side_effect=lambda app, *_, **kw: app
            ),
            patch.object(drafting, "validate_project"),
            patch.object(drafting, "_prepare_verification", return_value=(suite, [])),
            patch.object(
                drafting.DockerBuildRunner, "check", return_value=check()
            ) as native,
            patch.object(drafting, "_review_build_attempt", return_value=True),
        ):
            await drafting.draft_build(
                provider,
                self.evidence,
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[profile],
                    AIAE_BUILD_ROOT=Path(temp),
                    AIAE_BUILD_AGENT_ENABLED=True,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
                task_scope=self.scope,
            )
        first, retry = [
            r for r in provider.requests if r.response_schema is FeaturePatch
        ]
        self.assertIn("GET /api/records", str(first.messages))
        self.assertIn("static route scan", str(retry.messages))
        native.assert_awaited_once()
        self.assertIn(
            "backend/records.py", [f.path for f in native.await_args.args[0].files]
        )

    async def exercise(self, *, resume=False, saved=False):
        base = self.previous.project
        candidate = apply_repair(
            base,
            self.feature,
            allowed_tasks={"TASK-001": {"REQ-001"}, "TASK-002": {"REQ-002"}},
        )
        candidate = reuse_approved_preview(candidate, self.evidence)
        wrong = self.feature.model_copy(deep=True)
        wrong.tasks[0].requirement_ids = ["REQ-001"]
        provider = ProfiledBuildProvider(
            [] if saved else [_agent_result(v, "patch") for v in (wrong, self.feature)]
        )

        async def code(*args, **options):
            if saved and options["recover_edits"]:
                await args[-1](candidate, None)
            raise CodingStalled("No new check results")

        original = drafting._recover_build_attempt

        def recover(*args, **kwargs):
            path, state, pending = original(*args, **kwargs)
            if resume:
                state = BuildCheckpoint(
                    workspace_key=uuid4().hex,
                    project=base.model_copy(deep=True),
                    feedback="GET /api/records",
                )
            return path, state, pending

        with (
            TemporaryDirectory() as temp,
            patch.object(
                drafting, "image_identity", AsyncMock(return_value="sha256:t")
            ),
            patch.object(drafting, "_recover_build_attempt", side_effect=recover),
            patch.object(drafting, "_review_patch_fits", return_value=False),
            patch.object(
                drafting,
                "_prepare_verification",
                AsyncMock(return_value=(self.previous.verification, [])),
            ),
            patch.object(
                drafting, "missing_task_operations", return_value=["GET /api/records"]
            ) as scan,
            patch.object(drafting, "code_with_tools", side_effect=code) as coder,
            patch.object(drafting, "rejected_edit_feedback", return_value="bad anchor"),
            patch.object(
                drafting.DockerBuildRunner, "check", AsyncMock(return_value=check())
            ) as native,
            patch.object(
                drafting, "_review_build_attempt", return_value=True
            ) as review,
        ):
            result = await drafting.draft_build(
                provider,
                self.evidence,
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[self.previous.runtime],
                    AIAE_BUILD_ROOT=Path(temp),
                    AIAE_BUILD_AGENT_ENABLED=True,
                    AIAE_BUILD_AGENT_REPAIR_TURNS=3,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
                task_scope=self.scope,
            )
        self.assertEqual(scan.call_count, int(not resume))
        initial, recovery = coder.await_args_list
        self.assertIsNone(initial.kwargs["repair_turn_limit"])
        self.assertTrue(recovery.kwargs["recover_edits"])
        self.assertEqual(recovery.kwargs["repair_turn_limit"], 3)
        native.assert_awaited_once()
        review.assert_awaited_once()
        self.assertEqual(native.await_args.kwargs["case_ids"], {"TC-001", "TC-002"})
        self.assertEqual(native.await_args.args[0].files, candidate.files)
        self.assertEqual(result.output.project.tasks[-1].requirement_ids, ["REQ-002"])
        self.assertEqual([t.task_id for t in base.tasks], ["TASK-001"])
        requests = [r for r in provider.requests if r.response_schema is FeaturePatch]
        if saved:
            self.assertEqual(requests, [])
            return
        first, retry = requests
        self.assertIn("GET /api/records", str(first.messages))
        self.assertIn("TASK-002", first.messages[-1].text)
        self.assertIn("ownership", str(retry.messages))
        cases = next(s for s in first.sources if s.category == "test_case_baseline")
        self.assertIn("TC-002", cases.content)
        self.assertNotIn("TC-001", cases.content)

    async def test_stalled_recovery_keeps_ownership_and_cumulative_checks(self):
        await self.exercise()

    async def test_resumed_attempt_uses_the_same_scope_without_rescanning(self):
        await self.exercise(resume=True)

    async def test_saved_recovery_edit_runs_checks_without_another_patch(self):
        await self.exercise(saved=True)
