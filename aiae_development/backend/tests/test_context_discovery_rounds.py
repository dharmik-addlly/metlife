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
                "AGENTS.md",
                "src/service.ts",
                "package.json",
                "src/domain.ts",
            },
        )
        guidance = next(f for f in evidence["files"] if f["path"] == "AGENTS.md")
        self.assertEqual(guidance["content"], "Follow existing interfaces.\n")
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

    async def test_typescript_matches_rank_and_excerpt_before_explicit_full_read(self):
        component_path = "src/widget.tsx"
        component = (
            "// Widget in a comment\n"
            + "\n".join(f"const padding{index} = {index};" for index in range(60))
            + '\nconst label = "café"; export function Widget() {\n'
            + "  return <div>{label}</div>;\n}\n"
        )
        self.write(component_path, component)
        self.write(
            "src/app.tsx",
            'import { Widget } from "./widget";\n'
            "export function App() { return <Widget />; }\n",
        )
        self.write("docs/example.txt", "Widget in plain text\n")
        self.git("add", ".")
        self.git("commit", "-qm", "tsx syntax context")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        provider = self.scripted_provider(
            [
                {"status": "inspect", "queries": ["Widget"]},
                {"status": "ready", "paths": [component_path]},
                {"status": "ready"},
            ]
        )

        evidence, _ = await prepare_context(
            self.repository, sha, "Update Widget", ["src/service.ts"], "", provider
        )
        calls = provider.generate.call_args_list
        self.assertEqual(len(calls), 3)
        second = json.loads(calls[1].args[0].messages[0].text)["observed_context"]
        matches = second["search"]["matches"]
        self.assertEqual(
            [match.get("syntax", {}).get("kind") for match in matches],
            ["declaration", "import", "reference", None, "text"],
        )
        visible = next(
            file for file in second["files"] if file["path"] == component_path
        )
        self.assertNotIn("content", visible)
        self.assertIn(
            "return <div>{label}</div>;",
            visible["excerpts"][0]["content"],
        )
        self.assertNotIn("padding20", json.dumps(visible))
        third = json.loads(calls[2].args[0].messages[0].text)["observed_context"]
        for context in (third, evidence):
            full = next(
                file for file in context["files"] if file["path"] == component_path
            )
            self.assertEqual(full["content"], component)
            self.assertEqual(full["sha256"], visible["sha256"])

    async def test_partial_typescript_parse_preserves_full_discovery_content(self):
        path = "src/incomplete.ts"
        source = ("// padding\n" * 100) + "export function unfinished() {\n"
        self.write(path, source)
        self.git("add", ".")
        self.git("commit", "-qm", "incomplete typescript")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        provider = self.scripted_provider(
            [{"status": "inspect", "queries": ["unfinished"]}, {"status": "ready"}]
        )
        await prepare_context(
            self.repository,
            sha,
            "Inspect incomplete code",
            ["src/service.ts"],
            "",
            provider,
        )
        observed = json.loads(provider.generate.call_args.args[0].messages[0].text)[
            "observed_context"
        ]
        self.assertTrue(observed["search"]["matches"][0]["syntax"]["partial_parse"])
        self.assertEqual(
            next(file for file in observed["files"] if file["path"] == path)["content"],
            source,
        )
