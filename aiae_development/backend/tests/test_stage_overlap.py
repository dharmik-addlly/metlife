"""Exercise the prototype's bounded synthetic data preparation."""

import asyncio
import hashlib
import json
import unittest
from contextlib import nullcontext
from dataclasses import replace
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.jobs.worker import AgentRunWorker
from core.v1.services.agents.runtime.contract_work import (
    ContractWorkers,
    contract_workers,
)
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    pending_preparations,
)
from core.v1.services.agents.runtime.preparation import ModelSlots, SpareCapacity
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    SubjectReview,
)
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceObjectIdentity,
)
from core.v1.services.context.source_extractors import label_untrusted_text
from core.v1.services.delivery_stages.fixture_repair import (
    FixtureSeedDraft,
    FixtureSeries,
)
from core.v1.services.delivery_stages.schemas import CaseFixture, SyntheticDataset
from core.v1.services.delivery_stages.service import draft_dataset
from core.v1.services.planning.drafting import (
    draft_implementation_plan,
    draft_planning_outcomes,
    prepare_planning_tasks,
)
from core.v1.services.planning.schemas import (
    PlanningObligations,
    TaskPlan,
    TaskPlanRevision,
    TestPrerequisites,
)
from core.v1.services.prototype.generation import (
    _draft_in_parallel,
    _settled_case_count,
)
from core.v1.services.prototype.schemas import PrototypeBundle
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.delivery_stage_results import dataset, er_model
from tests.planning_results import task_plan
from tests.prototype_fixture import prototype_plan
from utils.v1.errors import ConflictError, ProviderUnavailableError

OUTCOMES = "core.v1.services.planning.drafting.draft_planning_outcomes"
PREPARE = "core.v1.services.delivery_stages.service.draft_dataset"
PROTOTYPE = "core.v1.services.prototype.generation.draft_prototype"


class StageOverlapTests(unittest.IsolatedAsyncioTestCase):
    async def test_prepared_tasks_rechecked_only_for_same_screen_and_fixture(self):
        await self.check_prepared_tasks(interrupted=False)

    async def test_cancelled_prerequisite_audit_retains_unpublished_task_draft(self):
        await self.check_prepared_tasks(interrupted=True)

    async def test_large_plan_reuses_prepared_tasks_and_prerequisites(self):
        await self.check_prepared_tasks(interrupted=False, count=65)

    async def test_held_test_allows_prepared_tasks_with_exact_fixture_identity(self):
        await self.check_prepared_tasks(interrupted=False, held=True)

    def prepared_evidence(self, count=1, held=False):
        cases = {
            f"TC-{i:03}": "REQ-001: Check permission before contact."
            for i in range(1, count + 1)
        }
        if held:
            cases["TC-999"] = (
                "REQ-001: Verify the external service.\n- **Mandatory:** No\n"
                "- **Preconditions:**\n- Blocked until: Access approved.\n"
                "- **Steps:**\n1. Connect."
            )
        evidence = build_evidence(
            requirements={"REQ-001": "Only contact leads with confirmed consent."},
            cases=cases,
        )
        fixtures = dataset()
        fixtures.scenario_coverage = [
            fixtures.scenario_coverage[0].model_copy(update={"test_id": f"TC-{i:03}"})
            for i in range(1, count + 1)
        ]
        if held:
            fixtures.scenario_coverage.append(
                CaseFixture(
                    test_id="TC-999",
                    rows=[],
                    disposition="blocked",
                    reason="Access approved.",
                )
            )
        evidence = replace(
            evidence,
            additional=tuple(
                replace(
                    row, source=replace(row.source, content=fixtures.model_dump_json())
                )
                if row.source.category == "synthetic_dataset"
                else row
                for row in evidence.additional
                if row.source.category != "implementation_plan"
            ),
        )
        return evidence, cases

    async def test_rejected_task_draft_can_resume_with_one_scoped_correction(self):
        await self.check_rejected_tasks(count=1)

    async def test_parallel_planning_does_not_redraft_a_matching_rejected_plan(self):
        await self.check_rejected_tasks(count=65)

    async def test_stale_and_corrupt_rejections_do_not_supply_a_plan(self):
        evidence, _ = self.prepared_evidence()
        candidate = task_plan()
        candidate.tasks[0].acceptance_criteria.append("OBL-999")
        provider = LifecycleProvider([_agent_result(candidate, "t")])
        outcomes = await draft_planning_outcomes(
            evidence, provider, self.storage, (), []
        )
        with self.assertRaises(ProviderUnavailableError):
            await prepare_planning_tasks(
                provider, evidence, self.storage, (), [], outcomes
            )
        changed = replace(
            evidence,
            additional=tuple(
                replace(
                    row,
                    source=replace(
                        row.source,
                        content=row.source.content.replace(
                            "Workspace", "New workspace"
                        ),
                    ),
                )
                if row.source.category == "html_prototype"
                else row
                for row in evidence.additional
            ),
        )
        for current, corrupt in ((changed, False), (evidence, True)):
            storage = MemoryArtifactStorage()
            storage.values.update(self.storage.values)
            if corrupt:
                key = next(
                    k for k in storage.values if k.endswith(".tasks.rejected.json")
                )
                stale = json.loads(storage.values[key])
                stale["output"]["diagnostic"] = "Unbound diagnostic"
                storage.values[key] = json.dumps(stale).encode()
            fresh = LifecycleProvider([_agent_result(task_plan(), "fresh")])
            await draft_implementation_plan(fresh, current, storage=storage)
            schemas = [r.response_schema for r in fresh.requests]
            self.assertIn(TaskPlan, schemas)
            self.assertNotIn(TaskPlanRevision, schemas)

    async def check_rejected_tasks(self, count):
        evidence, _ = self.prepared_evidence(count)
        candidate = task_plan()
        candidate.tasks[0].depends_on = ["TASK-999"]
        provider = LifecycleProvider([_agent_result(candidate, "t")])
        usage = []
        outcomes = await draft_planning_outcomes(
            evidence, provider, self.storage, (), usage
        )
        with self.assertRaises(ProviderUnavailableError) as failure:
            await prepare_planning_tasks(
                provider, evidence, self.storage, (), usage, outcomes
            )
        diagnostic = failure.exception.detail
        self.assertIn("depends on an unknown task", diagnostic)
        keys = [k for k in self.storage.values if k.endswith(".tasks.rejected.json")]
        self.assertEqual(len(keys), 1)
        saved = json.loads(self.storage.values[keys[0]])
        self.assertEqual(saved["output"]["plan"], candidate.model_dump(mode="json"))
        self.assertEqual(saved["output"]["diagnostic"], diagnostic)
        self.assertFalse(any(k.endswith(".tasks.json") for k in self.storage.values))
        patch_plan = TaskPlanRevision(tasks=[task_plan().tasks[0]], remove_task_ids=[])
        resumed = LifecycleProvider([_agent_result(patch_plan, "p")])
        resumed.generate = AsyncMock(wraps=resumed.generate)
        with self.assertRaises(ProviderUnavailableError):
            await prepare_planning_tasks(
                resumed, evidence, self.storage, (), [], outcomes
            )
        resumed.generate.assert_not_awaited()
        result = await draft_implementation_plan(
            resumed, evidence, storage=self.storage
        )
        requests = [call.args[0] for call in resumed.generate.await_args_list]
        schemas = [r.response_schema for r in requests]
        self.assertNotIn(TaskPlan, schemas)
        self.assertEqual(schemas.count(TaskPlanRevision), 1)
        self.assertIn(
            diagnostic, requests[schemas.index(TaskPlanRevision)].messages[-1].text
        )
        self.assertIn(TestPrerequisites, schemas)
        self.assertIn(schemas[-1], (ArtifactQualityReview, SubjectReview))
        self.assertEqual(result.output.plan.tasks[0].depends_on, ["TASK-002"])

    async def check_prepared_tasks(
        self, *, interrupted: bool, count: int = 1, held: bool = False
    ):
        evidence, cases = self.prepared_evidence(count, held)
        provider = LifecycleProvider([_agent_result(task_plan(), "t")])
        usage = []
        outcomes = await draft_planning_outcomes(
            evidence, provider, self.storage, (), usage
        )
        if interrupted:
            with (
                patch(
                    "core.v1.services.planning.drafting.audit_test_dependencies",
                    side_effect=asyncio.CancelledError,
                ),
                self.assertRaises(asyncio.CancelledError),
            ):
                await prepare_planning_tasks(
                    provider, evidence, self.storage, (), usage, outcomes
                )
        else:
            await prepare_planning_tasks(
                provider, evidence, self.storage, (), usage, outcomes
            )
        self.assertIn(TaskPlan, [r.response_schema for r in provider.requests])
        self.assertEqual(
            TestPrerequisites in [r.response_schema for r in provider.requests],
            not interrupted,
        )
        for change in ("", "html_prototype", "synthetic_dataset"):
            provider.requests.clear()
            provider.results.append(_agent_result(task_plan(), "t"))
            updated = replace(
                evidence,
                additional=tuple(
                    replace(
                        row,
                        source=replace(
                            row.source,
                            content=row.source.content.replace(
                                "Workspace", "New workspace"
                            ).replace("user1@example.test", "new@example.test"),
                        ),
                    )
                    if row.source.category == change
                    else row
                    for row in evidence.additional
                ),
            )
            result = await draft_implementation_plan(
                provider, updated, storage=self.storage
            )
            self.assertEqual(len(result.output.plan.tasks), 2)
            self.assertEqual(len(result.output.test_dependencies), len(cases))
            self.assertEqual(
                any(r.response_schema is TaskPlan for r in provider.requests),
                bool(change),
            )
            if not change:
                self.assertEqual(
                    TestPrerequisites in [r.response_schema for r in provider.requests],
                    interrupted,
                )

    def setUp(self):
        self.enterContext(
            patch(
                "core.v1.services.agents.runtime.review_work._candidate_lock",
                side_effect=lambda *a, **kw: nullcontext(True),
            )
        )
        self.storage = MemoryArtifactStorage()
        self.provider = LifecycleProvider([])
        evidence = build_evidence()
        self.evidence = replace(
            evidence,
            additional=tuple(
                replace(
                    row,
                    source=replace(row.source, content=er_model().model_dump_json()),
                )
                if row.source.category == "entity_relationship_design"
                else row
                for row in evidence.additional
                if row.source.category
                not in {"html_prototype", "synthetic_dataset", "implementation_plan"}
            ),
        )
        self.result = _agent_result("prototype", "p")
        self.events = []

    async def run_pair(self, evidence):
        return await _draft_in_parallel(
            self.provider, evidence, self.events.append, self.storage, ()
        )

    async def test_fixture_snapshots_use_verified_csv_even_on_cache_hits(self):
        model = er_model()
        fields = model.entities[0].fields
        fields[0].data_type = "string"
        fields.append(fields[1].model_copy(update={"name": "original_row"}))
        model.relationships.clear()
        evidence = replace(
            self.evidence,
            additional=tuple(
                replace(
                    row, source=replace(row.source, content=model.model_dump_json())
                )
                if row.source.category == "entity_relationship_design"
                else row
                for row in self.evidence.additional
            ),
        )
        seed = dataset()
        table = seed.tables[0]
        table.columns.append("original_row")
        table.rows = [["001", "normalized", "{}"], ["002", "other", "{}"]]
        self.storage.values["sample"] = raw = (
            b"\xef\xbb\xbfid,email,language,notes\r\n"
            b'001,test@example.test,,"a,b\r\nc  "\r\n'
        )
        sample = replace(
            evidence.source,
            artifact_id=uuid4(),
            category="data_sample",
            display_name="sample.csv",
            content="A prepared summary without original values",
        )
        context = SourceContext(
            evidence.system_version_id,
            "state",
            (sample.artifact_id,),
            (sample,),
            (),
            (),
            evidence.classification,
            (
                SourceObjectIdentity(
                    sample.artifact_id,
                    uuid4(),
                    hashlib.sha256(raw).hexdigest(),
                    "sample",
                    len(raw),
                    ".csv",
                ),
            ),
        )
        provider = LifecycleProvider([_agent_result(seed, "d")])
        for _ in range(2):
            usage = []
            result = await draft_dataset(
                evidence,
                provider,
                self.storage,
                context.sources,
                usage,
                source_context=context,
            )
            rows = result.tables[0].rows
            self.assertEqual(
                json.loads(rows[0][-1]),
                {
                    "id": "001",
                    "email": "test@example.test",
                    "language": "",
                    "notes": "a,b\r\nc  ",
                },
            )
            self.assertEqual(rows[0][1], "normalized")
            self.assertEqual(rows[1][-1], "{}")
        self.assertEqual(usage, [])
        self.storage.values["sample"] = raw.replace(b"001", b"002")
        with self.assertRaisesRegex(ConflictError, "stored source"):
            await draft_dataset(
                evidence,
                provider,
                self.storage,
                context.sources,
                [],
                source_context=context,
            )

    async def test_background_repairs_cannot_exhaust_prototype_retries(self):
        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.telemetry.observations import (
            ObservedProvider,
            WorkflowObservations,
        )

        source = AsyncMock()
        source.generate.return_value = self.result
        journal = WorkflowObservations()
        self.provider = ObservedProvider(source, journal)
        request = AIRequest(
            "retry", (), (), TaskPlan, "test", "v1", "low", recovery=True
        )
        ready = asyncio.Event()

        async def prepare(*args):
            try:
                await self.provider.generate(request)
            finally:
                ready.set()

        async def prototype(*args, **kwargs):
            await ready.wait()
            result = await self.provider.generate(request)
            with self.assertRaises(ProviderUnavailableError):
                await self.provider.generate(
                    replace(request, system_instruction="again")
                )
            return result

        with (
            patch("core.v1.services.telemetry.observations._STAGE_RECOVERY_LIMIT", 1),
            patch(PREPARE, prepare),
            patch(PROTOTYPE, prototype),
        ):
            await self.run_pair(self.evidence)
        self.assertEqual(source.generate.await_count, 2)
        self.assertEqual(sorted(journal.recovery_calls.values()), [1, 1])
        self.assertEqual(len(journal.rows), 2)

    async def test_completed_prototype_cancels_and_drains_unfinished_draft(self):
        started, drained = asyncio.Event(), asyncio.Event()

        async def prepare(*args):
            started.set()
            try:
                await asyncio.Future()
            finally:
                drained.set()

        async def prototype(*args, **kwargs):
            await started.wait()
            return self.result

        async with asyncio.timeout(3):
            with patch(PREPARE, prepare), patch(PROTOTYPE, prototype):
                self.assertIs(await self.run_pair(self.evidence), self.result)
        self.assertTrue(drained.is_set())
        self.assertIn("next stage", self.events[-1]["message"])

    async def test_worker_retains_admitted_fixture_work_after_preview(self):
        started, release = asyncio.Event(), asyncio.Event()
        worker = PendingPreparations()

        async def prepare(*args):
            started.set()
            await release.wait()
            return dataset()

        async def prototype(*args, **kwargs):
            await started.wait()
            return self.result

        with (
            pending_preparations.set(worker),
            patch(PREPARE, prepare),
            patch(PROTOTYPE, prototype),
        ):
            try:
                self.assertIs(await self.run_pair(self.evidence), self.result)
                pending = worker.tasks["prepare_synthetic_data"]
                self.assertFalse(pending.done())
                events = len(self.events)
                release.set()
                await worker.drain(completed=True)
                self.assertEqual(pending.result(), dataset())
                self.assertEqual(len(self.events), events)
            finally:
                await worker.drain(completed=False)

    async def test_fixture_work_leaves_room_for_parallel_screen_reviews(self):
        for limit, slots in ((8, 5), (4, 1), (3, 1), (2, 1)):
            start = AsyncMock(return_value=None)
            self.provider = SimpleNamespace(concurrency_limit=limit)
            with (
                self.subTest(limit=limit),
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8),
                patch.object(agent_run_config, "AIAE_PREPARE_PLANNING_OUTCOMES", False),
                pending_preparations.set(PendingPreparations(start_synthetic=start)),
                patch(PROTOTYPE, return_value=self.result),
            ):
                await self.run_pair(self.evidence)
                self.assertEqual(start.await_args.kwargs["capacity"], slots)

    async def test_worker_requeues_without_restarting_fixture_calls(self):
        started, release, cleaned = asyncio.Event(), asyncio.Event(), asyncio.Event()
        calls = []
        run = SimpleNamespace(id=uuid4(), attempt_count=1)
        worker = AgentRunWorker(
            SimpleNamespace(session=lambda: nullcontext(None)),
            None,
            None,
            self.storage,
            worker_id="test",
            lease_seconds=1,
            poll_seconds=1,
        )

        async def prepare(evidence, provider, *args):
            calls.append(provider.concurrency_limit)
            started.set()
            try:
                await release.wait()
                return dataset()
            finally:
                cleaned.set()

        async def prototype(*args, **kwargs):
            await started.wait()
            if run.attempt_count < 3:
                raise ProviderUnavailableError("provider_invalid_response")
            release.set()
            await cleaned.wait()
            return self.result

        async def execute(claim):
            self.provider = SimpleNamespace(
                concurrency_limit=2, route_identity=("route",)
            )
            with pending_preparations.set(
                PendingPreparations(
                    start_synthetic=partial(
                        pool.start_synthetic, claim.id, system, correlation
                    )
                )
            ):
                await self.run_pair(self.evidence)

        system, correlation = uuid4(), uuid4()
        async with asyncio.timeout(3), asyncio.TaskGroup() as group:
            pool = ContractWorkers(
                group,
                SpareCapacity(ModelSlots(4), 4),
                worker._database,
                lambda: nullcontext(SimpleNamespace(concurrency_limit=3)),
            )
            with (
                contract_workers.set(pool),
                patch(
                    "core.v1.services.agents.jobs.worker.AgentRunQueue.claim",
                    return_value=run,
                ),
                patch.object(worker, "_run_owned", side_effect=execute),
                patch.object(worker, "_fail", return_value=True) as requeue,
                patch(PREPARE, prepare),
                patch(PROTOTYPE, prototype),
            ):
                for attempt in (1, 2, 3):
                    run.attempt_count = attempt
                    await worker.run_once()
                    if attempt < 3:
                        self.assertFalse(cleaned.is_set())
                        self.assertFalse(pool.synthetic[run.id].task.done())
                self.assertEqual(requeue.await_count, 2)
                self.assertEqual(calls, [1])
                self.assertFalse(pool.synthetic)

    async def test_deferred_fixture_log_reports_the_failed_gate_without_values(self):
        error = ProviderUnavailableError(
            "provider_invalid_response", message="untrusted fixture data"
        )
        error.fixture_diagnostic = {"phase": "case prerequisites", "attempt": 3}
        run_id = uuid4()
        async with asyncio.TaskGroup() as group:
            pool = ContractWorkers(
                group, SpareCapacity(ModelSlots(3), 3), None, lambda: nullcontext(None)
            )
            with self.assertLogs(
                "core.v1.services.agents.runtime.contract_work", "INFO"
            ) as logs:
                task = await pool.start_synthetic(
                    run_id,
                    uuid4(),
                    uuid4(),
                    (),
                    uuid4(),
                    AsyncMock(side_effect=error),
                    capacity=1,
                )
                self.assertIsNone(await task)
            message = logs.output[0]
            self.assertIn(str(run_id), message)
            self.assertIn("provider_invalid_response", message)
            self.assertIn("case prerequisites", message)
            self.assertIn("attempt=3", message)
            self.assertNotIn("untrusted fixture data", message)

    async def test_fixture_handoff_replaces_changed_inputs_and_expires(self):
        drained = []
        entered = asyncio.Queue()

        async def prepare(evidence, provider, *args):
            entered.put_nowait(evidence.source.content)
            try:
                await asyncio.Future()
            finally:
                drained.append(evidence.source.content)

        async def prototype(*args, **kwargs):
            await entered.get()
            raise ProviderUnavailableError("provider_invalid_response")

        run_id = uuid4()
        async with asyncio.timeout(3), asyncio.TaskGroup() as group:
            pool = ContractWorkers(
                group, SpareCapacity(ModelSlots(3), 3), None, lambda: nullcontext(None)
            )
            start = partial(pool.start_synthetic, run_id, uuid4(), uuid4())
            with patch(PREPARE, prepare), patch(PROTOTYPE, prototype):
                for content in ("Approved input", "Updated input"):
                    updated = replace(
                        self.evidence,
                        source=replace(self.evidence.source, content=content),
                    )
                    with (
                        pending_preparations.set(
                            PendingPreparations(start_synthetic=start)
                        ),
                        self.assertRaises(ProviderUnavailableError),
                    ):
                        await self.run_pair(updated)
                    self.assertEqual(
                        drained,
                        ["Approved input"] if content.startswith("Updated") else [],
                    )
                    pool.synthetic[run_id].admission.grace_seconds = (
                        0 if content.startswith("Updated") else 45
                    )
                    await pool.finish_synthetic(run_id, completed=False, retry=True)
        self.assertEqual(drained, ["Approved input", "Updated input"])
        self.assertFalse(pool.synthetic)

    async def test_terminal_cancel_and_provider_limit_stop_private_work(self):
        started, drained = asyncio.Event(), asyncio.Event()

        async def prepare(*args):
            started.set()
            try:
                await asyncio.Future()
            finally:
                await asyncio.sleep(0)
                drained.set()

        async def prototype(*args, **kwargs):
            if self.provider.concurrency_limit > 1:
                await started.wait()
            raise asyncio.CancelledError

        run_id = uuid4()
        async with asyncio.timeout(3), asyncio.TaskGroup() as group:
            pool = ContractWorkers(
                group, SpareCapacity(ModelSlots(3), 3), None, lambda: nullcontext(None)
            )
            start = partial(pool.start_synthetic, run_id, uuid4(), uuid4())
            with (
                patch(PREPARE, prepare),
                patch(PROTOTYPE, prototype),
                pending_preparations.set(PendingPreparations(start_synthetic=start)),
            ):
                for limit in (1, 2):
                    self.provider = SimpleNamespace(concurrency_limit=limit)
                    with self.assertRaises(asyncio.CancelledError):
                        await self.run_pair(self.evidence)
                    self.assertEqual(bool(pool.synthetic), limit > 1)
                    await pool.finish_synthetic(run_id, completed=False, retry=False)
                    self.assertEqual(drained.is_set(), limit > 1)
                    self.assertFalse(pool.synthetic)

    async def test_cancelling_planning_waiter_preserves_deferred_inputs(self):
        worker = PendingPreparations()
        started = asyncio.Event()
        release = asyncio.Event()

        async def prepare(*args):
            started.set()
            await release.wait()
            return dataset()

        async def prototype(*args, **kwargs):
            plan = prototype_plan()
            kwargs["on_inventory"](plan)
            await started.wait()
            await asyncio.sleep(0)
            return _agent_result(
                PrototypeBundle(prompt_version="test", inputs=[], plan=plan), "p"
            )

        with (
            pending_preparations.set(worker),
            patch(PREPARE, prepare),
            patch(OUTCOMES, return_value=object()),
            patch(PROTOTYPE, prototype),
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
        ):
            try:
                await asyncio.wait_for(self.run_pair(self.large_project(74)), 3)
                pending = worker.tasks["prepare_synthetic_data"]
                self.assertFalse(pending.done())
                release.set()
                await worker.drain(completed=True)
                self.assertEqual(pending.result(), dataset())
            finally:
                await worker.drain(completed=False)

    async def test_worker_retains_only_matching_task_audit_after_prototype(self):
        for changed in (False, True):
            with self.subTest(changed=changed):
                await self.check_audit_handoff(changed)

    async def check_audit_handoff(self, changed: bool):
        self.events.clear()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def prepare(*args):
            args[-2].append(_agent_result(task_plan(), "t"))
            entered.set()
            await release.wait()

        async def prototype(*args, **kwargs):
            plan = prototype_plan()
            kwargs["on_inventory"](plan)
            await entered.wait()
            output = PrototypeBundle(
                prompt_version="test",
                inputs=[],
                plan=prototype_plan("Updated") if changed else plan,
            )
            return _agent_result(output, "p")

        worker = PendingPreparations()
        token = pending_preparations.set(worker)
        try:
            async with asyncio.timeout(3):
                with (
                    patch(PREPARE, return_value=dataset()),
                    patch(OUTCOMES, return_value=object()),
                    patch(
                        "core.v1.services.planning.drafting.prepare_planning_tasks",
                        prepare,
                    ),
                    patch(PROTOTYPE, prototype),
                    patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
                    patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "low"),
                ):
                    result = await self.run_pair(self.large_project(33))
            self.assertEqual(result.input_token_count, 24)
            self.assertEqual(result.output_token_count, 16)
            self.assertEqual(len(worker.tasks), int(not changed))
            if not changed:
                pending = worker.tasks["prepare_planning_tasks"]
                self.assertFalse(pending.done())
                count = len(self.events)
                release.set()
                await worker.drain(completed=True)
                self.assertEqual(len(self.events), count)
        finally:
            pending_preparations.reset(token)
            await worker.drain(completed=False)

    async def test_failed_preparation_leaves_prototype_and_normal_retry_available(self):
        async def prototype(*args, **kwargs):
            await asyncio.sleep(0)
            return self.result

        with (
            patch(PREPARE, side_effect=RuntimeError("private content")),
            patch(PROTOTYPE, prototype),
            self.assertLogs("core.v1.services.prototype.generation", "WARNING") as log,
        ):
            self.assertIs(await self.run_pair(self.evidence), self.result)
        self.assertIn("next stage", self.events[-1]["message"])
        self.assertNotIn("private content", str(self.events) + str(log.output))
        self.assertFalse(self.storage.values)

    async def test_feedback_prior_single_slot_and_limited_budgets_stay_serial(self):
        feedback = AIMessage("user", "Check manager permissions before approval.")

        async def prototype(*args, **kwargs):
            await asyncio.sleep(0)
            return self.result

        with (
            patch(PREPARE, new_callable=AsyncMock) as data,
            patch(PROTOTYPE, prototype),
        ):
            await self.run_pair(replace(self.evidence, review_messages=(feedback,)))
            await self.run_pair(
                replace(self.evidence, prior=self.evidence.additional[0])
            )
            for config, key, value in [
                (agent_run_config, "AIAE_PREPARE_SYNTHETIC_DATA", False),
                (agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", 1000),
                (
                    agent_run_config,
                    "AIAE_SMALL_BUDGET_VERSION_IDS",
                    {self.evidence.system_version_id},
                ),
                (gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 1),
            ]:
                with patch.object(config, key, value):
                    await self.run_pair(self.evidence)
        data.assert_not_awaited()
        self.assertFalse(self.events)

    async def test_compatible_structured_sample_skips_writer_but_runs_review(self):
        seed = FixtureSeedDraft.model_validate(dataset().model_dump())
        seed.tables[1].rows = []
        seed.series = [
            FixtureSeries(
                entity_id="ENT-002",
                first=1,
                count=3,
                template=["{integer}", 1, "Boundary-{n}"],
            )
        ]
        sample = replace(
            self.evidence.source,
            artifact_id=uuid4(),
            display_name="sample.json",
            category="data_sample",
            content=label_untrusted_text(seed.model_dump_json()),
        )
        for item, expected in (
            (sample, [ArtifactQualityReview]),
            (
                replace(sample, content=sample.content.replace("ENT-002", "ENT-999")),
                [SyntheticDataset, ArtifactQualityReview],
            ),
            (
                replace(sample, content=sample.content.replace("TC-001", "TC-002")),
                [SyntheticDataset, ArtifactQualityReview],
            ),
        ):
            with self.subTest(expected=expected):
                provider = AsyncMock(
                    wraps=LifecycleProvider([_agent_result(dataset(), "d")])
                )
                output = await draft_dataset(
                    self.evidence, provider, self.storage, (item,), []
                )
                self.assertEqual(
                    [
                        call.args[0].response_schema
                        for call in provider.generate.await_args_list
                    ],
                    expected,
                )
                if item is sample:
                    self.assertEqual(output.tables[1].rows[-1], [3, 1, "Boundary-3"])
                else:
                    self.assertEqual(output, dataset())

    async def test_wrong_reviewed_artifact_type_cannot_be_used_as_fixture_data(self):
        with (
            patch(
                "core.v1.services.delivery_stages.service.reviewed_draft",
                return_value=er_model(),
            ),
            self.assertRaises(ProviderUnavailableError) as failure,
        ):
            await draft_dataset(self.evidence, self.provider, self.storage, (), [])
        self.assertEqual(failure.exception.error_code, "provider_invalid_response")

    async def test_changed_inputs_or_decisions_require_new_generation(self):
        source = self.evidence.source
        cases = (
            self.evidence,
            replace(
                self.evidence, source=replace(source, content="Changed requirement")
            ),
            replace(
                self.evidence,
                decision_messages=(AIMessage("user", "Only the creator can delete."),),
            ),
            replace(
                self.evidence,
                review_messages=(AIMessage("user", "Use a new account."),),
            ),
        )
        for evidence in cases:
            provider = LifecycleProvider([_agent_result(dataset(), "d")])
            usage = []
            await draft_dataset(evidence, provider, self.storage, (), usage)
            self.assertTrue(usage)
            reused = []
            await draft_dataset(evidence, provider, self.storage, (), reused)
            self.assertEqual(reused, [])

    def large_project(self, count=74):
        evidence = build_evidence(
            requirements={"REQ-001": "Only contact leads with confirmed consent."},
            cases={
                f"TC-{i:03}": "REQ-001: Check permission before contact."
                for i in range(1, count + 1)
            },
        )
        return replace(
            evidence,
            additional=tuple(
                item
                for item in evidence.additional
                if item.source.category == "test_case_baseline"
            ),
        )

    def test_unsettled_decisions_and_test_holds_prevent_preparation(self):
        evidence = self.large_project()
        question = "Can managers permanently delete another user's task?"
        requirements = (
            str(evidence.source.content) + "\n## Open questions\n\n- " + question
        )
        open_project = replace(
            evidence, source=replace(evidence.source, content=requirements)
        )
        self.assertEqual(_settled_case_count(open_project), 0)
        for text, answer, expected in [
            (question, "tbd", 0),
            ("Can managers edit a task?", "Yes", 0),
            (question, "No, deletion is restricted to the creator.", 74),
        ]:
            message = AIMessage("user", answer, decision_records=(("1", text, answer),))
            self.assertEqual(
                _settled_case_count(
                    replace(open_project, decision_messages=(message,))
                ),
                expected,
            )
        tests = evidence.additional[0]
        held = replace(
            tests.source,
            content=(
                "## TC-001\n- **Mandatory:** No\n- **Preconditions:**\n"
                "- Blocked until: Confirm permission.\n- **Steps:**\n1. Delete."
            ),
        )
        self.assertEqual(
            _settled_case_count(
                replace(evidence, additional=(replace(tests, source=held),))
            ),
            0,
        )
        mixed = replace(held, content=held.content + "\n## TC-002\nCheck access.")
        self.assertEqual(
            _settled_case_count(
                replace(evidence, additional=(replace(tests, source=mixed),))
            ),
            1,
        )

    async def test_three_independent_branches_then_plan_reuses_reviewed_outcomes(self):
        evidence = self.large_project()
        document = replace(
            evidence.source, category="business_requirements", artifact_id=uuid4()
        )
        documents = (document,)
        plan = task_plan()
        plan.tasks[1].test_ids = [f"TC-{i:03}" for i in range(1, 75)]
        final_review = SubjectReview(
            coverage=[
                dict(evidence=key, status="covered", explanation="Checked")
                for key in ["OBL-001", "OBL-002", *plan.tasks[1].test_ids]
            ],
            findings=[],
            decision_checks=[],
        )
        self.provider = LifecycleProvider(
            [_agent_result(plan, "t"), _agent_result(final_review, "r")]
        )
        data_started, outcomes_done = asyncio.Event(), asyncio.Event()

        async def data(*args):
            data_started.set()
            await outcomes_done.wait()
            args[-1].append(_agent_result(dataset(), "s"))

        async def outcomes(*args):
            await data_started.wait()
            result = await draft_planning_outcomes(*args)
            outcomes_done.set()
            return result

        async def prototype(*args, **kwargs):
            await asyncio.wait_for(outcomes_done.wait(), 3)
            await asyncio.sleep(0)
            return self.result

        with (
            patch(PREPARE, data),
            patch(OUTCOMES, outcomes),
            patch(PROTOTYPE, prototype),
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
        ):
            result = await _draft_in_parallel(
                self.provider, evidence, self.events.append, self.storage, documents
            )
        self.assertEqual(result.input_token_count, 4 * 12)
        self.assertEqual(result.output_token_count, 4 * 8)
        self.assertEqual(
            [r.response_schema for r in self.provider.requests], [PlanningObligations]
        )
        self.assertEqual(self.provider.requests[0].sources, (evidence.source, document))
        self.assertEqual(
            {event["step"] for event in self.events},
            {
                "prepare_synthetic_data",
                "prepare_planning_outcomes",
            },
        )
        self.provider.requests.clear()
        events = []
        final = await draft_implementation_plan(
            self.provider,
            evidence,
            events.append,
            storage=self.storage,
            source_documents=documents,
        )
        schemas = [r.response_schema for r in self.provider.requests]
        self.assertNotIn(PlanningObligations, schemas)
        self.assertIn(TaskPlan, schemas)
        self.assertIn(TestPrerequisites, schemas)
        self.assertIs(schemas[-1], SubjectReview)
        self.assertEqual(len(final.output.test_dependencies), 74)
        self.assertIn(
            "Reused reviewed requirement outcomes", [e["message"] for e in events]
        )

    async def test_only_use_spare_capacity_for_large_settled_projects(self):
        async def prototype(*args, **kwargs):
            await asyncio.sleep(0)
            return self.result

        with (
            patch(PREPARE) as data,
            patch(OUTCOMES) as outcomes,
            patch(PROTOTYPE, prototype),
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
        ):
            with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2):
                await self.run_pair(self.large_project())
            with patch.object(
                agent_run_config, "AIAE_PREPARE_PLANNING_OUTCOMES", False
            ):
                await self.run_pair(self.large_project())
            await self.run_pair(self.large_project(16))
            outcomes.assert_not_awaited()
            self.assertEqual(data.await_count, 3)
            await self.run_pair(self.large_project(33))
            outcomes.assert_awaited_once()

    async def test_mid_size_outcomes_wait_only_for_fixture_sensitive_budget(self):
        project = self.large_project(25)
        baseline = "\n".join(
            f"## REQ-{i:03} · Rule {i}\nCheck the approved outcome."
            for i in range(1, 6)
        )
        project = replace(project, source=replace(project.source, content=baseline))

        async def prototype(*args, **kwargs):
            await asyncio.sleep(0)
            return self.result

        with (
            patch(PREPARE),
            patch(OUTCOMES) as outcomes,
            patch(PROTOTYPE, prototype),
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
        ):
            await self.run_pair(project)
            await self.run_pair(self.large_project(32))
            outcomes.assert_not_awaited()
            with (
                patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "low"),
                patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "medium"),
            ):
                await self.run_pair(project)
            outcomes.assert_awaited_once()

    async def test_spare_capacity_prepares_multi_requirement_outcomes_below_case_limit(
        self,
    ):
        evidence = self.large_project(31)
        source = replace(
            evidence.source,
            content="\n".join(
                f"## REQ-{i:03} · Rule {i}\nVerify the approved outcome."
                for i in range(1, 8)
            ),
        )
        finished = asyncio.Event()

        async def prepare(*args):
            finished.set()

        async def prototype(*args, **kwargs):
            await asyncio.wait_for(finished.wait(), 1)
            return self.result

        with (
            patch(PREPARE),
            patch(OUTCOMES, prepare),
            patch(PROTOTYPE, prototype),
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
        ):
            await self.run_pair(replace(evidence, source=source))

    async def test_new_decision_or_document_invalidates_the_early_outcomes(self):
        evidence = self.large_project()
        provider = LifecycleProvider([_agent_result(task_plan(), "p")])
        doc = replace(
            evidence.source, category="business_requirements", content="Original"
        )
        answer = AIMessage("user", "Only creators can delete.")
        for project, source, expected in [
            (evidence, doc, 2),
            (evidence, doc, 0),
            (replace(evidence, decision_messages=(answer,)), doc, 2),
            (evidence, replace(doc, content="Updated"), 2),
        ]:
            usage = []
            await draft_planning_outcomes(
                project, provider, self.storage, (source,), usage
            )
            self.assertEqual(len(usage), expected)
