"""AI follows newly read repository references and can narrow an overflowing search."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from core.v1.services.code_change.context_sync import prepare_context
from tests.repository_fixture import RepositoryFixture


class ContextDiscoveryTests(RepositoryFixture):
    def scripted_provider(self, outputs):
        return SimpleNamespace(
            generate=AsyncMock(
                side_effect=[
                    SimpleNamespace(
                        output=output,
                        model="test-model",
                        latency_ms=1,
                        input_token_count=10,
                        output_token_count=5,
                    )
                    for output in outputs
                ]
            )
        )

    async def test_new_configuration_reference_can_trigger_another_read(self):
        self.write("package.json", '{"exports":"./src/domain.ts"}\n')
        self.write("src/domain.ts", "export const domainPolicy = 42;\n")
        self.git("add", ".")
        self.git("commit", "-qm", "dependency chain")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        provider = self.scripted_provider(
            [
                {"status": "inspect", "paths": ["package.json"]},
                {"status": "inspect", "paths": ["src/domain.ts"]},
                {"status": "ready"},
            ]
        )
        evidence, audit = await prepare_context(
            self.repository,
            sha,
            "Change observed policy",
            ["src/service.ts"],
            "Approved behavior",
            provider,
        )
        calls = provider.generate.call_args_list
        second = json.loads(calls[1].args[0].messages[0].text)
        self.assertIn(
            "./src/domain.ts", json.dumps(second["observed_context"]["files"])
        )
        self.assertEqual(
            {file["path"] for file in evidence["files"]},
            {
                "src/service.ts",
                "package.json",
                "src/domain.ts",
            },
        )
        self.assertEqual(len(audit["selection_calls"]), 3)

    async def test_overflow_feedback_allows_ai_to_choose_a_narrower_query(self):
        self.write("src/service.ts", "export const needle = 'uniqueConstraint';\n")
        for index in range(13):
            self.write(f"references/{index}.txt", "needle\n" * 5)
        self.git("add", ".")
        self.git("commit", "-qm", "dense search")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        provider = self.scripted_provider(
            [
                {"status": "inspect", "queries": ["needle"]},
                {"status": "inspect", "queries": ["uniqueConstraint"]},
                {"status": "ready"},
            ]
        )
        evidence, _ = await prepare_context(
            self.repository,
            sha,
            "Change observed policy",
            ["src/service.ts"],
            "Approved behavior",
            provider,
        )
        second = json.loads(
            provider.generate.call_args_list[1].args[0].messages[0].text
        )
        self.assertIn("narrower", second["retrieval_feedback"])
        self.assertEqual(evidence["queries"], ["uniqueConstraint"])

    async def test_unread_ready_claim_is_read_then_reassessed(self):
        provider = self.scripted_provider(
            [
                {"status": "ready", "paths": ["package.json"]},
                {"status": "ready"},
            ]
        )
        evidence, _ = await prepare_context(
            self.repository,
            self.sha,
            "Change existing behavior",
            ["src/service.ts"],
            "Approved behavior",
            provider,
        )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertIn("package.json", [file["path"] for file in evidence["files"]])
