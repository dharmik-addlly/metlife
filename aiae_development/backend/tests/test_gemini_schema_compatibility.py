"""A compact provider grammar must never weaken application output limits."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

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
