"""Regression tests for autonomous engine reliability, caching, and anti-loop fixes."""

from __future__ import annotations

import inspect
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from google.genai import types
from pydantic import BaseModel

from core.v1.integrations.gemini.prompt_cache import GeminiPromptCache
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.budget import Ledger
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AIResult,
    AISource,
    json_safe_asdict,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    CoverageCheck,
    ReviewFinding,
    ScopedRepairReview,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.agents.workflow.conversation_lock import ConversationExecutionLock
from core.v1.services.build.coding_agent import CodingProgress
from core.v1.services.build.coding_contracts import CodingObservation, CodingSession
from core.v1.services.build.coding_tools import tool_context
from core.v1.services.build.outcome_review import open_repair_outcomes
from core.v1.services.build.profile_harness import _check_groups
from core.v1.services.build.schemas import (
    BuildProject,
    BuildReview,
    ProjectFile,
    TaskImplementation,
)
from core.v1.services.code_change import sandbox_pool
from core.v1.services.context.corpus_sections import write_receipt
from core.v1.services.context.package_review import RepairScope
from core.v1.services.prototype.parallel_repair import screen_groups
from model.api.v1.code_change import CodeReviewAssessment, CodeReviewFinding
from tests.test_lifecycle_budget import FakeBudget
from utils.v1.errors import ProviderUnavailableError


class _Reply(BaseModel):
    answer: str


class AutonomousEngineHardeningTests(unittest.IsolatedAsyncioTestCase):
    async def test_conversation_lock_sets_keepalives_and_terminates_on_close_error(
        self,
    ):
        connection = AsyncMock()
        connection.terminate = Mock()
        connection.fetchval.side_effect = [True, True]
        connection.close.side_effect = OSError("broken pipe")
        lock = ConversationExecutionLock(uuid4())
        with patch(
            "core.v1.services.agents.workflow.conversation_lock.asyncpg.connect",
            new=AsyncMock(return_value=connection),
        ) as connect:
            await lock.acquire()
            settings = connect.await_args.kwargs["server_settings"]
            self.assertEqual(settings["tcp_keepalives_idle"], "30")
            self.assertEqual(settings["tcp_keepalives_interval"], "10")
            self.assertEqual(settings["tcp_keepalives_count"], "3")
            self.assertIn("aiae.workspace_key", settings)
            await lock.release()
            connection.terminate.assert_called_once()

    async def test_conversation_lock_terminates_when_cancelled_during_unlock(self):
        import asyncio

        connection = AsyncMock()
        connection.terminate = Mock()
        connection.fetchval.side_effect = [True, asyncio.CancelledError()]
        lock = ConversationExecutionLock(uuid4())
        with patch(
            "core.v1.services.agents.workflow.conversation_lock.asyncpg.connect",
            new=AsyncMock(return_value=connection),
        ):
            await lock.acquire()
            with self.assertRaises(asyncio.CancelledError):
                await lock.release()
            connection.terminate.assert_called_once()

    async def test_budget_release_frees_slot_and_repeat_count(self):
        budget = FakeBudget()
        row = {"id": "c1", "recovery": False, "recovery_scope": "s", "input_hash": "h"}
        req = AIRequest("sys", (), (), _Reply, "m", "v1", "low")
        await budget.admit(row, "build_agent", req)
        await budget.release("c1")
        charge = budget.ledger.charges["c1"]
        self.assertTrue(charge.settled)
        self.assertEqual((charge.incoming, charge.outgoing), (0, 0))
        ledger = Ledger(started=0.0, authorized_extension=False)
        for i in range(4):
            key = f"r{i}"
            ledger.reserve(key, "build_agent", "s", "same", False, 10, 10, 0.0)
            ledger.charges[key].incoming = 0
            ledger.charges[key].outgoing = 0
            ledger.charges[key].settled = True
        # Zero-cost settled pre-dispatch failures must not trip unchanged-request cap.
        reused = ledger.reserve("r4", "build_agent", "s", "same", False, 10, 10, 0.0)
        self.assertEqual(reused.pool, "primary")

    def test_gemini_thought_parts_and_signatures_roundtrip(self):
        sig = b"\x01\x02sig"
        resp = types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(
                        parts=[
                            types.Part(
                                text="step 1", thought=True, thought_signature=sig
                            ),
                            types.Part(text='{"answer":"ok"}'),
                        ]
                    )
                )
            ]
        )
        extracted = GeminiAIProvider._extract_reasoning_parts(resp)
        self.assertEqual(extracted, (("step 1", sig),))
        req = AIRequest(
            "sys",
            (
                AIMessage("user", "go"),
                AIMessage("assistant", "done", reasoning_parts=extracted),
            ),
            (),
            _Reply,
            "m",
            "v1",
            "low",
        )
        contents = GeminiAIProvider._build_contents(req)
        model_parts = contents[1].parts
        self.assertTrue(model_parts[0].thought)
        self.assertEqual(model_parts[0].thought_signature, sig)
        self.assertEqual(model_parts[0].text, "step 1")
        self.assertEqual(model_parts[1].text, "done")

    def test_repair_outcome_key_dedupes_severity_and_recommendation_edits(self):
        project = BuildProject(
            title="t",
            runtime_id="python-stdlib",
            tasks=[
                TaskImplementation(
                    task_id="TASK-001",
                    requirement_ids=["REQ-001"],
                    paths=["app.py"],
                    explanation="impl",
                )
            ],
            limitations=[],
            files=[ProjectFile(path="app.py", content="x = 1\n")],
        )
        f1 = CodeReviewFinding(
            severity="high",
            path="app.py",
            evidence="Missing auth check on POST /items",
            recommendation="Add guard",
        )
        f2 = CodeReviewFinding(
            severity="medium",
            path="app.py",
            evidence="Missing  auth check on POST /items",
            recommendation="Enforce role guard before write",
        )
        r1 = BuildReview(
            attempt=1,
            project_sha256="a" * 64,
            assessment=CodeReviewAssessment(
                summary="s", verdict="needs_attention", findings=[f1]
            ),
        )
        r2 = BuildReview(
            attempt=2,
            project_sha256="a" * 64,
            assessment=CodeReviewAssessment(
                summary="s", verdict="needs_attention", findings=[f2]
            ),
        )
        pending = open_repair_outcomes((r1, r2), project)
        self.assertEqual(len(pending), 1)

    def test_defect_anchors_ignore_severity_confidence_and_source_ids(self):
        a = ScopedRepairReview(
            coverage=[],
            decision_checks=[],
            findings=[
                ReviewFinding(
                    item_key="REQ-001",
                    location="/requirements/0",
                    issue="issue a",
                    evidence="Missing denial",
                    correction="fix",
                    severity="material",
                    confidence="high",
                    repair_source_ids=["id-1"],
                )
            ],
        )
        b = ScopedRepairReview(
            coverage=[],
            decision_checks=[],
            findings=[
                ReviewFinding(
                    item_key="REQ-001",
                    location="/requirements/0",
                    issue="issue b",
                    evidence="Missing  denial",
                    correction="other fix",
                    severity="minor",
                    confidence="medium",
                    repair_source_ids=["id-2"],
                )
            ],
        )
        self.assertEqual(a.defect_anchors(), b.defect_anchors())

    def test_evidence_reads_cannot_reset_stall_clock_forever(self):
        session = CodingSession()
        progress = CodingProgress(session)
        for i in range(6):
            obs = CodingObservation(
                sequence=i,
                source_sha256="s" * 64,
                decision="continue",
                latency_ms=1,
                observations_json=json.dumps(
                    {
                        "evidence_reads": [
                            {
                                "artifact_id": "a",
                                "section": "s",
                                "offset": i,
                                "text": f"page {i}",
                            }
                        ]
                    }
                ),
            )
            progress.observe(obs)
        # First 3 evidence-only pages reset stalled; remaining 3 must accumulate.
        self.assertEqual(progress.stalled, 3)

    def test_check_groups_batches_non_adjacent_static_checks_with_build_barrier(self):
        commands = [
            {"stage": "install", "cwd": "."},
            {"stage": "lint", "cwd": "."},
            {"stage": "lint", "cwd": "frontend"},
            {"stage": "build", "cwd": "frontend"},
            {"stage": "lint", "cwd": "backend"},
            {"stage": "test", "cwd": "."},
        ]
        # Post-build static checks stay after build; pre-build static checks batch.
        groups = list(_check_groups(commands, True))
        self.assertEqual([len(g) for g in groups], [1, 2, 1, 1, 1])

    async def test_sandbox_pool_caches_only_digest_pinned_images(self):
        digest = "sha256:" + "a" * 64
        sandbox_pool._IMAGE_CACHE.clear()
        mock_run = AsyncMock(return_value=(0, False, digest))
        with patch.object(sandbox_pool, "run_container", new=mock_run) as run:
            pinned = f"img@{digest}"
            self.assertEqual(await sandbox_pool.installed("ctx", pinned), digest)
            self.assertEqual(await sandbox_pool.installed("ctx", pinned), digest)
            self.assertEqual(run.await_count, 1)
            self.assertEqual(await sandbox_pool.installed("ctx", "img:latest"), digest)
            self.assertEqual(await sandbox_pool.installed("ctx", "img:latest"), digest)
            self.assertEqual(run.await_count, 3)

    async def test_write_receipt_writes_single_serialized_payload(self):
        saved = {}

        async def save(*, object_key, content, content_type):
            saved[object_key] = (await content.read(4096), content_type)

        storage = SimpleNamespace(save=save)
        await write_receipt(storage, "k.json", {"a": 1})
        raw, ctype = saved["k.json"]
        self.assertEqual(ctype, "application/json")
        self.assertEqual(json.loads(raw)["body"], {"a": 1})
        self.assertTrue(inspect.iscoroutinefunction(storage.save))

    async def test_prompt_cache_eager_creates_on_first_use_and_shares_supported_model(
        self,
    ):
        from collections import OrderedDict
        from datetime import UTC, datetime, timedelta

        created = []

        async def create(**kwargs):
            created.append(kwargs["model"])
            return SimpleNamespace(
                name="cachedContents/eager1",
                expire_time=datetime.now(UTC) + timedelta(minutes=10),
            )

        client = SimpleNamespace(
            aio=SimpleNamespace(caches=SimpleNamespace(create=create))
        )
        src = AISource(
            uuid4(), "spec.md", "requirement_baseline", "text/markdown", "x" * 200
        )
        request = AIRequest(
            system_instruction="Static instructions",
            messages=(AIMessage("user", "go"),),
            sources=(src,),
            response_schema=_Reply,
            model="gemini-eager-test",
            prompt_version="v1",
            thinking_level="low",
            cache_eager=True,
        )
        shared: OrderedDict = OrderedDict()
        first = GeminiPromptCache()
        first.bind(shared, "p/v/u")
        handle, count = await first.get(
            client, request, GeminiAIProvider._source_content
        )
        self.assertEqual((handle, count), ("cachedContents/eager1", 1))
        self.assertEqual(created, ["gemini-eager-test"])
        # Second session in same scope skips probing model capability.
        second = GeminiPromptCache()
        second.bind(shared, "p/v/u")
        self.assertTrue(second._supported("gemini-eager-test"))

    async def test_provider_keeps_cache_on_unrelated_400_error(self):
        from google.genai import errors as genai_errors

        from config.v1.metiq_config import GeminiConfig

        err = genai_errors.APIError(
            400, {"error": {"message": "Invalid JSON schema syntax"}}
        )

        async def failing_stream(**kwargs):
            raise err

        fake_client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(generate_content_stream=failing_stream)
            )
        )
        provider = GeminiAIProvider(
            GeminiConfig(GEMINI_MODEL="gemini-test"),
        )
        provider._client = fake_client
        provider._prompt_cache = SimpleNamespace(
            get=AsyncMock(return_value=("cachedContents/live", 1)),
            invalidate=AsyncMock(),
        )
        req = AIRequest(
            system_instruction="sys",
            messages=(AIMessage("user", "hi"),),
            sources=(AISource(uuid4(), "s.md", "doc", "text/plain", "body"),),
            response_schema=_Reply,
            model="gemini-test",
            prompt_version="v1",
            thinking_level="low",
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await provider.generate(req)
        self.assertEqual(caught.exception.error_code, "provider_invalid_request")
        provider._prompt_cache.invalidate.assert_not_awaited()

    def test_coding_tools_preserves_structured_test_failures_when_cropping(self):
        payload = {
            "execution": {
                "exit_code": 1,
                "output": "log line\n" * 4000,
                "commands": [
                    {
                        "index": 0,
                        "exit_code": 1,
                        "output_excerpt": "noise " * 1000,
                        "test_failures": [
                            {
                                "name": "test_auth",
                                "message": "AssertionError: expected 403 got 200",
                            }
                        ],
                    }
                ],
                "diagnostics": [],
            }
        }
        cropped = json.loads(tool_context(json.dumps(payload), limit=4000))
        failures = cropped["execution"]["commands"][0]["test_failures"]
        self.assertEqual(len(failures), 1)
        self.assertIn("expected 403 got 200", failures[0]["message"])

    def test_parallel_repair_groups_four_owners_and_single_screen_unassigned(self):
        review = ArtifactQualityReview(
            coverage=[
                CoverageCheck(
                    evidence=f"REQ-00{i} desc",
                    candidate_location=f"SCR-0{(i - 1) % 2 + 1}",
                    status="covered",
                    explanation="ok",
                )
                for i in range(1, 5)
            ],
            decision_checks=[],
            findings=[
                *[
                    ReviewFinding(
                        item_key=f"REQ-00{i}",
                        location=f"SCR-0{(i - 1) % 2 + 1}",
                        issue=f"issue {i}",
                        evidence="ev",
                        correction="fix",
                        severity="material",
                        confidence="high",
                        repair_source_ids=[],
                    )
                    for i in range(1, 5)
                ],
                ReviewFinding(
                    item_key=None,
                    location="SCR-01",
                    issue="missing label",
                    evidence="ev",
                    correction="fix label",
                    severity="material",
                    confidence="high",
                    repair_source_ids=[],
                ),
            ],
        )
        groups = screen_groups(review)
        self.assertEqual(len(groups), 2)
        self.assertEqual(
            set().union(*groups), {"REQ-001", "REQ-002", "REQ-003", "REQ-004"}
        )

    def test_repair_scope_local_accepts_minor_with_material_but_rejects_blocker(self):
        pkg = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="One",
                    statements=[
                        ContextPackageStatementOutput(
                            text="Rule one",
                            classification="supported",
                            source_references=[],
                        )
                    ],
                ),
                ContextPackageSectionOutput(
                    heading="Two",
                    statements=[
                        ContextPackageStatementOutput(
                            text="Rule two",
                            classification="supported",
                            source_references=[],
                        )
                    ],
                ),
            ]
        )
        base = dict(
            coverage=[
                CoverageCheck(
                    evidence="REQ-001",
                    candidate_location="/sections/0/statements/0/text",
                    status="covered",
                    explanation="ok",
                )
            ],
            decision_checks=[],
        )
        mixed = ArtifactQualityReview(
            **base,
            findings=[
                ReviewFinding(
                    item_key="REQ-001",
                    location="/sections/0/statements/0/text",
                    issue="mat",
                    evidence="ev",
                    correction="fix",
                    severity="material",
                    confidence="high",
                ),
                ReviewFinding(
                    item_key="REQ-001",
                    location="/sections/0/statements/0/text",
                    issue="min",
                    evidence="ev",
                    correction="polish",
                    severity="minor",
                    confidence="low",
                ),
            ],
        )
        self.assertIsNotNone(RepairScope.local(pkg, mixed))
        blocked = mixed.model_copy(
            update={
                "findings": [
                    mixed.findings[0].model_copy(update={"severity": "blocker"})
                ]
            }
        )
        self.assertIsNone(RepairScope.local(pkg, blocked))

    def test_json_safe_asdict_drops_reasoning_bytes_for_checkpoint_saves(self):
        msg = AIMessage("assistant", "ok", reasoning_parts=(("thinking", b"\x01\x02"),))
        res = AIResult(
            output={"k": "v"},
            provider="gemini",
            model="gemini-4-hydrogen",
            input_token_count=10,
            output_token_count=5,
            latency_ms=100,
            response_hash="abc",
            reasoning_parts=(("thinking", b"\x01\x02"),),
        )
        msg_json = json.loads(json.dumps(json_safe_asdict(msg)))
        res_json = json.loads(json.dumps(json_safe_asdict(res)))
        self.assertNotIn("reasoning_parts", msg_json)
        self.assertNotIn("reasoning_parts", res_json)
        self.assertEqual(AIResult(**res_json).reasoning_parts, ())

    def test_compact_flow_outline_expands_integer_edge_indices(self):
        from core.v1.services.data_design.flow_outline import CompactFlowOutline

        wire = {
            "start": 1,
            "steps": [
                {
                    "id": 1,
                    "name": "Check",
                    "kind": "decision",
                    "owners": ["REQ-001"],
                    "edges": [
                        {"to": 2, "when": "Approved role and valid consent"},
                        {"to": 3, "when": "Missing consent"},
                    ],
                },
                {
                    "id": 2,
                    "name": "Write",
                    "kind": "action",
                    "owners": ["REQ-001"],
                    "edges": [],
                },
                {
                    "id": 3,
                    "name": "Deny",
                    "kind": "outcome",
                    "owners": ["REQ-001"],
                    "edges": [],
                },
            ],
            "sections": [{"steps": [1, 2, 3], "cases": ["001.01"]}],
            "guards": [{"decision": 1, "allow": 0, "also": [], "write": 2}],
            "creations": [],
            "authority": [],
            "views": [
                {
                    "label": "Main",
                    "kind": "journey",
                    "steps": [1, 2, 3],
                    "branches": [{"step": 1, "when": 1}],
                }
            ],
            "excluded": [],
            "non_data_requirements": [],
            "unresolved_questions": [],
        }
        parsed = CompactFlowOutline.model_validate(wire)
        self.assertEqual(
            parsed.write_guards[0].allowed_condition,
            "Approved role and valid consent",
        )
        self.assertEqual(
            parsed.required_views[0].required_branches[0].condition,
            "Missing consent",
        )

    def test_flow_recovery_auto_recheck_policy(self):
        """Allow bounded self-repair only for non-blocker technical flow findings."""
        from config.v1.metiq_config import gemini_config
        from core.v1.services.agents.runtime.contracts import AIResult
        from core.v1.services.agents.runtime.quality_review import QualityReviewError
        from core.v1.services.agents.runtime.quality_review_models import (
            ArtifactQualityReview,
        )
        from core.v1.services.data_design.generation import _FlowReviewRecovery

        stub_result = AIResult(
            output=object(),
            provider="google-vertex-ai",
            model="gemini-4-hydrogen",
            input_token_count=0,
            output_token_count=0,
            latency_ms=0,
            response_hash="h",
        )
        cov = [
            dict(
                evidence="REQ-006-SC-03",
                candidate_location="scenario_paths/REQ-006-SC-03",
                status="conflict",
                explanation="Starts at STEP-022 instead of STEP-001.",
            )
        ]
        technical = QualityReviewError(
            ArtifactQualityReview(
                coverage=cov,
                decision_checks=[],
                findings=[
                    dict(
                        item_key="REQ-006-SC-03",
                        location="scenario_paths/REQ-006-SC-03",
                        issue="additional_runs starts at STEP-022 instead of STEP-001",
                        evidence="STEP-022",
                        correction="Change trigger_step_id from STEP-022 to STEP-001.",
                        severity="material",
                        confidence="high",
                    )
                ],
            )
        )
        blocker = QualityReviewError(
            ArtifactQualityReview(
                coverage=cov,
                decision_checks=[],
                findings=[
                    dict(
                        item_key="STEP-001",
                        location="STEP-001",
                        issue="Policy conflict requires owner decision",
                        evidence="STEP-001",
                        correction="Ask owner.",
                        severity="blocker",
                        confidence="high",
                    )
                ],
            )
        )
        decision_conflict = QualityReviewError(
            ArtifactQualityReview(
                coverage=cov,
                decision_checks=[
                    dict(
                        pending_decision="Retention period",
                        candidate_assertion="Delete after 30 days",
                        candidate_location="/steps/0/rules/0",
                        status="conflict",
                        explanation="Conflicts with open decision.",
                    )
                ],
                findings=[
                    dict(
                        item_key="STEP-001",
                        location="STEP-001",
                        issue="Assumed retention period",
                        evidence="30 days",
                        correction="Keep conditional.",
                        severity="material",
                        confidence="high",
                    )
                ],
            )
        )
        stopped = QualityReviewError(technical.review)
        stopped.retry_stopped = True

        recovery = _FlowReviewRecovery(recovered=False)
        self.assertFalse(
            recovery.try_auto_recheck(technical, split_flow=False, result=stub_result)
        )
        self.assertFalse(
            recovery.try_auto_recheck(blocker, split_flow=True, result=stub_result)
        )
        self.assertFalse(
            recovery.try_auto_recheck(
                decision_conflict, split_flow=True, result=stub_result
            )
        )
        self.assertFalse(
            recovery.try_auto_recheck(stopped, split_flow=True, result=stub_result)
        )
        with patch.object(gemini_config, "GEMINI_FLOW_AUTO_RECHECK_PASSES", 2):
            self.assertTrue(
                recovery.try_auto_recheck(
                    technical, split_flow=True, result=stub_result
                )
            )
            self.assertTrue(
                recovery.try_auto_recheck(
                    technical, split_flow=True, result=stub_result
                )
            )
            self.assertFalse(
                recovery.try_auto_recheck(
                    technical, split_flow=True, result=stub_result
                )
            )

    def test_repair_thinking_level_tiers_mechanical_flow_repairs(self):
        """Start mechanical flow repairs at low; keep review/late repairs at medium."""
        from config.v1.metiq_config import gemini_config
        from core.v1.services.agents.runtime.quality_review import QualityReviewError
        from core.v1.services.agents.runtime.quality_review_models import (
            ArtifactQualityReview,
        )
        from core.v1.services.data_design.flow_views import RoutePlanError
        from core.v1.services.data_design.generation import _repair_thinking_level
        from model.api.v1.data_design import DataDesignStep

        route_err = RoutePlanError(["REQ-001-SC-01: unreachable"])
        review_err = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="REQ-001-SC-01",
                        candidate_location="scenario_paths/REQ-001-SC-01",
                        status="missing",
                        explanation="Missing guard.",
                    )
                ],
                decision_checks=[],
                findings=[],
            )
        )
        with (
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "low"),
            patch.object(
                gemini_config, "GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL", "medium"
            ),
        ):
            self.assertEqual(
                _repair_thinking_level(
                    DataDesignStep.FLOW,
                    0,
                    route_err,
                    local_mapping_fix=False,
                    local_model_fix=False,
                ),
                "low",
            )
            self.assertEqual(
                _repair_thinking_level(
                    DataDesignStep.FLOW,
                    1,
                    route_err,
                    local_mapping_fix=False,
                    local_model_fix=False,
                ),
                "low",
            )
            self.assertEqual(
                _repair_thinking_level(
                    DataDesignStep.FLOW,
                    2,
                    route_err,
                    local_mapping_fix=False,
                    local_model_fix=False,
                ),
                "medium",
            )
            self.assertEqual(
                _repair_thinking_level(
                    DataDesignStep.FLOW,
                    0,
                    review_err,
                    local_mapping_fix=False,
                    local_model_fix=False,
                ),
                "medium",
            )

    async def test_instruction_repair_keeps_business_uat_and_inserts_reload(self):
        """Do not discard a valid business_uat fix just to add a missing reload."""
        from uuid import uuid4

        from core.v1.services.agents.runtime.contracts import (
            AIRequest,
            AIResult,
            AISource,
        )
        from core.v1.services.agents.runtime.schemas import (
            BusinessUATView,
            TestCaseBaselineOutput,
            TestCaseOutput,
        )
        from core.v1.services.requirements.baseline_contract import (
            case_instruction_issues,
        )
        from core.v1.services.requirements.story_generation import (
            ReloadInstruction,
            ReloadPatch,
            _repair_case_group,
        )

        tc10 = TestCaseOutput(
            case_id="TC-010",
            requirement_ids=["REQ-001"],
            scenario_ids=["REQ-001-SC-01"],
            title="Persist edited task across reload",
            category="positive",
            preconditions=["User is signed in."],
            steps=["Edit task T1.", "Save task T1."],
            expected_result="Task T1 keeps its edit after a browser reload.",
            mandatory=True,
            audience="business",
            business_workflow="Tasks",
            business_uat=None,
        )
        tc11 = TestCaseOutput(
            case_id="TC-011",
            requirement_ids=["REQ-001"],
            scenario_ids=["REQ-001-SC-02"],
            title="Create task",
            category="positive",
            preconditions=["User is signed in."],
            steps=["Create task T2."],
            expected_result="Task T2 appears in list.",
            mandatory=True,
            audience="business",
            business_workflow="Tasks",
            business_uat=None,
        )
        baseline = TestCaseBaselineOutput(cases=[tc10, tc11])
        findings = case_instruction_issues(baseline)
        fixed_uat = TestCaseBaselineOutput(
            cases=[
                tc10.model_copy(
                    update={
                        "business_uat": BusinessUATView(
                            scenario=tc10.title,
                            steps=["Edit T1.", "Save T1.", "Refresh the page."],
                            expected_result="Edit persists.",
                        )
                    }
                ),
                tc11.model_copy(
                    update={
                        "business_uat": BusinessUATView(
                            scenario=tc11.title,
                            steps=["Create T2."],
                            expected_result="T2 appears.",
                        )
                    }
                ),
            ]
        )
        reload_patch = ReloadPatch(
            insertions=[
                ReloadInstruction(
                    case_id="TC-010",
                    after_step=2,
                    same_record_check="Verify task T1 still shows the saved edit.",
                )
            ]
        )
        schemas_seen = []

        async def fake_generate(req):
            schemas_seen.append(req.response_schema)
            out = (
                fixed_uat
                if req.response_schema is TestCaseBaselineOutput
                else reload_patch
            )
            return AIResult(
                output=out,
                provider="google-vertex-ai",
                model="gemini-4-hydrogen",
                input_token_count=10,
                output_token_count=5,
                latency_ms=5,
                response_hash="h",
            )

        req = AIRequest(
            system_instruction="test",
            messages=(),
            sources=(
                AISource(
                    uuid4(),
                    "reqs.md",
                    "requirement_baseline",
                    "text/markdown",
                    "## REQ-001 · Tasks\nCreate and edit tasks.",
                ),
            ),
            response_schema=TestCaseBaselineOutput,
            model="gemini-4-hydrogen",
            prompt_version="v1",
            thinking_level="medium",
        )
        result = await _repair_case_group(
            SimpleNamespace(generate=fake_generate),
            req,
            baseline,
            findings,
            storage=None,
            checkpoint_scope=None,
            supplemental_ids=frozenset(),
            isolated=False,
        )
        self.assertEqual(schemas_seen, [TestCaseBaselineOutput, ReloadPatch])
        self.assertEqual(case_instruction_issues(result.output), {})
        by_id = {c.case_id: c for c in result.output.cases}
        self.assertIsNotNone(by_id["TC-010"].business_uat)
        self.assertIsNotNone(by_id["TC-011"].business_uat)
        self.assertIn("Reload the page.", " ".join(by_id["TC-010"].steps))

    def test_adaptive_build_thinking_escalates_on_complex_and_repair(self):
        from dataclasses import replace

        from config.v1.metiq_config import gemini_config
        from core.v1.services.build.drafting import (
            _adaptive_repair_request,
            _build_thinking_level,
            _qa_build_request,
        )
        from core.v1.services.planning.schemas import ImplementationTask

        req = AIRequest(
            system_instruction="build",
            messages=(),
            sources=(),
            response_schema=BuildReview,
            model="gemini-4-hydrogen",
            prompt_version="v1",
            thinking_level="medium",
        )
        simple = ImplementationTask(
            task_id="TASK-001",
            title="Health check",
            description="Return ok.",
            requirement_ids=["REQ-001"],
            depends_on=[],
            test_ids=["TC-001"],
            acceptance_criteria=["GET /health returns 200."],
            data_references=[],
            ui_impact="no_ui",
            ui_intent="No UI changes.",
            open_decisions=[],
        )
        complex_task = simple.model_copy(
            update={"requirement_ids": ["REQ-001", "REQ-002"]}
        )
        with (
            patch.object(gemini_config, "GEMINI_BUILD_THINKING_LEVEL", "adaptive"),
            patch.object(gemini_config, "GEMINI_COMPLEX_THINKING_LEVEL", "medium"),
        ):
            self.assertEqual(_qa_build_request(req).thinking_level, "low")
            self.assertEqual(_build_thinking_level(req, [simple]), "low")
            self.assertEqual(_build_thinking_level(req, [complex_task]), "medium")
            self.assertEqual(
                _build_thinking_level(req, [simple], repairing=True), "medium"
            )
            low_req = replace(req, thinking_level="low")
            self.assertEqual(_adaptive_repair_request(low_req).thinking_level, "medium")
        with patch.object(gemini_config, "GEMINI_BUILD_THINKING_LEVEL", "low"):
            self.assertEqual(_build_thinking_level(req, [complex_task]), "low")
            low_req = replace(req, thinking_level="low")
            self.assertEqual(_adaptive_repair_request(low_req).thinking_level, "low")
