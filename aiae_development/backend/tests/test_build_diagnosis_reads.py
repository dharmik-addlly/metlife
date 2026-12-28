"""Bound focused diagnosis reads while keeping the fallback and its source exact."""

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.coding_contracts import SourceRead
from core.v1.services.build.diagnosis import DiagnosedRepair
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildDiagnosis, ProjectFile
from core.v1.services.build.source_evidence import SourceEvidence
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project


class BuildDiagnosisReads(unittest.IsolatedAsyncioTestCase):
    def test_smaller_pages_resume_at_the_first_hidden_line(self):
        candidate = project()
        candidate.files[0].content = "return 12345\n" * 120
        evidence = SourceEvidence(candidate)
        page = evidence._read(SourceRead(path="app.py", line_count=100), 40)
        self.assertEqual(page["text"], "1: return 12345\n2: return 12345")
        self.assertEqual(page["next_start_line"], 3)
        self.assertTrue(page["truncated"])
        partial = evidence._read(SourceRead(path="app.py"), 5)
        self.assertTrue(partial["partial_line"])
        self.assertNotIn("next_start_line", partial)

    async def test_scoped_read_has_one_extra_batch_before_full_fallback(self):
        await self._check_final_batch(clipped=False)

    async def test_clipped_batch_keeps_the_combined_size_limit(self):
        await self._check_final_batch(clipped=True)

    async def test_final_diagnosis_closes_reads_on_live_and_replayed_expansion(self):
        candidate = project()
        candidate.files[0].content = (
            "save()\n# evidence in the body\n" + "save()\n" * 10 + "# final marker"
        )
        design = "x" * 12_000 + "first page".ljust(6000) + "second page"
        evidence = SourceEvidence(
            candidate,
            artifacts={"design": design},
            relevant_files={"app.py"},
            verification=[ProjectFile(path="qa.py", content="test()\n# QA detail")],
        )
        request = replace(
            initial_request(build_evidence()),
            system_instruction="Diagnose the failed assertion.",
            response_schema=BuildDiagnosis,
        )
        provider = AsyncMock()
        result = dict(category="application", explanation="Checked", evidence="Failed")
        reads = {
            "reads": [
                dict(path="app.py", start_line=1, line_count=6),
                dict(path="verification/qa.py", start_line=1, line_count=2),
                *(
                    dict(path="app.py", start_line=n, line_count=1)
                    for n in range(7, 13)
                ),
            ]
        }
        pages = {
            "evidence_reads": [
                dict(artifact_id="design", offset=n) for n in (12_000, 18_000)
            ]
        }

        async def generate(sent):
            turn = provider.generate.await_count
            schema = sent.response_schema
            data = result.copy()
            if turn <= 2:
                self.assertIn("source_requests", schema.model_fields)
                self.assertIn("source_requests.evidence_reads", sent.system_instruction)
                data["source_requests"] = reads if turn == 1 else pages
                if turn == 2:
                    self.assertIn("2: # evidence in the body", sent.messages[-1].text)
            else:
                self.assertIs(schema, BuildDiagnosis)
                self.assertNotIn("source_requests", sent.system_instruction)
                self.assertIn("return unknown", sent.system_instruction)
                self.assertIn("Diagnose the failed assertion.", sent.system_instruction)
                text = "\n".join(message.text for message in sent.messages)
                self.assertEqual(text.count("# evidence in the body"), 1)
                self.assertIn("2|# evidence in the body", text)
                self.assertIn("2: # QA detail", text)
                for marker in (
                    "# final marker",
                    "first page",
                    "second page",
                    "1: save()",
                ):
                    self.assertIn(marker, text)
                if turn == 4:
                    # A noncompliant response must never become a final decision.
                    schema = (
                        provider.generate.await_args_list[0].args[0].response_schema
                    )
                    data["source_requests"] = reads
            return _agent_result(schema.model_validate(data), "diagnosis")

        provider.generate.side_effect = generate
        with TemporaryDirectory() as directory:
            cache = Path(directory) / "lookup.json"
            for count in (3, 5):
                validate = AsyncMock()
                output = await evidence.generate(
                    provider,
                    request,
                    validate,
                    prefer_targeted_read=True,
                    lookup_cache=cache,
                )
                validate.assert_awaited_once()
                self.assertEqual(output.model_dump(), {**result, "affected_paths": []})
                self.assertEqual(provider.generate.await_count, count)
        self.assertTrue(provider.generate.await_args.args[0].recovery)

    async def test_combined_diagnosis_reopens_reads_only_on_scoped_replacement(self):
        evidence = SourceEvidence(project(), inline_budget=20_000)
        request = replace(
            initial_request(build_evidence()),
            messages=(AIMessage(role="user", text=evidence.initial_context(())),),
            response_schema=DiagnosedRepair,
        )
        provider = AsyncMock()
        validate = AsyncMock(side_effect=[ValueError("Replace scope"), None])

        async def generate(sent):
            turn = provider.generate.await_count
            schema = sent.response_schema
            data = dict(
                category="application", explanation="Checked", evidence="Failed"
            )
            if turn in (1, 3):
                self.assertIn("source_requests", schema.model_fields)
                self.assertEqual(sent.messages, request.messages)
                data["source_requests"] = {"reads": [{"path": "app.py"}]}
            else:
                self.assertIs(schema, DiagnosedRepair)
                self.assertIn("repair", schema.model_fields)
                self.assertIn("start(", sent.messages[-1].text)
            return _agent_result(schema.model_validate(data), "diagnosis")

        provider.generate.side_effect = generate
        await evidence.generate(
            provider, request, validate, retry_request=lambda _: request
        )
        self.assertEqual(provider.generate.await_count, 4)
        self.assertEqual(validate.await_count, 2)

    async def _check_final_batch(self, *, clipped):
        candidate = project()
        lines = ["# application logic"] * 8000
        if clipped:
            lines[449] += "x" * 16_000
        candidate.files[0].content = "\n".join([*lines, "# final marker"])
        evidence = SourceEvidence(
            candidate,
            relevant_files={"app.py"},
            verification=[ProjectFile(path="qa.py", content="assert saved_state")],
        )
        request = replace(
            initial_request(build_evidence()),
            sources=(),
            system_instruction="Diagnose the failed assertion.",
            messages=(AIMessage(role="user", text="x" * 99_000),),
            response_schema=BuildDiagnosis,
        )
        provider = AsyncMock()

        async def generate(invocation):
            turn = provider.generate.await_count
            text = invocation.messages[-1].text
            result = {
                "category": "application",
                "explanation": "The update did not persist.",
                "affected_paths": ["app.py"],
                "evidence": "Expected saved state",
            }
            if turn < 3:
                result["source_requests"] = {
                    "reads": [
                        dict(path="app.py", start_line=turn * 100 + n, line_count=1)
                        for n in range(5)
                    ]
                }
            elif turn == 3:
                # The current prompt fits half the snapshot. The batch pushes
                # it beyond that boundary only if its first delivery is counted.
                result["source_requests"] = {
                    "reads": [
                        dict(path="app.py", start_line=n, line_count=180)
                        for n in (400, 600, 800, 1000)
                    ]
                }
            elif turn == 4 and clipped:
                self.assertIs(invocation.response_schema, BuildDiagnosis)
                self.assertIn("# final marker", text)
            elif turn == 4:
                self.assertIn("1179: # application logic", text)
                self.assertNotIn("# final marker", text)
                result["source_requests"] = {"reads": [{"path": "verification/qa.py"}]}
            else:
                self.assertIs(invocation.response_schema, BuildDiagnosis)
                self.assertIn("# final marker", text)
                self.assertIn("assert saved_state", text)
            return _agent_result(
                invocation.response_schema.model_validate(result), "diagnosis"
            )

        provider.generate.side_effect = generate
        validate = AsyncMock()
        await evidence.generate(provider, request, validate, prefer_targeted_read=True)
        self.assertEqual(provider.generate.await_count, 4 if clipped else 5)
        validate.assert_awaited_once()
