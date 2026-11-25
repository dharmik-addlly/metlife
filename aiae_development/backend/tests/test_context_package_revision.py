"""Targeted context repair preserves good statements and real validation gates."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.context.package_revision import (
    PackageRevision,
    StatementEdit,
    apply_revision,
    revise_package,
)
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence


def statement(text):
    return ContextPackageStatementOutput(
        text=text, classification="supported", source_references=["source-id"]
    )


class ContextPackageRevisionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.package = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Rules",
                    statements=[
                        statement("Keep existing rule"),
                        statement("Correct this rule"),
                    ],
                )
            ]
        )

    def test_patch_preserves_unrelated_content_and_does_not_mutate_original(self):
        result = apply_revision(
            self.package,
            PackageRevision(
                edits=[
                    StatementEdit(
                        heading="Rules",
                        old_text="Correct this rule",
                        statement=statement("Fixed rule"),
                    )
                ]
            ),
        )
        self.assertEqual(
            result.sections[0].statements[0], self.package.sections[0].statements[0]
        )
        self.assertEqual(
            self.package.sections[0].statements[1].text, "Correct this rule"
        )
        self.assertEqual(result.sections[0].statements[1].text, "Fixed rule")

    def test_missing_anchor_and_duplicate_append_are_rejected(self):
        for edit in [
            StatementEdit(heading="Rules", old_text="stale", statement=None),
            StatementEdit(
                heading="Invented", old_text=None, statement=statement("New")
            ),
            StatementEdit(
                heading="Rules",
                old_text=None,
                statement=statement("Keep existing rule"),
            ),
        ]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                apply_revision(self.package, PackageRevision(edits=[edit]))

    async def test_rejected_edit_is_retried_and_assembled_package_is_validated(self):
        bad = PackageRevision(
            edits=[StatementEdit(heading="Rules", old_text="stale", statement=None)]
        )
        good = PackageRevision(
            edits=[
                StatementEdit(
                    heading="Rules", old_text=None, statement=statement("Missing rule")
                )
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(bad, "bad"),
            _agent_result(good, "good"),
        ]
        validated = []
        request = replace(
            initial_request(build_evidence()),
            messages=(AIMessage(role="user", text="Approved context"),),
        )
        result = await revise_package(
            provider, request, self.package, "Missing rule", validated.append
        )
        self.assertEqual(len(validated), 1)
        self.assertIs(validated[0].output, result.output)
        self.assertEqual(len(result.output.sections[0].statements), 3)
        followup = provider.generate.call_args_list[1].args[0]
        self.assertIs(followup.response_schema, PackageRevision)
        self.assertIn("uniquely match", followup.messages[-1].text)
