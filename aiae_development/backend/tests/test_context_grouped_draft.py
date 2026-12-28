"""Context draft compression must preserve evidence, grants and retry behavior."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock
from uuid import uuid4

from pydantic import ValidationError

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    SourceInventoryItem,
)
from core.v1.services.context.package_draft import (
    PackageDraft,
    StatementGroup,
    generate_draft,
)
from tests.agent_stream_results import _agent_result


class GroupedDraftTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.grant = dict(role="Manager", action="assign", scope="team only")
        self.payload = dict(
            classification="supported",
            source_references=["S2", "S3"],
            facts=["Keep approvals.", "Never duplicate a send."],
            permissions=[self.grant],
        )
        self.draft = PackageDraft(
            sections=[dict(heading="Policy", blocks=[self.payload])],
            source_inventory=[
                SourceInventoryItem(
                    source_reference="S2",
                    kind="need",
                    identifier="条項三",
                    quote="条項三 承認を記録する。",
                )
            ],
        )
        docs = tuple(
            AISource(
                uuid4(),
                str(i),
                "source_document",
                "text/plain",
                "x" * 6500 + "条項三 承認を記録する。",
            )
            for i in range(2)
        )
        self.request = AIRequest(
            "Draft", (), docs, ContextPackageOutput, "model", "version", "low"
        )

    async def test_restores_exact_document_and_answer_for_every_row(self):
        provider = AsyncMock()
        original = _agent_result(self.draft, "grouped")
        provider.generate.return_value = original
        answer_id = str(uuid4())
        result = await generate_draft(provider, self.request, (answer_id,))
        sent = provider.generate.await_args.args[0]
        self.assertIs(sent.response_schema, PackageDraft)
        self.assertIn(answer_id, sent.system_instruction)
        self.assertIsInstance(result.output, ContextPackageOutput)
        item = result.output.source_inventory[0]
        self.assertEqual(
            item.source_reference, str(self.request.sources[1].artifact_id)
        )
        self.assertIn(item.quote, self.request.sources[1].content)
        self.assertEqual(self.draft.source_inventory[0].source_reference, "S2")
        rows = result.output.sections[0].statements
        self.assertEqual(len(rows), 3)
        self.assertEqual([r.text for r in rows[:2]], self.payload["facts"])
        self.assertEqual(rows[2].permission.model_dump(), self.grant)
        for row in rows:
            self.assertEqual(
                row.source_references,
                [str(self.request.sources[1].artifact_id), answer_id],
            )
        self.assertNotEqual(result.response_hash, original.response_hash)
        self.assertEqual(result.input_token_count, original.input_token_count)
        self.assertEqual(
            self.draft.sections[0].blocks[0].source_references, ["S2", "S3"]
        )

    async def test_retry_and_small_draft_keep_the_original_contract(self):
        for request in (
            replace(self.request, recovery=True),
            replace(self.request, sources=self.request.sources[:1]),
            replace(
                self.request,
                sources=tuple(
                    replace(s, content="short") for s in self.request.sources
                ),
            ),
        ):
            provider = AsyncMock()
            await generate_draft(provider, request, ())
            provider.generate.assert_awaited_once_with(request)

    def test_unsupported_grants_and_empty_groups_fail_validation(self):
        for override in (
            {"classification": "open_item"},
            {"source_references": []},
            {"facts": [], "permissions": []},
        ):
            with self.assertRaises(ValidationError):
                StatementGroup.model_validate(self.payload | override)

    def test_unknown_key_cannot_become_a_valid_document(self):
        rows = self.draft.expand({"S2": "first"}).sections[0].statements
        self.assertEqual(rows[0].source_references, ["first", "S3"])
