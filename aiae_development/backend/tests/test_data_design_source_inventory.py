"""Field retention and questionnaire qualification for data-source inventory."""

import hashlib
import json
import unittest
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIResult, AISource
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceObjectIdentity,
    SourceUse,
)
from core.v1.services.data_design.schemas import DataSourceInventoryDraft
from core.v1.services.data_design.source_inventory import DataDesignSourceInventory
from tests.agent_stream_fakes import MemoryArtifactStorage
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
