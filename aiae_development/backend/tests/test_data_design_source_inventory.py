"""Field retention and questionnaire qualification for data-source inventory."""

import asyncio
import hashlib
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AIResult, AISource
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceObjectIdentity,
    SourceUse,
)
from core.v1.services.data_design.catalog_repair import (
    AuthorityRevision,
    CatalogPreflightError,
    CatalogRepair,
    CatalogRevision,
    catalog_draft_request,
    compact_catalog_sources,
    repair_authorities,
    restore_catalog_references,
    validate_catalog_preflight,
)
from core.v1.services.data_design.evidence import DataDesignEvidence
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
)
from core.v1.services.data_design.revisions import SourceCatalogRevision
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    DataSourceInventoryDraft,
    SourceNameRevision,
)
from core.v1.services.data_design.source_inventory import DataDesignSourceInventory
from core.v1.services.data_design.source_reconciliation import (
    CatalogInventoryError,
    SourceNameRepair,
    reconcile_database_references,
    validate_catalog_inventory,
)
from core.v1.services.data_design.specs import SOURCES_SPEC
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


def draft(name: str, field: str) -> DataSourceInventoryDraft:
    return DataSourceInventoryDraft.model_validate(
        {
            "sources": [
                {
                    "source_id": "SRC-001",
                    "name": name,
                    "source_type": "file",
                    "system_name": name,
                    "object_name": None,
                    "direction": "inbound",
                    "owner": None,
                    "existence": "described",
                    "access": "unknown",
                    "sample_data": "unknown",
                    "fields": [
                        {
                            "name": field,
                            "business_meaning": field,
                            "data_type": "unknown",
                            "availability": "described",
                            "source_references": [f"{name} Row 1"],
                        }
                    ],
                    "gaps": [],
                    "source_references": [f"{name} Row 1"],
                }
            ],
            "unresolved_questions": [],
        }
    )


class InventoryProvider:
    def __init__(self) -> None:
        self.requests = []
        self.merge_attempts = 0

    async def generate(self, request):
        self.requests.append(request)
        if request.system_instruction.startswith("Inventory data evidence"):
            name = request.sources[0].display_name
            output = draft(name, "FIELD_A" if name == "first.md" else "FIELD_B")
        else:
            self.merge_attempts += 1
            output = draft("first.md", "FIELD_A")
            if self.merge_attempts > 1:
                output.sources.append(draft("second.md", "FIELD_B").sources[0])
        return AIResult(
            output=output,
            provider="fake",
            model="fake",
            input_token_count=1,
            output_token_count=1,
            latency_ms=1,
            response_hash="f" * 64,
        )


class ChunkInventoryProvider(InventoryProvider):
    async def generate(self, request):
        self.requests.append(request)
        if request.system_instruction.startswith("Inventory data evidence"):
            content = request.sources[0].content
            assert isinstance(content, str)
            fields = [name for name in ("FIELD_A", "FIELD_B") if name in content]
            output = DataSourceInventoryDraft(
                sources=[draft("large.md", name).sources[0] for name in fields],
                unresolved_questions=[],
            )
        else:
            inputs = [json.loads(item.content) for item in request.sources]
            output = DataSourceInventoryDraft.model_validate(
                {
                    "sources": [item for entry in inputs for item in entry["sources"]],
                    "unresolved_questions": [],
                }
            )
        return AIResult(
            output=output,
            provider="fake",
            model="fake",
            input_token_count=1,
            output_token_count=1,
            latency_ms=1,
            response_hash="f" * 64,
        )


class DataDesignSourceInventoryTests(unittest.IsolatedAsyncioTestCase):
    def test_preflight_targets_only_missing_operational_inputs(self):
        baseline = AISource(
            uuid4(),
            "approved.md",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n"
            "## REQ-001 · Access\n"
            "- **Identity Security (specified):** A manager may decide a review "
            "only when separately authorized and assigned. Administrators manage "
            "users, roles and shared test settings.\n"
            "## REQ-002 · Drafts\n"
            "- **Business Rule (specified):** Fill the approved template locally.\n",
        )
        staff = draft("Staff roles", "role").sources[0]
        staff.origin = "application_created"
        staff.fields.extend(draft("settings", "test_mode").sources[0].fields)
        unrelated = draft("Intake", "permission_history").sources[0]
        unrelated.source_id = "SRC-002"
        unrelated.fields.extend(draft("draft", "template").sources[0].fields)
        catalog = DataSourceCatalog(sources=[staff, unrelated], unresolved_questions=[])
        with self.assertRaises(CatalogPreflightError) as raised:
            validate_catalog_preflight(catalog, (baseline,))
        repair = CatalogRepair.from_failure(raised.exception, catalog)
        self.assertEqual(repair.targets, {"SRC-001"})
        self.assertTrue(repair.append)
        self.assertIn("REQ-002", raised.exception.detail)
        self.assertIn("separate authorization", raised.exception.detail)
        self.assertIn("shared test settings", raised.exception.detail)
        staff.fields.pop()
        staff.fields.extend(draft("roles", "review_authorized").sources[0].fields)
        unrelated.gaps = ["Approved template content has not been supplied."]
        validate_catalog_preflight(catalog, (baseline,))
        # Scope comes from approved operational rules, not narrative examples.
        unrelated.gaps.clear()
        examples = replace(
            baseline,
            content=baseline.content.replace(
                "- **Business Rule (specified):**",
                "### Acceptance scenarios\n- **Then:**",
            ),
        )
        validate_catalog_preflight(catalog, (examples,))

    def test_catalog_draft_compacts_only_prompt_copies_and_restores_exact_ids(self):
        citation = f"[policy.md | {uuid4()}]"
        context = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            "".join(f"Decision {index} {citation}\n" for index in range(8)),
        )
        scenario = (
            "### REQ-001-SC-01 · Save\n\n"
            "- **Coverage status:** supported\n"
            "- **Coverage rationale:** Preserve audit history.\n"
            "- **Given:** A record\n- **When:** An update\n- **Then:** Save it.\n\n"
        )
        baseline = AISource(
            uuid4(),
            "scope.md",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n"
            + scenario
            + scenario.replace("SC-01", "SC-02"),
        )
        raw = AISource(
            uuid4(), "source.md", "source_document", "text/plain", "Save it."
        )
        request = AIRequest(
            "Catalog",
            (),
            (context, baseline, raw),
            DataSourceCatalog,
            "test",
            "v1",
            "low",
        )
        sent = catalog_draft_request(request)
        self.assertEqual(compact_catalog_sources(sent.sources), sent.sources)
        self.assertLess(len(sent.sources[0].content), len(context.content))
        self.assertIn(citation, sent.sources[0].content)
        self.assertIn("Decision 7", sent.sources[0].content)
        self.assertIn("REQ-001-SC-02", sent.sources[1].content)
        self.assertIn("Preserve audit history.", sent.sources[1].content)
        self.assertLess(len(sent.sources[1].content), len(baseline.content))
        self.assertEqual(sent.sources[2], raw)
        self.assertEqual(request.messages, ())
        self.assertEqual(request.sources, (context, baseline, raw))
        self.assertEqual(catalog_draft_request(sent), sent)
        for number, source in enumerate(sent.sources, 1):
            self.assertIn(f"@artifact-{number}", sent.messages[-1].text)
            self.assertIn(str(source.artifact_id), sent.messages[-1].text)

        row = draft("events", "event_id").sources[0]
        row.source_references = ["@artifact-1", "scope.md §2"]
        row.fields[0].source_references = ["@artifact-2", "@artifact-3"]
        result = _agent_result(
            DataSourceCatalog(sources=[row], unresolved_questions=[]), "draft"
        )
        restored = restore_catalog_references(result, sent)
        actual = restored.output.sources[0]
        self.assertEqual(
            actual.source_references, [str(context.artifact_id), "scope.md §2"]
        )
        self.assertEqual(
            actual.fields[0].source_references,
            [str(baseline.artifact_id), str(raw.artifact_id)],
        )
        self.assertEqual(row.source_references[0], "@artifact-1")
        self.assertEqual(
            restored.response_hash,
            hashlib.sha256(restored.output.model_dump_json().encode()).hexdigest(),
        )
        self.assertIs(restore_catalog_references(restored, sent), restored)
        with self.assertRaises(DataDesignValidationError):
            restore_catalog_references(
                result, replace(sent, sources=sent.sources[::-1])
            )
        for bad in (
            "@artifact-0",
            "@artifact-4",
            "wrong | @artifact-1",
            "@artifact-1 #field",
        ):
            row.source_references = [bad]
            with self.subTest(bad=bad), self.assertRaises(DataDesignValidationError):
                restore_catalog_references(result, sent)

    def test_literal_citation_labels_in_supplied_evidence_are_never_rebound(self):
        source = AISource(
            uuid4(), "records.md", "source_document", "text/plain", "Use @artifact-1"
        )
        request = AIRequest(
            "Catalog", (), (source,), DataSourceCatalog, "test", "v1", "low"
        )
        self.assertEqual(catalog_draft_request(request), request)
        row = draft("events", "event_id").sources[0]
        row.source_references = ["records.md § @artifact-1"]
        result = _agent_result(
            DataSourceCatalog(sources=[row], unresolved_questions=[]), "draft"
        )
        self.assertIs(restore_catalog_references(result, request), result)

    async def test_authority_uses_original_evidence_and_review_receives_expanded_ids(
        self,
    ):
        quote = "Retain the source event for seven days."
        reference = f"[input.md | {uuid4()}]"
        source = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            f"{quote} {reference}\nSecond decision {reference}\n"
            f"Third decision {reference}",
        )
        request = AIRequest(
            "Catalog", (), (source,), DataSourceCatalog, "test", "v1", "low"
        )
        row = draft("events", "event_id").sources[0]
        row.origin = "application_created"
        row.creation_authority = quote
        row.source_references = ["@artifact-1"]
        row.fields[0].source_references = ["@artifact-1"]
        initial = _agent_result(
            DataSourceCatalog(sources=[row], unresolved_questions=[]), "draft"
        )
        provider = SimpleNamespace(generate=AsyncMock(return_value=initial))
        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "test", (), None, (), None
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            return_value=initial,
        ) as review:
            result, _ = await DataDesignGenerationService._draft(
                provider, request, evidence, SOURCES_SPEC, set(), (), None, None
            )
        provider.generate.assert_awaited_once()
        self.assertNotEqual(
            provider.generate.await_args.args[0].sources, request.sources
        )
        review.assert_awaited_once()
        self.assertEqual(review.await_args.args[1].sources, request.sources)
        self.assertEqual(review.await_args.args[2], result.output)
        self.assertNotIn("@artifact-", result.output.model_dump_json())
        DataDesignRenderer.reference_ids(result.output, request.sources)

    async def test_authority_and_bad_field_ids_share_one_correction_before_review(self):
        quote = "Store every audit event for later retrieval."
        source = AISource(
            uuid4(), "policy.md", "requirement_baseline", "text/plain", quote
        )
        fields = AISource(
            uuid4(), "schema.md", "source_document", "text/plain", "event_id"
        )
        request = AIRequest(
            "Catalog", (), (source, fields), DataSourceCatalog, "test", "v1", "low"
        )
        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "test", (), None, (), None
        )
        row = draft("events", "event_id").sources[0]
        row.origin = "application_created"
        row.creation_authority = "An unsupported paraphrase of the rules."
        row.source_references = [str(uuid4())]
        row.fields[0].source_references = [str(uuid4()), "schema.md §2"]
        catalog = DataSourceCatalog(
            sources=[row], unresolved_questions=["Confirm retention"]
        )
        initial = _agent_result(catalog, "draft")
        patch_data = dict(
            updates=[
                dict(
                    source_id="SRC-001",
                    artifact_id=source.artifact_id,
                    creation_authority=quote,
                )
            ],
            references=[
                dict(number=2, artifact_id=fields.artifact_id),
                dict(number=1, artifact_id=source.artifact_id),
            ],
        )
        revision = _agent_result(
            AuthorityRevision.model_validate(patch_data), "revision"
        )
        provider = SimpleNamespace(generate=AsyncMock(side_effect=[initial, revision]))
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            return_value=initial,
        ) as review:
            result, _ = await DataDesignGenerationService._draft(
                provider, request, evidence, SOURCES_SPEC, set(), (), None, None
            )
        self.assertEqual(provider.generate.await_count, 2)
        review.assert_awaited_once()
        self.assertEqual(review.await_args.args[2], result.output)
        self.assertEqual(result.output.sources[0].creation_authority, quote)
        self.assertEqual(
            result.output.sources[0].source_references, [str(source.artifact_id)]
        )
        self.assertEqual(
            result.output.sources[0].fields[0].source_references,
            [str(fields.artifact_id), "schema.md §2"],
        )
        self.assertEqual(
            result.output.unresolved_questions, catalog.unresolved_questions
        )
        self.assertNotEqual(row.fields[0].source_references[0], str(fields.artifact_id))
        # A partial edit, repeated ordinal or unknown UUID cannot overwrite
        # even the first valid target. The ordinary citation gate stays closed.
        first, second = patch_data["references"]
        for refs in (
            [first],
            [first, first],
            [first, dict(second, artifact_id=uuid4())],
        ):
            bad = AuthorityRevision.model_validate(dict(patch_data, references=refs))
            provider = SimpleNamespace(
                generate=AsyncMock(return_value=_agent_result(bad, "bad"))
            )
            unrepaired = await repair_authorities(
                provider, request, initial, request.sources
            )
            self.assertEqual(unrepaired.output.sources[0].fields, row.fields)
            with self.assertRaises(DataDesignValidationError):
                DataDesignRenderer.reference_ids(unrepaired.output, request.sources)

    def test_prepare_catalog_removes_only_unsubstantiated_field_boundary_noise(self):
        from core.v1.services.data_design.generation import _prepare_catalog
        from tests.test_data_design_lifecycle import data_sources_result

        result = data_sources_result()
        field = result.output.sources[0].fields[0]
        meaning = field.business_meaning
        suffix = '}{"name":""'
        field.business_meaning += suffix
        prepared = _prepare_catalog(result, {"REQ-001"}, [], (), ())
        self.assertEqual(prepared.output.sources[0].fields[0].business_meaning, meaning)
        self.assertEqual(field.business_meaning, meaning + suffix)
        self.assertEqual(
            prepared.response_hash,
            hashlib.sha256(prepared.output.model_dump_json().encode()).hexdigest(),
        )
        evidence = AISource(
            uuid4(), "spec.md", "context_package", "text/markdown", meaning + suffix
        )
        preserved = _prepare_catalog(result, {"REQ-001"}, [], (), (evidence,))
        self.assertEqual(preserved.output.sources[0].fields[0], field)
        for value in [
            suffix,
            meaning + suffix + " is a sample",
            meaning + '{"name":""}',
        ]:
            field.business_meaning = value
            preserved = _prepare_catalog(result, {"REQ-001"}, [], (), ())
            self.assertEqual(preserved.output.sources[0].fields[0], field)

    def test_source_name_patch_cannot_change_other_sources_or_mask_bad_fields(self):
        data = draft("events.xlsx", "event_id").model_dump()
        data["sources"][0]["system_name"] = "a" * 161
        with self.assertRaises(StructuredResponseError) as error:
            parse_response(json.dumps(data), DataSourceCatalog)
        repair = SourceNameRepair.from_failure(error.exception, None)
        self.assertIsNotNone(repair)
        for ids in (["SRC-002"], ["SRC-001", "SRC-001"]):
            revision = SourceNameRevision.model_validate(
                {
                    "updates": [
                        dict(source_id=key, system_name="Unknown", gaps=[])
                        for key in ids
                    ]
                }
            )
            with self.assertRaises(DataDesignValidationError):
                repair.apply(revision)
        data["sources"][0]["fields"][0]["availability"] = "invalid"
        with self.assertRaises(StructuredResponseError) as mixed:
            parse_response(json.dumps(data), DataSourceCatalog)
        self.assertIsNone(SourceNameRepair.from_failure(mixed.exception, None))

    async def test_authority_then_field_patch_without_catalog_regeneration(self):
        quote = "Keep one service event per attempt for reporting."
        proof = AISource(
            uuid4(), "req.md", "requirement_baseline", "text/markdown", quote
        )
        first = draft("Events", "event_id").sources[0]
        first.origin = "application_created"
        first.creation_authority = "No such sentence in the requirements"
        first.source_references = [str(proof.artifact_id)]
        other = draft("sales.xlsx", "order_id").sources[0]
        other.source_id = "SRC-002"
        catalog = DataSourceCatalog(
            sources=[first, other], unresolved_questions=["Confirm access"]
        )
        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "test", (), None, (), None
        )
        request = AIRequest(
            "Prepare catalog", (), (proof,), DataSourceCatalog, "test", "v1", "high"
        )
        calls = []

        async def generate(sent):
            schema = sent.response_schema
            calls.append(schema.__name__)
            if len(calls) == 1:
                return _agent_result(catalog, "initial")
            self.assertNotIn("order_id", str(sent.messages))
            if len(calls) == 2:
                return _agent_result(
                    schema.model_validate(
                        {
                            "updates": [
                                {
                                    "source_id": "SRC-001",
                                    "creation_authority": quote,
                                    "artifact_id": str(proof.artifact_id),
                                }
                            ]
                        }
                    ),
                    "quote",
                )
            updated = first.model_copy(
                update={
                    "creation_authority": quote,
                    "fields": [
                        *first.fields,
                        first.fields[0].model_copy(update={"name": "duration_ms"}),
                    ],
                }
            )
            return _agent_result(
                schema.model_validate({"sources": [updated.model_dump()]}), "field"
            )

        issue = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="REQ-001",
                        candidate_location="sources[source_id=SRC-001].fields",
                        status="missing",
                        explanation="Missing duration",
                    )
                ],
                decision_checks=[],
                findings=[
                    dict(
                        location="sources[source_id=SRC-001].fields",
                        issue="Missing duration",
                        evidence="REQ-001",
                        correction="Add duration",
                        severity="material",
                        confidence="high",
                    )
                ],
            )
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            side_effect=[issue, _agent_result(catalog, "ok")],
        ) as review:
            result, _ = await DataDesignGenerationService._draft(
                SimpleNamespace(generate=generate),
                request,
                evidence,
                SOURCES_SPEC,
                set(),
                (),
                None,
                None,
            )
        self.assertEqual(
            calls, ["DataSourceCatalog", "AuthorityRevision", "CatalogRevision"]
        )
        self.assertEqual(review.await_count, 2)
        self.assertEqual(result.output.sources[1], other)
        self.assertEqual(result.output.sources[0].creation_authority, quote)
        self.assertEqual(result.output.sources[0].fields[-1].name, "duration_ms")
        self.assertEqual(
            result.output.unresolved_questions, catalog.unresolved_questions
        )

    async def test_catalog_patch_cannot_overwrite_unrelated_sources(self):
        source = draft("events.xlsx", "event_id").sources[0]
        other = source.model_copy(update={"source_id": "SRC-002", "name": "sales.xlsx"})
        catalog = DataSourceCatalog(sources=[source, other], unresolved_questions=[])
        issue = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="REQ-001",
                        candidate_location="/sources/0/fields",
                        status="missing",
                        explanation="Missing duration",
                    )
                ],
                decision_checks=[],
                findings=[],
            )
        )
        patch = CatalogRepair.from_failure(issue, catalog)
        self.assertEqual(patch.targets, {"SRC-001"})
        request = AIRequest(
            "Catalog", (), (), DataSourceCatalog, "test", "test", "high"
        )
        for edits in ([source], [source, other], [source, source], [other]):
            provider = SimpleNamespace(
                generate=AsyncMock(
                    return_value=_agent_result(CatalogRevision(sources=edits), "patch")
                )
            )
            with self.assertRaises(DataDesignValidationError):
                await patch.revise(provider, request, "Add duration")
        for location in ("/sources/2", "sources[0].fields (SRC-002)", "unknown"):
            issue.review.coverage[0].candidate_location = location
            self.assertIsNone(CatalogRepair.from_failure(issue, catalog))
        issue.review.coverage[0].candidate_location = "/sources"
        # A missing row and a separate citation defect belong to one patch.
        broken = other.model_copy(update={"source_references": [str(uuid4())]})
        valid = source.model_copy(update={"source_references": ["events.xlsx"]})
        invalid = catalog.model_copy(update={"sources": [valid, broken]})
        combined = CatalogRepair.with_invalid_references(issue, invalid, ())
        self.assertTrue(combined.append)
        self.assertEqual(combined.targets, {"SRC-002"})
        patch = CatalogRepair.from_failure(issue, catalog)
        added = source.model_copy(update={"source_id": "SRC-003", "name": "log.xlsx"})
        provider = SimpleNamespace(
            generate=AsyncMock(
                return_value=_agent_result(CatalogRevision(sources=[added]), "patch")
            )
        )
        result = await patch.revise(provider, request, "Add log")
        self.assertEqual(result.output.sources, [source, other, added])
        self.assertEqual(catalog.sources, [source, other])

    async def test_authority_patch_rejects_a_real_quote_from_the_wrong_artifact(self):
        text = "Save each event for reporting."
        first = AISource(uuid4(), "a", "requirement_baseline", "text/plain", text)
        second = AISource(
            uuid4(), "b", "context_package", "text/plain", "Another passage"
        )
        source = draft("events", "event_id").sources[0]
        source.origin = "application_created"
        source.source_references = [str(first.artifact_id)]
        request = AIRequest(
            "Catalog", (), (first, second), DataSourceCatalog, "test", "test", "high"
        )
        original = _agent_result(
            DataSourceCatalog(sources=[source], unresolved_questions=[]), "initial"
        )
        revision = AuthorityRevision(
            updates=[
                dict(
                    source_id=source.source_id,
                    creation_authority=text,
                    artifact_id=second.artifact_id,
                )
            ]
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(revision, "fix"))
        )
        with self.assertRaises(DataDesignValidationError):
            await repair_authorities(provider, request, original, request.sources)
        self.assertIsNone(source.creation_authority)

    async def test_source_names_repair_without_replacing_catalog(self):
        source = draft("events.xlsx", "event_id").sources[0]
        other = draft("sales.xlsx", "order_id").sources[0]
        other.source_id = "SRC-002"
        catalog = DataSourceCatalog(
            sources=[source, other], unresolved_questions=["Confirm origin"]
        )
        raw = catalog.model_dump()
        raw["sources"][0]["system_name"] = "description " * 20
        with self.assertRaises(StructuredResponseError) as malformed:
            parse_response(json.dumps(raw), DataSourceCatalog)
        blocked = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="events",
                        candidate_location="sources[0].system_name",
                        status="unsupported",
                        explanation="No origin evidence.",
                    )
                ],
                decision_checks=[],
                findings=[
                    dict(
                        location="sources[0].system_name (SRC-001)",
                        issue="System derived from a filename.",
                        evidence="events.xlsx",
                        correction="Record the unknown origin.",
                        severity="material",
                        confidence="high",
                    )
                ],
            )
        )
        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "test", (), None, (), None
        )
        request = AIRequest(
            "Prepare catalog", (), (), DataSourceCatalog, "test", "v1", "low"
        )
        for schema_failure in (True, False):
            with self.subTest(schema_failure=schema_failure):
                calls = []

                async def generate(sent, calls=calls, schema_failure=schema_failure):
                    calls.append(sent.response_schema.__name__)
                    if len(calls) == 1:
                        if schema_failure:
                            raise malformed.exception
                        return _agent_result(catalog, "draft")
                    self.assertEqual(calls[-1], "SourceNameRevision")
                    self.assertNotIn("order_id", str(sent.messages))
                    return _agent_result(
                        sent.response_schema.model_validate(
                            {
                                "updates": [
                                    {
                                        "source_id": "SRC-001",
                                        "system_name": "Unknown",
                                        "gaps": ["Origin unknown"],
                                    }
                                ]
                            }
                        ),
                        "patch",
                    )

                passed = _agent_result(catalog, "pass")
                with (
                    patch(
                        "core.v1.services.data_design.generation.review_artifact",
                        side_effect=[passed] if schema_failure else [blocked, passed],
                    ) as review,
                    patch("core.v1.services.data_design.generation._MAX_ATTEMPTS", 1),
                ):
                    result, _ = await DataDesignGenerationService._draft(
                        SimpleNamespace(generate=generate),
                        request,
                        evidence,
                        SOURCES_SPEC,
                        set(),
                        (),
                        None,
                        None,
                    )
                final = result.output
                self.assertEqual(calls, ["DataSourceCatalog", "SourceNameRevision"])
                self.assertEqual(final.sources[0].system_name, "Unknown")
                self.assertEqual(final.sources[0].fields, source.fields)
                self.assertEqual(final.sources[0].gaps, ["Origin unknown"])
                self.assertEqual(final.sources[1], other)
                self.assertEqual(
                    final.unresolved_questions, catalog.unresolved_questions
                )
                self.assertEqual(review.await_args.args[2], final)
                self.assertIs(
                    review.await_args.args[1].response_schema, DataSourceCatalog
                )

    async def test_later_catalog_repair_retains_previous_decision_conflict(self):
        source = draft("current.xlsx", "event_id").sources[0]
        legacy = draft("old.xlsx", "event_id").sources[0]
        legacy.source_id = "SRC-002"
        rejected = DataSourceCatalog(sources=[source, legacy], unresolved_questions=[])
        corrected = DataSourceCatalog(sources=[source], unresolved_questions=[])
        duplicate = SourceCatalogRevision(sources=[source, source])
        removal = SourceCatalogRevision(remove_source_ids=["SRC-002"])
        results = [
            _agent_result(item, "draft") for item in (rejected, duplicate, removal)
        ]
        provider = SimpleNamespace(generate=AsyncMock(side_effect=results))
        request = AIRequest(
            system_instruction="Catalog approved inputs",
            messages=(),
            sources=(),
            response_schema=DataSourceCatalog,
            model="test",
            prompt_version="test",
            thinking_level="low",
        )
        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "test", (), None, (), None
        )
        decision = "Use current.xlsx only. Ingestion from old.xlsx is excluded."
        error = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="Current file",
                        candidate_location="sources[0]",
                        status="covered",
                        explanation="Current input is present",
                    )
                ],
                decision_checks=[
                    dict(
                        pending_decision=decision,
                        candidate_assertion="old.xlsx",
                        candidate_location="sources[1].name",
                        status="conflict",
                        explanation="The old file is still an input.",
                    )
                ],
                findings=[],
            )
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            side_effect=[error, results[2]],
        ) as review:
            result, _ = await DataDesignGenerationService._draft(
                provider, request, evidence, SOURCES_SPEC, set(), (), None, None
            )
        self.assertEqual(review.await_count, 2)
        self.assertEqual(result.output, corrected)
        last = provider.generate.await_args.args[0].messages
        self.assertIn(decision, last[-2].text)
        self.assertIn("Use each source_id only once", last[-1].text)
        self.assertEqual(
            [
                call.args[0].response_schema
                for call in provider.generate.await_args_list
            ],
            [DataSourceCatalog, SourceCatalogRevision, SourceCatalogRevision],
        )

    async def test_catalog_repairs_verified_evidence_only_on_affected_sources(self):
        primary = draft("first.csv", "CUSTOMER_ID").sources[0]
        primary.fields[0].availability = primary.existence = "verified"
        primary.access = primary.sample_data = "available"
        secondary = draft("second.csv", "CUSTOMER_ID").sources[0]
        stable = draft("third.csv", "TOTAL").sources[0]
        reviewed = [primary, secondary, stable]
        inventory = DataSourceInventoryDraft(sources=reviewed, unresolved_questions=[])
        source = DataDesignSourceInventory._as_source(
            inventory, "source-inventory.json"
        )
        corrected = [
            row.model_copy(update={"source_id": f"SRC-{index:03d}"}, deep=True)
            for index, row in enumerate(reviewed, start=10)
        ]
        broken = DataSourceCatalog(
            sources=corrected, unresolved_questions=[]
        ).model_copy(deep=True)
        broken.sources[0].fields = []
        other = broken.sources[1]
        other.fields[0].availability = other.existence = "verified"
        other.access = other.sample_data = "available"

        results = [
            _agent_result(broken, "draft"),
            _agent_result(CatalogRevision(sources=corrected[:2]), "patch"),
        ]
        provider = SimpleNamespace(generate=AsyncMock(side_effect=results))
        request = AIRequest(
            system_instruction="Catalog source evidence",
            messages=(),
            sources=(source,),
            response_schema=DataSourceCatalog,
            model="test",
            prompt_version="test",
            thinking_level="low",
        )
        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "test", (), None, (), None
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            new_callable=AsyncMock,
            return_value=results[1],
        ) as review:
            generated, _ = await DataDesignGenerationService._draft(
                provider, request, evidence, SOURCES_SPEC, set(), (), source, None
            )
        self.assertEqual(generated.output.sources, corrected)
        review.assert_awaited_once()
        self.assertEqual(review.await_args.args[2], generated.output)
        self.assertEqual(
            [
                call.args[0].response_schema
                for call in provider.generate.await_args_list
            ],
            [DataSourceCatalog, CatalogRevision],
        )
        feedback = provider.generate.await_args.args[0].messages[-1].text
        self.assertIn("SRC-010: restore these verified fields", feedback)
        self.assertIn("SRC-011: these fields lack verified evidence", feedback)
        for status in (
            "existence=verified",
            "access=available",
            "sample_data=available",
        ):
            self.assertIn(f"SRC-011: {status}", feedback)

    def test_inventory_missing_entire_source_requires_broader_repair(self):
        source = draft("payments.csv", "ID").sources[0]
        source.fields[0].availability = "verified"
        other = source.model_copy(update={"system_name": "another system"})
        catalog = DataSourceCatalog(sources=[other], unresolved_questions=[])
        with self.assertRaises(CatalogInventoryError) as failure:
            validate_catalog_inventory(catalog, [source])
        self.assertIsNone(failure.exception.targets)
        self.assertIn("payments.csv", failure.exception.detail)
        self.assertIn('["ID"]', failure.exception.detail)

    def test_missing_sheet_field_cannot_be_covered_by_another_workbook(self):
        first = draft("First.xlsx", "ID").sources[0]
        first.system_name = "CRM"
        first.object_name = "Sheet1"
        first.fields[0].availability = "verified"
        other = first.model_copy(update={"source_id": "SRC-002", "name": "Other.xlsx"})
        catalog = DataSourceCatalog(
            sources=[first.model_copy(update={"fields": []}), other],
            unresolved_questions=[],
        )
        with self.assertRaises(CatalogInventoryError) as failure:
            validate_catalog_inventory(catalog, [first, other])
        self.assertEqual(failure.exception.targets, {"SRC-001"})

    async def test_catalog_resolves_template_alias_and_checks_uploaded_fields(self):
        reference = draft("03_Japan_Email_Template_Reference.docx", "subject").sources[
            0
        ]
        reference = reference.model_copy(
            update={
                "name": "email_templates",
                "source_type": "database",
                "system_name": "metlife_agents.db",
                "object_name": "email_templates",
                "direction": "reference",
            }
        )
        alias = draft("Japan_Email_Copy_Library.docx", "body_html").sources[0]
        alias = alias.model_copy(
            update={
                "source_id": "SRC-002",
                "name": "email_templates",
                "source_type": "database",
                "system_name": "email_templates",
                "object_name": "email_templates",
                "direction": "outbound",
            }
        )
        quote = draft("TYecQuoteMst.xlsx", "OPT_IN").sources[0]
        quote = quote.model_copy(
            update={
                "source_id": "SRC-003",
                "object_name": "sheet1",
                "existence": "verified",
                "access": "available",
                "sample_data": "available",
            }
        )
        quote.fields[0].availability = "verified"
        profile = AISource(
            artifact_id=uuid4(),
            display_name="TYecQuoteMst.xlsx",
            category="tabular_profile",
            media_type="application/json",
            content=json.dumps(
                {
                    "worksheets": [
                        {
                            "worksheet": "sheet1",
                            "data_rows": 12,
                            "columns": [{"name": "OPT_IN"}, {"name": "PROFILE_ONLY"}],
                        }
                    ]
                }
            ),
        )
        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "test", (), None, (), None
        )
        for profiles in ((), (profile,)):
            actual = "verified" if profiles else "described"
            inventory_quote = quote.model_copy(
                update={
                    "existence": actual,
                    "access": "available" if profiles else "unknown",
                    "sample_data": "available" if profiles else "unknown",
                    "fields": [
                        quote.fields[0].model_copy(update={"availability": actual})
                    ],
                }
            )
            # Exercise an older cached inventory and a model draft that drops the alias.
            historical = reference.model_copy(update={"gaps": ["No tie-break defined"]})
            inventory = DataSourceInventoryDraft(
                sources=[historical, alias, inventory_quote], unresolved_questions=[]
            )
            self.assertEqual(
                reconcile_database_references(inventory.sources)[0].gaps,
                historical.gaps,
            )
            source = DataDesignSourceInventory._as_source(
                inventory, "source-inventory.json"
            )
            current = reference.model_copy(update={"gaps": ["Access is unknown"]})
            workbook = quote.model_copy(deep=True)
            workbook.fields.extend(
                quote.fields[0].model_copy(update={"name": name})
                for name in ("PROFILE_ONLY", "UNOBSERVED")
            )
            candidate = DataSourceCatalog(
                sources=[current, workbook], unresolved_questions=[]
            )
            result = _agent_result(candidate, "draft")
            provider = SimpleNamespace(generate=AsyncMock(return_value=result))
            request = AIRequest(
                system_instruction="Catalog Japan sources",
                messages=(),
                sources=(source, *profiles),
                response_schema=DataSourceCatalog,
                model="test",
                prompt_version="test",
                thinking_level="low",
            )
            with patch(
                "core.v1.services.data_design.generation.review_artifact",
                new_callable=AsyncMock,
                return_value=result,
            ) as review:
                generated, _ = await DataDesignGenerationService._draft(
                    provider,
                    request,
                    evidence,
                    SOURCES_SPEC,
                    set(),
                    profiles,
                    source,
                    None,
                )
            table, workbook = generated.output.sources
            self.assertEqual(table.gaps, ["Access is unknown"])
            self.assertEqual(table.system_name, "metlife_agents.db")
            self.assertEqual(table.direction, "reference")
            self.assertEqual(
                table.source_references,
                reference.source_references + alias.source_references,
            )
            self.assertEqual(
                [field.name for field in table.fields], ["subject", "body_html"]
            )
            self.assertEqual(workbook.existence, actual)
            self.assertEqual(workbook.fields[0].availability, actual)
            self.assertEqual(workbook.fields[1].availability, actual)
            self.assertEqual(workbook.fields[2].availability, "described")
            self.assertEqual(
                workbook.sample_data, "available" if profiles else "unknown"
            )
            self.assertEqual(review.await_args.args[2], generated.output)
            provider.generate.assert_awaited_once()

        another_database = reference.model_copy(update={"system_name": "another.db"})
        ambiguous = [reference, alias, another_database]
        self.assertEqual(reconcile_database_references(ambiguous), ambiguous)

    def _documents(self, *names: str) -> SourceContext:
        if not names:
            names = ("first.md", "second.md")
        sources = tuple(
            AISource(
                artifact_id=uuid4(),
                display_name=name,
                category="source_document",
                media_type="text/markdown",
                content=f"# {name}\nFIELD_{'AB'[index % 2]}",
            )
            for index, name in enumerate(names)
        )
        return SourceContext(
            system_version_id=uuid4(),
            state_hash="test",
            selected_artifact_ids=tuple(item.artifact_id for item in sources),
            sources=sources,
            sources_used=tuple(
                SourceUse(item.artifact_id, item.display_name) for item in sources
            ),
            sources_skipped=(),
            classification=ArtifactClassification.INTERNAL,
            object_identities=tuple(
                SourceObjectIdentity(
                    artifact_id=item.artifact_id,
                    object_id=uuid4(),
                    checksum_sha256=hashlib.sha256(item.content.encode()).hexdigest(),
                )
                for item in sources
            ),
        )

    async def test_single_pdf_uses_complete_text_only_when_it_fits(self):
        from config.v1.metiq_config import gemini_config
        from core.v1.services.context.large_source_evidence import LargeSourceEvidence
        from tests.source_pdf_fixture import document, register_document

        provider = AsyncMock()
        storage = MemoryArtifactStorage()
        base = self._documents()
        for data, small in ((register_document(), True), (document(100), False)):
            pdf = replace(
                base.sources[0],
                display_name="source.pdf",
                media_type="application/pdf",
                content=data,
            )
            identity = replace(
                base.object_identities[0],
                checksum_sha256=hashlib.sha256(data).hexdigest(),
            )
            context = replace(
                base,
                sources=(pdf,),
                object_identities=(identity,),
                selected_artifact_ids=(pdf.artifact_id,),
                sources_used=base.sources_used[:1],
            )
            with patch.object(gemini_config, "GEMINI_MAX_PREPARED_SOURCE_BYTES", 25000):
                result = await DataDesignSourceInventory.prepare_single_pdf(
                    context, provider, storage
                )
            if small:
                discovery = replace(
                    context, sources=(replace(pdf, display_name="Responses.pdf"),)
                )
                self.assertIs(
                    await DataDesignSourceInventory.prepare_single_pdf(
                        discovery, provider, storage
                    ),
                    discovery,
                )
                with patch.object(
                    LargeSourceEvidence,
                    "as_text",
                    return_value=replace(
                        pdf, content="Row 1\tPENDING\tNeed to confirm"
                    ),
                ):
                    self.assertIs(
                        await DataDesignSourceInventory.prepare_single_pdf(
                            context, provider, storage
                        ),
                        context,
                    )
                with (
                    patch.object(
                        gemini_config, "GEMINI_MAX_PREPARED_SOURCE_BYTES", 25000
                    ),
                    patch.object(
                        LargeSourceEvidence,
                        "as_text",
                        return_value=replace(pdf, content="é" * 20000),
                    ),
                ):
                    self.assertIs(
                        await DataDesignSourceInventory.prepare_single_pdf(
                            context, provider, storage
                        ),
                        context,
                    )
                expected = await LargeSourceEvidence.as_text(
                    pdf, identity.checksum_sha256, provider, storage
                )
                self.assertEqual(result, replace(context, sources=(expected,)))
                self.assertIn("Page 12", result.sources[0].content)
                self.assertIsInstance(result.sources[0].content, str)
            else:
                self.assertIs(result, context)
            many = replace(base, sources=(pdf, base.sources[1]))
            self.assertIs(
                await DataDesignSourceInventory.prepare_single_pdf(
                    many, provider, storage
                ),
                many,
            )
        provider.generate.assert_not_awaited()

    async def test_ready_pairs_merge_in_order_while_later_documents_run(self):
        from config.v1.metiq_config import gemini_config

        context = self._documents(
            "first.md", "second.md", "third.md", "fourth.md", "last.md"
        )
        provider = ChunkInventoryProvider()
        generate = provider.generate
        second_done = asyncio.Event()
        first_pair = asyncio.Event()
        first_four = asyncio.Event()
        merges = []

        async def stagger(request):
            name = request.sources[0].display_name
            if name == "first.md":
                await second_done.wait()
            elif name == "third.md":
                await first_pair.wait()
            elif name == "last.md":
                await first_four.wait()
            result = await generate(request)
            if name == "second.md":
                second_done.set()
            elif request.sources[0].category == "data_source_inventory":
                merges.append([source.display_name for source in request.sources])
                if name == "inventory-1-1.json":
                    first_pair.set()
                if name == "inventory-2-1.json":
                    first_four.set()
            return result

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
            patch.object(provider, "generate", stagger),
        ):
            async with asyncio.timeout(2):
                inventory = await DataDesignSourceInventory.build(
                    context, provider, MemoryArtifactStorage()
                )
        self.assertEqual(
            merges,
            [
                ["inventory-1-1.json", "inventory-1-2.json"],
                ["inventory-1-3.json", "inventory-1-4.json"],
                ["inventory-2-1.json", "inventory-2-2.json"],
                ["inventory-3-1.json", "inventory-3-2.json"],
            ],
        )
        names = [
            item["fields"][0]["name"]
            for item in json.loads(inventory.content)["sources"]
        ]
        self.assertEqual(names, ["FIELD_A", "FIELD_B", "FIELD_A", "FIELD_B", "FIELD_A"])
        self.assertEqual(len(provider.requests), 9)

    async def test_failed_merge_drains_unfinished_section_before_retry(self):
        from config.v1.metiq_config import gemini_config
        from core.v1.services.context.large_source_evidence import LargeSourceEvidence

        context = self._documents("large.md")
        provider = ChunkInventoryProvider()
        storage = MemoryArtifactStorage()
        generate = provider.generate
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def interrupt(request):
            if request.sources[0].category == "data_source_inventory":
                await started.wait()
                raise ProviderUnavailableError("provider_unavailable")
            if request.sources[0].display_name.endswith("section 3"):
                started.set()
                try:
                    await asyncio.Future()
                finally:
                    stopped.set()
            return await generate(request)

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
            patch.object(gemini_config, "GEMINI_MAX_PREPARED_SOURCE_BYTES", 1),
            patch.object(
                LargeSourceEvidence,
                "_chunks",
                return_value=["FIELD_A", "FIELD_B", "FIELD_A"],
            ),
        ):
            async with asyncio.timeout(2):
                with (
                    patch.object(provider, "generate", interrupt),
                    self.assertRaises(ProviderUnavailableError),
                ):
                    await DataDesignSourceInventory.build(context, provider, storage)
            self.assertTrue(stopped.is_set())
            provider.requests.clear()
            with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 1):
                await DataDesignSourceInventory.build(context, provider, storage)
        self.assertEqual(
            [request.sources[0].display_name for request in provider.requests],
            ["inventory-1-1.json", "large.md, section 3", "inventory-2-1.json"],
        )

    async def test_interrupted_inventory_only_retries_missing_merge(self):
        context = self._documents()
        provider = InventoryProvider()
        storage = MemoryArtifactStorage()
        generate = provider.generate

        async def interrupt_merge(request):
            if request.sources[0].category == "data_source_inventory":
                raise ProviderUnavailableError("provider_unavailable")
            return await generate(request)

        with (
            patch.object(provider, "generate", interrupt_merge),
            self.assertRaises(ProviderUnavailableError),
        ):
            await DataDesignSourceInventory.build(context, provider, storage)
        self.assertEqual(len(provider.requests), 2)
        provider.requests.clear()
        await DataDesignSourceInventory.build(context, provider, storage)
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(provider.merge_attempts, 2)
        self.assertIn("field_b", provider.requests[-1].messages[-1].text)

    async def test_reviews_documents_then_retries_field_losing_merge(self) -> None:
        context = self._documents()
        provider = InventoryProvider()

        storage = MemoryArtifactStorage()
        inventory = await DataDesignSourceInventory.build(context, provider, storage)

        names = {
            field["name"]
            for item in json.loads(inventory.content)["sources"]
            for field in item["fields"]
        }
        self.assertEqual(names, {"FIELD_A", "FIELD_B"})
        self.assertEqual(provider.merge_attempts, 2)
        self.assertIn("field_b", provider.requests[-1].messages[-1].text)
        calls_before = len(provider.requests)
        reused = await DataDesignSourceInventory.build(context, provider, storage)
        self.assertEqual(inventory.content, reused.content)
        self.assertEqual(len(provider.requests), calls_before)

    def test_field_loss_detection_retains_distinct_owners_and_ignores_renumbering(self):
        left, right = draft("inbox", "status"), draft("outbox", "status")
        names = DataDesignSourceInventory.field_names
        self.assertEqual(len(names([left, right]) - names([left])), 1)
        right.sources[0].source_id = "SRC-002"
        right.sources[0].system_name = left.sources[0].system_name
        left.sources[0].object_name = right.sources[0].object_name = "mail"
        self.assertEqual(names([left]), names([right]))
        right.sources[0].direction = "outbound"
        self.assertEqual(len(names([left, right])), 2)
        right.sources[0].direction = "inbound"
        right.sources[0].origin = "application_created"
        self.assertEqual(len(names([left, right])), 2)
        right.sources[0].origin = "existing"
        right.sources[0].source_type = "api"
        self.assertEqual(len(names([left, right])), 2)

    def test_pending_questionnaire_examples_are_not_available_fields(self) -> None:
        source = AISource(
            artifact_id=uuid4(),
            display_name="questions.xlsx",
            category="source_document",
            media_type="text/plain",
            content=(
                "Worksheet: Questions\n"
                "Row 1\tDA-001\tWhich fields?\tExample ID, name\t"
                "Need to confirm fields\tPENDING"
            ),
        )
        candidate = draft("questions.xlsx", "Example ID")
        candidate.sources[0].source_references = ["DA-001"]
        candidate.sources[0].fields[0].source_references = ["DA-001"]
        result = DataDesignSourceInventory._exclude_pending_examples(candidate, source)
        self.assertEqual(result.sources, [])

    async def test_large_document_is_reviewed_in_sections_without_digest(self) -> None:
        content = "FIELD_A\n" + "x" * 160_000 + "\nFIELD_B"
        source = AISource(
            artifact_id=uuid4(),
            display_name="large.md",
            category="source_document",
            media_type="text/markdown",
            content=content,
        )
        context = SourceContext(
            system_version_id=uuid4(),
            state_hash="large",
            selected_artifact_ids=(source.artifact_id,),
            sources=(source,),
            sources_used=(SourceUse(source.artifact_id, source.display_name),),
            sources_skipped=(),
            classification=ArtifactClassification.INTERNAL,
            object_identities=(
                SourceObjectIdentity(
                    artifact_id=source.artifact_id,
                    object_id=uuid4(),
                    checksum_sha256=hashlib.sha256(content.encode()).hexdigest(),
                ),
            ),
        )
        provider = ChunkInventoryProvider()

        inventory = await DataDesignSourceInventory.build(
            context, provider, MemoryArtifactStorage()
        )

        fields = {
            field["name"]
            for item in json.loads(inventory.content)["sources"]
            for field in item["fields"]
        }
        self.assertEqual(fields, {"FIELD_A", "FIELD_B"})
        document_requests = [
            request
            for request in provider.requests
            if request.system_instruction.startswith("Inventory data evidence")
        ]
        self.assertGreater(len(document_requests), 1)
        self.assertTrue(
            all(
                len(request.sources[0].content) <= 45_000
                for request in document_requests
            )
        )
