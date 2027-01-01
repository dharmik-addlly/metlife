"""A compact provider grammar must never weaken application output limits."""

import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
from google.genai import types
from google.genai.errors import ClientError
from pydantic import BaseModel, Field

from config.v1.metiq_config import GeminiConfig
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewCoveragePatch,
    SubjectReview,
)
from tests import test_gemini_provider as provider_fixture
from tests.test_gemini_provider import (
    FakeClient,
    FakeClientFactory,
    FakeResponse,
)
from utils.v1.errors import ProviderUnavailableError


class Bounded(BaseModel):
    values: list[int] = Field(max_length=1)
    name: str = Field(max_length=3)


class GeminiSchemaCompatibilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_large_review_schema_survives_model_and_reasoning_switch(self):
        from unittest.mock import patch

        from config.v1.metiq_config import gemini_config
        from core.v1.services.agents.runtime.review_references import reference_choices

        keys = tuple(f"Rabcdef1234-{i}" for i in range(1, 301))
        with patch.object(gemini_config, "GEMINI_REVIEW_REFERENCE_LIMIT", 256):
            binding = reference_choices(keys, story=False)
        sent = []

        async def respond(request):
            config = json.loads(request.content)["generationConfig"]
            sent.append((request.url.path, config))
            verdict = dict(
                coverage=[
                    dict(
                        evidence="Check",
                        candidate_location="ref",
                        candidate_reference=keys[-1],
                        explanation="Verified.",
                        status="covered",
                    )
                ],
                decision_checks=[],
                findings=[],
            )
            frame = dict(
                candidates=[
                    dict(
                        content=dict(parts=[dict(text=json.dumps(verdict))]),
                        finishReason="STOP",
                    )
                ]
            )
            return httpx.Response(
                200,
                text=f"data: {json.dumps(frame)}\n\n",
                headers={"Content-Type": "text/event-stream"},
            )

        http = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.MockTransport(respond))
        )
        provider = GeminiAIProvider(
            GeminiConfig(
                _env_file=None, GEMINI_ENABLED=True, GOOGLE_CLOUD_PROJECT="test-project"
            ),
            client_factory=FakeClientFactory(
                provider_fixture.offline_vertex_client(http)
            ),
        )
        self.addAsyncCleanup(provider.aclose)
        request = provider_fixture.GeminiProviderTests.request()
        for model, level in (
            ("gemini-3.6-flash", "low"),
            ("gemini-3.5-flash-lite", "medium"),
        ):
            result = await provider.generate(
                replace(
                    request,
                    model=model,
                    thinking_level=level,
                    sources=(),
                    response_schema=ArtifactQualityReview,
                    **binding,
                )
            )
            self.assertEqual(result.output.coverage[0].candidate_reference, keys[-1])
            path, config = sent[-1]
            self.assertIn(model, path)
            thinking = types.ThinkingConfig.model_validate(config["thinkingConfig"])
            self.assertEqual(thinking.thinking_level, level.upper())
            prop = config["responseSchema"]["properties"]["coverage"]["items"][
                "properties"
            ]["candidate_reference"]
            self.assertTrue(prop["nullable"])
            self.assertRegex(keys[-1], prop["pattern"])
            self.assertNotRegex("R0000000000-300", prop["pattern"])
        self.assertEqual(len(sent), 2)

    async def test_sdk_preserves_rules_after_inlining_optional_fields(self):
        from core.v1.services.agents.runtime.schemas import ContextPackageOutput
        from core.v1.services.agents.runtime.structured_response import OutputRule
        from core.v1.services.build.coding_contracts import CodingTurn
        from core.v1.services.prototype.schemas import PrototypeBrowserCheck

        cases = (
            (
                ContextPackageOutput,
                OutputRule.permission_evidence,
                dict(sections=[dict(heading="Scope")]),
            ),
            (CodingTurn, OutputRule.mixed_edits, dict(decision="finish")),
            (
                PrototypeBrowserCheck,
                OutputRule.browser_argument,
                dict(
                    title="Save",
                    steps=[
                        dict(action="click", selector="#save"),
                        dict(action="visible", selector="#saved"),
                    ],
                ),
            ),
        )
        respond = AsyncMock()
        http = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.MockTransport(respond))
        )
        provider = GeminiAIProvider(
            GeminiConfig(
                _env_file=None, GEMINI_ENABLED=True, GOOGLE_CLOUD_PROJECT="test-project"
            ),
            client_factory=FakeClientFactory(
                provider_fixture.offline_vertex_client(http)
            ),
        )
        self.addAsyncCleanup(provider.aclose)
        request = provider_fixture.GeminiProviderTests.request()
        for schema, rule, output in cases:
            frame = {
                "candidates": [
                    {
                        "content": {"parts": [{"text": json.dumps(output)}]},
                        "finishReason": "STOP",
                    }
                ]
            }
            respond.return_value = httpx.Response(
                200,
                text=f"data: {json.dumps(frame)}\n\n",
                headers={"Content-Type": "text/event-stream"},
            )

            with self.subTest(schema=schema):
                result = await provider.generate(
                    replace(request, response_schema=schema, sources=())
                )
                self.assertIsInstance(result.output, schema)
                config = json.loads(respond.await_args.args[0].content)[
                    "generationConfig"
                ]
                wire = types.Schema.model_validate(config["responseSchema"])
                self.assertIn(rule.value, wire.model_dump_json(exclude_none=True))
                if schema is CodingTurn:
                    local = schema.model_json_schema()["properties"]
                    self.assertEqual(
                        wire.properties["handoff"].max_length,
                        local["handoff"]["maxLength"],
                    )
                    self.assertEqual(
                        wire.properties["evidence_reads"].max_items,
                        local["evidence_reads"]["maxItems"],
                    )
        self.assertEqual(respond.await_count, len(cases))

    def test_coding_turn_enforces_small_limits_without_expanding_project_grammar(self):
        from core.v1.services.build.coding_contracts import CodingTurn

        wire = compact_schema(CodingTurn)
        local = CodingTurn.model_json_schema()
        for field, key in (("handoff", "maxLength"), ("evidence_reads", "maxItems")):
            self.assertEqual(
                wire["properties"][field][key], local["properties"][field][key]
            )
        self.assertNotIn(
            "maxLength", wire["$defs"]["ProjectFile"]["properties"]["content"]
        )

    def test_model_feedback_includes_safe_bounds_and_omits_tracking_data(self):
        from core.v1.services.agents.runtime.structured_response import (
            StructuredResponseError,
            parse_response,
        )

        class Draft(BaseModel):
            label: str = Field(min_length=4)
            rows: list[int] = Field(min_length=2)

        with self.assertRaises(StructuredResponseError) as caught:
            parse_response('{"label":"abc","rows":[1]}', Draft)
        error = caught.exception
        self.assertIn("at least 4 characters", error.detail)
        self.assertIn("at least 2 items", error.detail)
        self.assertNotIn("abc", error.detail)
        self.assertNotIn("sha256", error.detail)
        self.assertIn("response_sha256", error.diagnostics)

    def test_cross_field_rules_have_private_actionable_feedback(self):
        from core.v1.services.agents.runtime.structured_response import (
            StructuredResponseError,
            parse_response,
        )
        from core.v1.services.build.coding_contracts import CodingTurn
        from core.v1.services.prototype.schemas import PrototypeBrowserCheck

        for schema, payload, phrase in (
            (
                CodingTurn,
                {"decision": "blocked", "commands": [1], "rationale": "private"},
                "blocked",
            ),
            (
                PrototypeBrowserCheck,
                {
                    "title": "private",
                    "steps": [{"selector": "#s", "action": "click"}] * 2,
                },
                "assert",
            ),
        ):
            with (
                self.subTest(schema=schema),
                self.assertRaises(StructuredResponseError) as caught,
            ):
                parse_response(json.dumps(payload), schema)
            self.assertIn(phrase, caught.exception.detail)
            self.assertNotIn("private", caught.exception.detail)
            self.assertNotIn("the declared schema constraint", caught.exception.detail)

    def test_grammar_keeps_removed_bounds_visible_to_the_model(self):
        class Nested(BaseModel):
            rows: list[Bounded] = Field(max_length=7, description="Ordered rows.")

        wire = compact_schema(Nested)
        self.assertEqual(
            wire["properties"]["rows"]["description"], "Ordered rows. At most 7 items."
        )
        props = wire["$defs"]["Bounded"]["properties"]
        self.assertEqual(props["name"]["description"], "At most 3 characters.")
        self.assertEqual(props["values"]["description"], "At most 1 item.")
        self.assertEqual(
            Nested.model_json_schema()["properties"]["rows"]["description"],
            "Ordered rows.",
        )

    def test_repair_diagnostic_has_actual_bound_without_the_rejected_data(self):
        from core.v1.services.agents.runtime.structured_response import (
            StructuredResponseError,
            parse_response,
        )

        with self.assertRaises(StructuredResponseError) as caught:
            parse_response('{"values":[1,2],"name":"secret"}', Bounded)
        issues = caught.exception.diagnostics["issues"]
        self.assertEqual(
            [i["expected"] for i in issues], ["at most 1 item", "at most 3 characters"]
        )
        self.assertNotIn("secret", caught.exception.detail)

    def test_fixture_review_requires_a_pointer_or_draft_key_in_the_location(self):
        for schema, row in (
            (ArtifactQualityReview, "CoverageCheck"),
            (ReviewCoveragePatch, "CoverageCorrection"),
        ):
            wire = compact_schema(schema, fixture_review=True)
            field = wire["$defs"][row]["properties"]["candidate_location"]
            self.assertRegex("Ra63f3e5e85-4", field["pattern"])
            self.assertRegex("/tables/ENT-001/rows/1/2", field["pattern"])
            self.assertNotRegex("ref", field["pattern"])
            self.assertNotRegex("Ra63f3e5e85-", field["pattern"])
            plain = schema.model_json_schema()["$defs"][row]["properties"]
            self.assertNotIn("pattern", plain["candidate_location"])

    async def test_flow_writer_cites_only_supplied_evidence_per_request(self):
        from core.v1.services.data_design.flow_draft import FlowPart
        from core.v1.services.data_design.schemas import FlowGraph

        models = SimpleNamespace(
            generate_content=AsyncMock(
                return_value=FakeResponse(
                    parsed={
                        "steps": [],
                        "scenario_paths": [],
                        "unresolved_questions": [],
                    }
                )
            )
        )
        provider = GeminiAIProvider(
            GeminiConfig(_env_file=None, GEMINI_ENABLED=True),
            client_factory=FakeClientFactory(FakeClient(models)),
        )
        original = provider_fixture.GeminiProviderTests.request()
        a, b = original.sources
        try:
            for schema, primary, prior in (
                (FlowPart, a, b),
                (FlowPart, b, a),
                (FlowGraph, a, b),
            ):
                if schema is FlowGraph:
                    models.generate_content.return_value = FakeResponse(
                        parsed={
                            "start_step_id": None,
                            "steps": [],
                            "citations": [],
                            "unresolved_questions": [],
                        }
                    )
                await provider.generate(
                    replace(
                        original,
                        response_schema=schema,
                        sources=(
                            primary,
                            replace(primary, display_name="another section"),
                            replace(prior, category="data_flow_design"),
                        ),
                    )
                )
                config = models.generate_content.await_args.kwargs["config"]
                fields = config.response_schema["$defs"]["DataFlowCitation"][
                    "properties"
                ]
                self.assertEqual(
                    fields["artifact_id"]["enum"], [str(primary.artifact_id)]
                )
                self.assertNotIn("enum", fields["locator"])
        finally:
            await provider.aclose()
        plain = compact_schema(FlowPart)["$defs"]["DataFlowCitation"]["properties"]
        self.assertNotIn("enum", plain["artifact_id"])

    def test_revision_grammar_binds_the_actual_plan_or_full_html_per_request(self):
        from hashlib import sha256

        from core.v1.services.agents.runtime.contracts import request_digest
        from core.v1.services.prototype.application_revision import (
            InvalidApplicationRevisionError,
            apply_revision,
            plan_revision_request,
            revision_request,
        )
        from core.v1.services.prototype.schemas import PrototypeApplication
        from tests.prototype_fixture import prototype_plan

        original = provider_fixture.GeminiProviderTests.request()
        plan = prototype_plan()
        app = PrototypeApplication(html="<html><body>" + "案件" * 60 + "</body></html>")
        for request, field, raw in (
            (
                plan_revision_request(original, plan, []),
                "plan_sha256",
                plan.model_dump_json(),
            ),
            (revision_request(original, app, excerpt="案件"), "html_sha256", app.html),
        ):
            digest = sha256(raw.encode()).hexdigest()
            self.assertEqual(request.revision_binding, (field, digest))
            schema = request.response_schema
            wire = compact_schema(schema, revision_binding=request.revision_binding)
            self.assertEqual(wire["properties"][field]["enum"], [digest])
            self.assertNotIn("enum", schema.model_json_schema()["properties"][field])
            plain = replace(request, revision_binding=None)
            self.assertNotEqual(
                request_digest(plain, None), request_digest(request, None)
            )
        stale = revision_request(original, app).response_schema(
            html_sha256="0" * 64, edits=[]
        )
        with self.assertRaises(InvalidApplicationRevisionError):
            apply_revision(app, stale)

    def test_subject_grammar_bound_only_to_this_review(self):
        original = SubjectReview.model_json_schema()
        for ids in (("ARCH-AI-NODE-001", "ARCH-AI-EDGE-002"), ("OBL-001",)):
            wire = compact_schema(SubjectReview, coverage_subject_ids=ids)
            fields = wire["$defs"]["SubjectVerdict"]["properties"]
            self.assertEqual(fields["evidence"]["enum"], list(ids))
            self.assertNotIn("enum", fields["explanation"])
            self.assertNotIn(
                "enum", wire["$defs"]["ReviewFinding"]["properties"]["item_key"]
            )
        self.assertEqual(SubjectReview.model_json_schema(), original)
        self.assertEqual(
            compact_schema(ReviewCoveragePatch, coverage_subject_ids=ids),
            compact_schema(ReviewCoveragePatch),
        )

    def test_candidate_reference_enum_allows_only_offered_refs_or_null(self):
        refs = ("STEP-001/description@abc1234567", "STEP-002/rules/0@def8901234")
        for model in (ArtifactQualityReview, ReviewCoveragePatch):
            wire = compact_schema(model, candidate_reference_ids=refs)
            for row_name in ("CoverageCheck", "CoverageCorrection"):
                if row_name not in wire.get("$defs", {}):
                    continue
                ref_schema = wire["$defs"][row_name]["properties"][
                    "candidate_reference"
                ]
                self.assertEqual(
                    ref_schema["anyOf"],
                    [{"type": "string", "enum": list(refs)}, {"type": "null"}],
                )

    def test_one_html_location_for_reviews_and_corrections_only(self):
        for model in (ArtifactQualityReview, ReviewCoveragePatch):
            wire = compact_schema(model, coverage_location="/html")
            for name, row in wire["$defs"].items():
                if name in {"CoverageCheck", "CoverageCorrection"}:
                    field = row["properties"]["candidate_location"]
                    self.assertEqual(field["enum"], ["/html"])
                elif name == "DecisionCheck":
                    self.assertNotIn("enum", row["properties"]["candidate_location"])
            plain = compact_schema(model) or model.model_json_schema()
            location = plain["$defs"]["CoverageCheck"]["properties"][
                "candidate_location"
            ]
            self.assertNotIn("enum", location)

    def test_schema_keywords_used_as_property_names_or_examples_are_preserved(self):
        class NamedBounds(BaseModel):
            maxLength: str = Field(max_length=3)
            example: dict = Field(default={"maxItems": 2})

        props = compact_schema(NamedBounds)["properties"]
        self.assertIn("maxLength", props)
        self.assertNotIn("maxLength", props["maxLength"])
        self.assertEqual(props["example"]["default"], {"maxItems": 2})

    async def exercise(self, payload):
        models = SimpleNamespace(
            generate_content=AsyncMock(return_value=FakeResponse(parsed=payload))
        )
        provider = GeminiAIProvider(
            GeminiConfig(_env_file=None, GEMINI_ENABLED=True),
            client_factory=FakeClientFactory(FakeClient(models)),
        )
        try:
            result = await provider.generate(
                replace(
                    provider_fixture.GeminiProviderTests.request(),
                    sources=(),
                    response_schema=Bounded,
                )
            )
            self.assertEqual(models.generate_content.await_count, 1)
            schema = models.generate_content.await_args.kwargs["config"].response_schema
            self.assertIsInstance(schema, dict)
            return result
        finally:
            await provider.aclose()

    async def test_complexity_fallback_retains_original_validation(self):
        schema = compact_schema(Bounded)
        self.assertNotIn("maxItems", schema["properties"]["values"])
        self.assertEqual(
            Bounded.model_json_schema()["properties"]["values"]["maxItems"], 1
        )
        result = await self.exercise({"values": [1], "name": "ok"})
        self.assertIsInstance(result.output, Bounded)

    async def test_oversized_values_and_strings_still_fail_closed(self):
        for payload in (
            {"values": [1, 2], "name": "ok"},
            {"values": [1], "name": "too long"},
        ):
            with (
                self.subTest(payload=payload),
                self.assertRaises(ProviderUnavailableError),
            ):
                await self.exercise(payload)

    async def test_unrelated_bad_request_does_not_trigger_a_schema_retry(self):
        models = SimpleNamespace(
            generate_content=AsyncMock(
                side_effect=ClientError(400, {"error": {"message": "Invalid argument"}})
            )
        )
        provider = GeminiAIProvider(
            GeminiConfig(_env_file=None, GEMINI_ENABLED=True),
            client_factory=FakeClientFactory(FakeClient(models)),
        )
        try:
            with self.assertRaises(ProviderUnavailableError):
                await provider.generate(
                    replace(
                        provider_fixture.GeminiProviderTests.request(),
                        sources=(),
                        response_schema=Bounded,
                    )
                )
            self.assertEqual(models.generate_content.await_count, 1)
        finally:
            await provider.aclose()
