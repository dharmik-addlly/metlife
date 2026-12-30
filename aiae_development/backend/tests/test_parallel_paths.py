"""Check fan-out, interruption, and transaction boundaries on synthetic work."""

import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from core.v1.services.build import formatting
from core.v1.services.build.runtime_seeds import RuntimeSeeds
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.verification_strength import (
    VerificationChallenges,
    assess_verification,
)
from core.v1.services.lifecycle.execution_service import ExecutionService
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.native_build_fixture import native_profile, native_project
from tests.test_build import project, verification
from tests.test_build_resilience import probe


class ParallelPathTests(unittest.IsolatedAsyncioTestCase):
    async def test_parallel_controls_order_and_resume(self):
        statuses = ["400", "404", "500"]
        plan = VerificationChallenges(
            experiments=[
                dict(
                    title=code,
                    expected_test_ids=["TC-001"],
                    edits=[
                        dict(path="app.py", old_text="200 OK", new_text=code + " OK")
                    ],
                )
                for code in statuses
            ]
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(plan, "design"))
        )
        active = peak = 0
        visited = []

        async def check(value, suite, root, index, **kwargs):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            visited.append(root)
            try:
                await asyncio.sleep(0.02 if root.name == "probe-0" else 0)
                self.assertTrue(kwargs["negative_control"])
                return probe(passed=False, names=["test_home"])
            finally:
                active -= 1

        runner = SimpleNamespace(
            check=check, settings=SimpleNamespace(AIAE_BUILD_PARALLEL_PROBES=2)
        )
        with TemporaryDirectory() as tmp:
            args = (
                provider,
                initial_request(build_evidence()),
                project(),
                verification(),
                runner,
                Path(tmp),
                3,
            )
            first = await assess_verification(*args)
            self.assertEqual(peak, 2)
            self.assertEqual([r.title for r in first], statuses)
            self.assertTrue(all(r.detected for r in first))
            self.assertEqual(await assess_verification(*args), first)
            self.assertEqual(len(set(visited)), 3)
            self.assertEqual(len(visited), 3)
            provider.generate.assert_awaited_once()

    async def test_admit_wave_commits_once_or_rolls_back_every_sibling(self):
        session = SimpleNamespace(
            info={}, add_all=Mock(), commit=AsyncMock(), rollback=AsyncMock()
        )
        keys = ["TASK-002", "TASK-003"]
        common = dict(
            system_id=uuid4(),
            system_version_id=uuid4(),
            run_type="task_build_candidate",
            agent_key="build_agent",
            input_hash="a" * 64,
            thread_id=str(uuid4()),
            model_name="fixture",
            prompt_version="benchmark",
            correlation_id=uuid4(),
        )
        handles = await ExecutionService.start_tasks(session, task_ids=keys, **common)
        self.assertEqual(list(handles), keys)
        session.commit.assert_awaited_once()
        rows = session.add_all.call_args.args[0]
        self.assertEqual(
            [(row.step_key, row.source_selection_text, row.id) for row in rows],
            [(key, key, handles[key].id) for key in keys],
        )
        session.commit.side_effect = RuntimeError("write failed")
        with self.assertRaises(RuntimeError):
            await ExecutionService.start_tasks(session, task_ids=keys, **common)
        session.rollback.assert_awaited_once()
        with self.assertRaises(ValueError):
            await ExecutionService.start_tasks(session, task_ids=keys * 2, **common)
        self.assertEqual(session.commit.await_count, 2)

    async def test_formatter_warm_hit_does_not_rewrite_cached_output(self):
        source = native_project("python")
        profile = native_profile("python")
        profile.formatter_entrypoint = "/format.py"
        payload = RuntimeSeeds(files=source.files).model_dump_json().encode()
        process = SimpleNamespace(
            returncode=0, communicate=AsyncMock(return_value=(payload, b""))
        )
        with (
            TemporaryDirectory() as tmp,
            patch(
                "asyncio.create_subprocess_exec", AsyncMock(return_value=process)
            ) as launch,
            patch.object(formatting, "remove_container", AsyncMock()),
        ):
            await formatting.format_project(source, profile, "one", Path(tmp))
            with patch.object(formatting, "save_snapshot") as save:
                actual = await formatting.format_project(
                    source, profile, "one", Path(tmp)
                )
                self.assertEqual(actual, source)
                save.assert_not_called()
            launch.assert_awaited_once()

    async def test_handover_parallel_reads_verify_each_binary_and_keep_order(self):
        import hashlib

        from core.v1.services.build import handover_sources
        from utils.v1.errors import ConflictError

        reads = []
        active = peak = 0

        class Storage:
            async def stream(self, key):
                nonlocal active, peak
                active += 1
                peak = max(active, peak)
                try:
                    reads.append(key)
                    await asyncio.sleep(0.01 if key == 0 else 0)
                    yield bytes([key, 255])
                finally:
                    active -= 1

        refs = [
            (
                str(i),
                SimpleNamespace(
                    object_key=i,
                    size_bytes=2,
                    checksum_sha256=hashlib.sha256(bytes([i, 255])).hexdigest(),
                ),
            )
            for i in range(7)
        ]
        storage = Storage()
        result = await handover_sources.read_source_documents(storage, refs)
        self.assertEqual(result, [(str(i), bytes([i, 255]), False) for i in range(7)])
        self.assertEqual((len(reads), peak), (7, 4))
        refs[1][1].checksum_sha256 = "bad"
        with self.assertRaises(ConflictError):
            await handover_sources.read_source_documents(storage, refs)
        self.assertEqual(active, 0)

    async def test_checkpoint_serializes_once_and_retains_two_independent_copies(self):
        from core.v1.services.build.checkpoint import BuildCheckpoint, save_snapshot

        state = BuildCheckpoint(workspace_key="f" * 32)
        with TemporaryDirectory() as tmp:
            first = Path(tmp) / "workspace.json"
            resume = Path(tmp) / "resume.json"
            with patch.object(
                BuildCheckpoint, "model_dump_json", wraps=state.model_dump_json
            ) as dump:
                save_snapshot(first, state, mirror=resume)
                dump.assert_called_once_with()
            self.assertEqual(first.read_bytes(), resume.read_bytes())
            first.write_bytes(b"invalid")
            self.assertEqual(
                BuildCheckpoint.model_validate_json(resume.read_bytes()), state
            )
