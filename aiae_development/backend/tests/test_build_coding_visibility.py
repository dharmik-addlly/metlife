"""Only source lines delivered to the coding agent can establish a repeat."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from config.v1.build_config import BuildConfig
from core.v1.services.build.coding_agent import (
    CodingStalled,
    _recent_tool_results,
    _remember_delivered_reads,
    _repeated_batch,
    _turn_message,
    code_with_tools,
    history_budget,
)
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    CodingTurn,
    SourceRead,
)
from core.v1.services.build.coding_tools import read_source
from core.v1.services.build.runtime_selection import initial_request
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.native_build_fixture import native_profile
from tests.test_build import project


class CodingVisibilityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.app = project()
        self.app.files[0].content = "# application " + ("x" * 50 + "\n") * 200

    def read(self, start, count):
        return read_source(
            self.app, SourceRead(path="app.py", start_line=start, line_count=count)
        )

    def observation(self, sequence, *pages):
        return CodingObservation(
            sequence=sequence,
            source_sha256="old",
            decision="continue",
            latency_ms=1,
            observations_json=json.dumps({"reads": pages}),
        )

    async def test_cropped_tail_is_new_and_hard_repair_limit_is_unchanged(self):
        actions = [
            CodingTurn(
                decision="continue",
                reads=[SourceRead(path="app.py", start_line=start, line_count=count)],
            )
            for start, count in [(1, 200), (160, 10)]
        ]
        provider = LifecycleProvider(
            [_agent_result(action, "read") for action in actions]
        )
        workspace = AsyncMock()
        config = BuildConfig(_env_file=None, AIAE_BUILD_AGENT_CONTEXT_TOKENS=4096)
        with tempfile.TemporaryDirectory() as directory:
            journal = Path(directory) / "session.json"
            with self.assertRaisesRegex(CodingStalled, "repair budget"):
                await code_with_tools(
                    provider,
                    initial_request(build_evidence()),
                    self.app,
                    native_profile("python"),
                    workspace,
                    config,
                    journal,
                    AsyncMock(),
                    AsyncMock(),
                    lambda *_: None,
                    allowed_tasks={"TASK-001": {"REQ-001"}},
                    protected_paths=frozenset({"prototype.html"}),
                    repair_turn_limit=2,
                )
            saved = json.loads(journal.read_text())["observations"]
        self.assertEqual(len(provider.requests), 2)
        workspace.execute.assert_not_awaited()
        sent = json.loads(provider.requests[1].messages[-1].text)
        visible = sent["recent_tool_results"][-1]["observations"]["reads"][0]
        self.assertLess(visible["next_start_line"], 160)
        original, followup = [json.loads(r["observations_json"]) for r in saved]
        self.assertEqual(original["reads"], [self.read(1, 200)])
        self.assertEqual(followup["reads"], [self.read(160, 10)])
        self.assertNotIn("repeated_inspection", followup)

    def test_followup_uses_the_exact_delivered_boundary_and_file_hash(self):
        session = CodingSession(observations=[self.observation(0, self.read(1, 200))])
        original = session.model_dump_json()
        recent = _recent_tool_results(session, self.app, budget=4096)
        view = recent[0]["observations"]["reads"][0]
        cursor = view["next_start_line"]
        delivered = {}
        _remember_delivered_reads(delivered, recent, 1)

        def repeated(page):
            return _repeated_batch(
                "different_project", {"reads": [page]}, (), session, delivered=delivered
            )

        self.assertTrue(repeated(self.read(cursor - 2, 2)))
        self.assertFalse(repeated(self.read(cursor - 1, 2)))
        self.assertFalse(repeated(self.read(cursor, 10)))
        self.assertFalse(repeated(dict(self.read(1, 1), sha256="f" * 64)))
        self.assertFalse(repeated(dict(self.read(1, 1), path="unrelated.py")))
        self.assertEqual(session.model_dump_json(), original)

    def test_partial_stale_and_deduplicated_markers_never_count_as_full_lines(self):
        for page in (
            dict(self.read(1, 1), partial_line=True),
            {"superseded_read": "app.py"},
            {"same_read_as_sequence": 9, "index": 0},
        ):
            session = CodingSession(observations=[self.observation(0, self.read(1, 1))])
            delivered = {}
            _remember_delivered_reads(
                delivered,
                [
                    dict(
                        sequence=0, source_sha256="old", observations=dict(reads=[page])
                    )
                ],
                1,
            )
            self.assertFalse(
                _repeated_batch(
                    "old",
                    {"reads": [self.read(1, 1)]},
                    (),
                    session,
                    delivered=delivered,
                )
            )

    def test_final_trim_and_history_expiry(self):
        session = CodingSession(
            observations=[
                self.observation(0, self.read(1, 20)),
                self.observation(1, self.read(21, 20)),
            ]
        )
        recent = _recent_tool_results(session, self.app)
        context = {"recent_tool_results": recent}
        self.assertEqual(len(recent), 2)
        _turn_message(context, prefix_bytes=1, target_bytes=1800, show_lines=True)
        delivered = {}
        _remember_delivered_reads(delivered, recent, 2)
        self.assertEqual(set(delivered), {1})
        self.assertFalse(
            _repeated_batch(
                "old", {"reads": [self.read(1, 5)]}, (), session, delivered=delivered
            )
        )
        _remember_delivered_reads(delivered, [], 14)
        self.assertFalse(delivered)
        self.assertEqual(history_budget(32000, 200000, {}), 16384)

    def test_legacy_attempt_preserves_small_repeats_without_assuming_a_full_read(self):
        prior = (self.observation(0, self.read(1, 200)).model_dump(),)
        self.assertTrue(
            _repeated_batch("old", {"reads": [self.read(1, 2)]}, prior, CodingSession())
        )
        self.assertFalse(
            _repeated_batch(
                "old", {"reads": [self.read(180, 2)]}, prior, CodingSession()
            )
        )

    def test_no_repeat_credit_for_superseded_source_on_resume(self):
        session = CodingSession(observations=[self.observation(0, self.read(1, 200))])
        self.app.files[0].content += "# changed elsewhere\n"
        recent = _recent_tool_results(session, self.app, budget=4096)
        self.assertIn("superseded_read", recent[0]["observations"]["reads"][0])
        delivered = {}
        _remember_delivered_reads(delivered, recent, 1)
        self.assertFalse(
            _repeated_batch(
                "new", {"reads": [self.read(1, 2)]}, (), session, delivered=delivered
            )
        )
