"""Keep Build directory searches within the selected source evidence."""

import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildDiagnosis, ProjectFile
from core.v1.services.build.source_evidence import SourceEvidence
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project


class BuildSourceSearchTests(unittest.IsolatedAsyncioTestCase):
    async def search(self, paths, *, lines=1, files=1):
        candidate = project()
        candidate.files[0].content = "open-review application\n"
        tests = [
            ProjectFile(
                path=f"part-001/test_{i}.py", content="open-review selected\n" * lines
            )
            for i in range(files)
        ]
        selected = {f"verification/{f.path}" for f in tests}
        selected.update({"app.py", "verification/part-001/uv.lock"})
        tests.extend(
            [
                ProjectFile(path="part-001/uv.lock", content="open-review reserved"),
                ProjectFile(path="part-010/extra.py", content="open-review other"),
            ]
        )
        evidence = SourceEvidence(
            candidate, verification=tests, relevant_files=selected
        )
        request = replace(
            initial_request(build_evidence()),
            sources=(),
            response_schema=BuildDiagnosis,
        )
        provider = AsyncMock()

        async def answer(sent):
            result = dict(category="verification", explanation="Checked", evidence="OK")
            if provider.generate.await_count == 1:
                result["source_requests"] = dict(
                    searches=[dict(text="open-review", paths=p) for p in paths]
                )
            return _agent_result(sent.response_schema.model_validate(result), "result")

        provider.generate.side_effect = answer
        validate = AsyncMock()
        await evidence.generate(provider, request, validate, prefer_targeted_read=True)
        validate.assert_awaited_once()
        self.assertEqual(provider.generate.await_count, 2)
        message = provider.generate.call_args.args[0].messages[-1].text
        self.assertNotIn("Complete numbered source", message)
        return json.loads(message.splitlines()[1])

    async def test_prefix_resolves_only_scoped_files_and_deduplicates_exact_paths(self):
        path = "verification/part-001/test_0.py"
        rows = await self.search([["verification/"], [path, "verification/part-001/"]])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["search"]["paths"], [path])
        self.assertEqual(
            rows[0]["matches"],
            [dict(path=path, line=1, text="open-review selected")],
        )

    async def test_bad_or_overwide_prefix_never_becomes_an_unrestricted_search(self):
        rows = await self.search(
            [
                ["verification/../"],
                ["/"],
                ["verification/part-01/"],
                ["verification/", "missing/"],
                ["verification/"],
            ],
            files=81,
        )
        self.assertEqual(len(rows), 5)
        for row in rows:
            self.assertIn("error", row)
            self.assertNotIn("matches", row)

    async def test_bare_directory_matches_only_complete_scoped_path_components(self):
        rows = await self.search(
            [
                ["verification"],
                ["verification/part-001"],
                ["verification/part-010"],
                ["verification/part-00"],
                ["verification//"],
            ]
        )
        self.assertEqual(len(rows), 4)
        self.assertEqual(
            rows[0]["search"]["paths"], ["verification/part-001/test_0.py"]
        )
        for row in rows[1:]:
            self.assertIn("error", row)

    async def test_match_cap_and_explicit_file_behavior_are_preserved(self):
        rows = await self.search(
            [["verification/part-001/"], ["verification/part-010/extra.py"]], lines=10
        )
        self.assertEqual(len(rows[0]["matches"]), 8)
        self.assertTrue(rows[0]["truncated"])
        self.assertEqual(rows[1]["matches"][0]["text"], "open-review other")
