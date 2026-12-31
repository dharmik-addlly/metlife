"""Check that an ER draft prepared during flow review stays provisional."""

import asyncio
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.model_work import preparation_scope
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    EvidenceItem,
    design_prompt_sources,
)
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _design_request,
    _DesignInputs,
    _DesignUsage,
)
from core.v1.services.data_design.specs import FLOW_SPEC, MODEL_SPEC
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
    model_result,
)
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class ModelPreparationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.storage = MemoryArtifactStorage()
        self.generated = asyncio.Event()
        self.calls = []
        self.flow = flow_result().output
        self.flow.unresolved_questions = []
        self.required = {"REQ-001"}
        self.evidence = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "flow",
            (
                self.item(
                    "data_source_catalog",
                    data_sources_result().output.model_dump_json(),
                ),
                self.item(
                    "data_mapping_feasibility",
                    mapping_result().output.model_dump_json(),
                ),
                self.item("context_package", "Context"),
                self.item("requirement_baseline", "## REQ-001 · Contact"),
            ),
            None,
            (),
            None,
            output_artifact_id=uuid4(),
        )
        self.request = _design_request(FLOW_SPEC, self.evidence, (), None)
        self.inputs = _DesignInputs(
            self.request,
            FLOW_SPEC,
            self.evidence,
            self.required,
            {f"REQ-001-SC-{i:02}" for i in range(1, 24)},
        )
        self.provider = _DesignUsage(self)
        self.failure = False

    def item(self, kind, content):
        source = AISource(uuid4(), kind, kind, "application/json", content)
        return EvidenceItem(source.artifact_id, uuid4(), "hash", source)

    async def generate(self, request):
        self.calls.append((preparation_scope.get(), request))
        self.generated.set()
        if self.failure:
            raise ProviderUnavailableError("provider_unavailable")
        return model_result()

    async def review(self, *args, **kwargs):
        await asyncio.wait_for(self.generated.wait(), 2)
        return flow_result()

    async def prepare(self, review, *, resumed=False, attempt=0):
        async def schedule(*args, on_spare_slot=None, **kwargs):
            if on_spare_slot:
                on_spare_slot()
            return await review(*args, **kwargs)

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8),
            patch(
                "core.v1.services.data_design.generation.review_flow",
                side_effect=schedule,
            ),
        ):
            await self.inputs.review(
                self.provider,
                self.flow,
                attempt=attempt,
                recovery=attempt > 0,
                repair=None,
                model_repair=None,
                retrying_flow=attempt > 0,
                resumed=resumed,
                validation_error=None,
                progress=None,
                storage=self.storage,
            )

    async def model(self, *, changed=False, decision=False):
        source = AISource(
            self.evidence.output_artifact_id,
            FLOW_SPEC.filename,
            FLOW_SPEC.kind,
            "application/json",
            self.flow.model_dump_json(indent=2),
        )
        if changed:
            source = replace(source, content=source.content + "\n")
        item = EvidenceItem(source.artifact_id, uuid4(), "hash", source)
        inputs = self.evidence.inputs
        evidence = replace(
            self.evidence,
            inputs=(*inputs[:2], item, *inputs[2:]),
            output_artifact_id=None,
            fingerprint="model",
            decision_messages=(AIMessage("user", "New decision"),) if decision else (),
        )
        request = _design_request(MODEL_SPEC, evidence, (), None)
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            new_callable=AsyncMock,
            return_value=model_result(),
        ) as reviewer:
            result, _ = await DataDesignGenerationService._draft(
                self,
                request,
                evidence,
                MODEL_SPEC,
                self.required,
                (),
                None,
                None,
                storage=self.storage,
            )
            reviewer.assert_awaited_once()
            self.review_request = reviewer.await_args.args[1]
        return result

    async def test_draft_reuse_requires_exact_flow_and_decisions(self):
        await self.prepare(self.review)
        self.assertEqual(self.calls[0][0], "prepare_data_model")
        self.assertEqual(self.provider.inputs, model_result().input_token_count)
        result = await self.model()
        self.assertEqual(result.provider, "saved-draft")
        self.assertEqual(len(self.calls), 1)
        await self.model(changed=True)
        await self.model(decision=True)
        self.assertEqual(len(self.calls), 3)

    async def test_er_writer_and_review_pack_the_same_approved_routes(self):
        self.flow.scenario_paths = [
            self.flow.scenario_paths[0].model_copy(
                update={"scenario_id": f"REQ-001-SC-{i:02d}"}
            )
            for i in range(1, 31)
        ]
        raw = self.item("data_flow_design", self.flow.model_dump_json()).source
        (original,) = design_prompt_sources((raw,))
        self.assertIn(
            "columns", json.loads(original.content)["evidence"]["scenario_paths"]
        )
        await self.model()
        for request in (self.calls[0][1], self.review_request):
            (source,) = (s for s in request.sources if s.category == raw.category)
            paths = json.loads(source.content)["evidence"]["scenario_paths"]
            self.assertEqual(paths["routes"], [[1, None, [2]]])
            self.assertEqual(
                paths["scenarios"],
                [[s.scenario_id, 0] for s in self.flow.scenario_paths],
            )
            self.assertEqual(source.artifact_id, self.evidence.output_artifact_id)
            self.assertTrue(request.prompt_version.endswith("-routes-v1"))
            self.assertLess(
                len(source.content.encode()), len(original.content.encode())
            )

    async def test_provider_failure_defers_to_normal_model_stage(self):
        self.failure = True
        await self.prepare(self.review)
        self.failure = False
        await self.model()
        self.assertEqual(len(self.calls), 2)

    async def test_repeated_preparation_reuses_only_a_verified_matching_draft(self):
        async def complete_review(*args, **kwargs):
            await asyncio.sleep(0)
            return flow_result()

        async def prepare():
            await self.prepare(complete_review)

        await prepare()
        await prepare()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual((await self.model()).provider, "saved-draft")
        (key,) = self.storage.values
        entry = json.loads(self.storage.values[key])
        entry["output"]["design_rationale"] += " Changed without updating digest."
        self.storage.values[key] = json.dumps(entry).encode()
        await prepare()
        self.assertEqual(len(self.calls), 2)
        self.flow.steps[0].description += " Additional behavior."
        await prepare()
        self.assertEqual(len(self.calls), 3)

    async def test_corrected_flow_reuses_only_the_accepted_graph(self):
        self.inputs.scenario_ids = {f"REQ-001-SC-{i:02}" for i in range(1, 44)}
        self.flow.scenario_paths = [
            self.flow.scenario_paths[0].model_copy(update={"scenario_id": key})
            for key in sorted(self.inputs.scenario_ids)
        ]

        async def reject(*args, **kwargs):
            await self.review()
            raise ProviderUnavailableError("provider_invalid_response")

        with self.assertRaises(ProviderUnavailableError):
            await self.prepare(reject)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(self.storage.values)
        self.generated.clear()
        self.flow.steps[0].description += " Corrected rule."
        await self.prepare(self.review, attempt=1)
        self.assertEqual((await self.model()).provider, "saved-draft")
        self.assertEqual(len(self.calls), 2)

    async def test_no_preparation_under_budget_or_low_capacity(self):
        async def cached(*args, **kwargs):
            await asyncio.sleep(0)
            return flow_result()

        self.concurrency_limit = 3
        await self.prepare(cached)
        self.concurrency_limit = 8
        with patch(
            "core.v1.services.data_design.generation.agent_run_config.AIAE_AGENT_TOKEN_LIMIT",
            1000,
        ):
            await self.prepare(cached)
        self.assertFalse(self.calls)
        self.assertFalse(self.storage.values)

    async def test_resumed_flow_does_not_dispatch_speculative_er_draft(self):
        async def cached(*_args, **_kwargs):
            await asyncio.sleep(0)
            return flow_result()

        await self.prepare(cached, resumed=True)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.storage.values)

    async def test_flow_failure_cancels_background_generation(self):
        drained = asyncio.Event()

        async def generate(request):
            self.generated.set()
            try:
                await asyncio.Future()
            finally:
                drained.set()

        async def reject(*args, **kwargs):
            await self.review()
            raise ProviderUnavailableError("provider_unavailable")

        with (
            patch.object(self, "generate", generate),
            self.assertRaises(ProviderUnavailableError),
        ):
            await self.prepare(reject)
        self.assertTrue(drained.is_set())
        self.assertFalse(self.storage.values)
