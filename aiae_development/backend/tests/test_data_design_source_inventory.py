"""Field retention and questionnaire qualification for data-source inventory."""

import hashlib
import json
import unittest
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
    CatalogRepair,
    CatalogRevision,
    repair_authorities,
)
from core.v1.services.data_design.evidence import DataDesignEvidence
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    DataSourceInventoryDraft,
    SourceNameRevision,
)
from core.v1.services.data_design.source_inventory import DataDesignSourceInventory
from core.v1.services.data_design.source_reconciliation import (
    SourceNameRepair,
    reconcile_database_references,
)
from core.v1.services.data_design.specs import SOURCES_SPEC
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from utils.v1.enum import ArtifactClassification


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
        duplicate = DataSourceCatalog(sources=[source, source], unresolved_questions=[])
        results = [
            _agent_result(item, "draft") for item in (rejected, duplicate, corrected)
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
        self.assertIn(decision, last[-1].text)
        self.assertIn("source identifier must be unique", last[-1].text)
        self.assertNotIn("old.xlsx", last[-2].text)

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
                            "columns": [{"name": "OPT_IN"}],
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
            candidate = DataSourceCatalog(
                sources=[current, quote], unresolved_questions=[]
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
            self.assertEqual(
                workbook.sample_data, "available" if profiles else "unknown"
            )
            self.assertEqual(review.await_args.args[2], generated.output)
            provider.generate.assert_awaited_once()

        another_database = reference.model_copy(update={"system_name": "another.db"})
        ambiguous = [reference, alias, another_database]
        self.assertEqual(reconcile_database_references(ambiguous), ambiguous)

    async def test_reviews_documents_then_retries_field_losing_merge(self) -> None:
        sources = tuple(
            AISource(
                artifact_id=uuid4(),
                display_name=name,
                category="source_document",
                media_type="text/markdown",
                content=f"# {name}\nFIELD_{index}",
            )
            for index, name in zip(("A", "B"), ("first.md", "second.md"), strict=True)
        )
        context = SourceContext(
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
