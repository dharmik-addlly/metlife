"""Unit tests for token budgeting, append-only Build history, and cache backoff."""

import unittest
from collections import OrderedDict
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from pydantic import BaseModel

from core.v1.integrations.gemini.prompt_cache import GeminiPromptCache
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AISource,
    request_metrics,
)
from core.v1.services.build.turn_history import (
    AppendOnlyTurnHistory,
    summarize_assistant_turn,
)
from core.v1.services.context.prompt_budget import (
    TokenBudget,
    compact_messages_to_budget,
    estimate_tokens,
    fit_request_budget,
    measure_request_tokens,
)
from utils.v1.errors import ProviderUnavailableError


class _DummyOutput(BaseModel):
    ok: bool = True


class TokenArchitectureTests(unittest.IsolatedAsyncioTestCase):
    def test_token_budget_measures_components_and_compacts_non_authoritative(self):
        auth = AIMessage(
            role="user",
            text="Formal decision: enable MFA.",
            decision_records=(("msg-1", "Require MFA?", "Yes"),),
        )
        dup_note = AIMessage(role="user", text="FYI note " * 40)
        long_old = AIMessage(role="assistant", text="Old log " * 200)
        latest = AIMessage(role="user", text="Current request.")
        compacted = compact_messages_to_budget(
            [auth, dup_note, long_old, dup_note, latest],
            max_bytes=450,
        )
        texts = [m.text for m in compacted]
        self.assertIn(auth.text, texts)
        self.assertIn(latest.text, texts)
        self.assertLessEqual(sum(len(t.encode("utf-8")) for t in texts), 450)

        req = AIRequest(
            system_instruction="System instructions.",
            messages=(auth, long_old, latest),
            sources=(
                AISource(
                    artifact_id=uuid4(),
                    display_name="build.json",
                    category="saved_build_candidate",
                    media_type="application/json",
                    content="x" * 6000,
                    cacheable=False,
                ),
            ),
            response_schema=_DummyOutput,
            model="gemini-test",
            prompt_version="v1",
            thinking_level="low",
        )
        measured = measure_request_tokens(req)
        self.assertGreater(measured["total_tokens"], 1000)
        self.assertEqual(
            estimate_tokens(320, bytes_per_token=3.2),
            100,
        )
        fitted = fit_request_budget(
            req,
            TokenBudget(
                max_input_tokens=1500,
                output_reserve_tokens=200,
                reasoning_reserve_tokens=100,
                bytes_per_token=3.2,
            ),
        )
        self.assertLess(
            measure_request_tokens(fitted)["total_bytes"],
            measured["total_bytes"],
        )
        self.assertIn("Formal decision: enable MFA.", [m.text for m in fitted.messages])

        with self.assertRaises(ProviderUnavailableError):
            fit_request_budget(
                req,
                TokenBudget(max_input_tokens=120, output_reserve_tokens=100),
            )

    def test_append_only_turn_history_preserves_prefix_signatures_and_compacts(self):
        prefix = (AIMessage(role="user", text="Frozen task brief."),)
        history = AppendOnlyTurnHistory(prefix_messages=prefix, keep_recent=2)
        sig = ((None, b"opaque-sig-1"),)
        for idx in range(6):
            history.append(
                sequence=idx,
                assistant_text=summarize_assistant_turn(
                    "continue",
                    f"step {idx}",
                    commands=[idx] if idx % 2 == 0 else [],
                    edited=(idx == 1),
                ),
                observation_text="obs " * 250,
                reasoning_parts=sig if idx == 5 else (),
                edited_paths=("app.py",) if idx == 1 else (),
                passed_commands=(idx,) if idx in {0, 2} else (),
                failing_commands=(idx,) if idx == 4 else (),
            )
        compacted = history.maybe_compact(
            fixed_bytes=200,
            context_tokens=1200,
            output_reserve_tokens=200,
            pending_user_bytes=100,
        )
        self.assertTrue(compacted)
        metrics = history.metrics()
        self.assertEqual(metrics["build_history_mode"], "append_only")
        self.assertGreater(metrics["build_compacted_turns"], 0)
        self.assertEqual(metrics["build_live_turns"], 2)
        self.assertEqual(metrics["build_reasoning_parts_count"], 1)

        rendered = history.render_messages(AIMessage(role="user", text="Live delta"))
        self.assertEqual(rendered[0], prefix[0])
        self.assertIn("[compacted ", rendered[1].text)
        self.assertIn("edited=app.py", rendered[1].text)
        self.assertIn("passed_checks=0,2", rendered[1].text)
        self.assertEqual(rendered[-1].text, "Live delta")
        self.assertEqual(rendered[-3].reasoning_parts, sig)

    async def test_prompt_cache_backs_off_unsupported_model_and_reports_fallback(self):
        cache = GeminiPromptCache()
        handles: OrderedDict[str, tuple[str, datetime]] = OrderedDict()
        cache.bind(handles, "worker-scope")

        class _UnsupportedError(Exception):
            code = 400
            message = "This model does not support explicit context caching."

        create = AsyncMock(side_effect=_UnsupportedError())
        client = SimpleNamespace(
            aio=SimpleNamespace(caches=SimpleNamespace(create=create))
        )
        req = AIRequest(
            system_instruction="Sys",
            messages=(AIMessage(role="user", text="Hi"),),
            sources=(
                AISource(
                    artifact_id=uuid4(),
                    display_name="doc.md",
                    category="source_document",
                    media_type="text/markdown",
                    content="Evidence text",
                ),
            ),
            response_schema=_DummyOutput,
            model="gemini-4-hydrogen",
            prompt_version="v1",
            thinking_level="low",
            cache_eager=True,
        )
        metrics: dict[str, int | str | bool] = {}
        token = request_metrics.set(metrics)
        try:
            first = await cache.get(client, req, lambda s: s)
            second = await cache.get(client, req, lambda s: s)
        finally:
            request_metrics.reset(token)
        self.assertEqual(first, (None, 1))
        self.assertEqual(second, (None, 0))
        self.assertEqual(create.await_count, 1)
        self.assertEqual(metrics["cache_status"], "unsupported_model")
        self.assertEqual(metrics["cache_fallback"], "implicit_prefix")
        cap_key = cache._capability_key("gemini-4-hydrogen")
        self.assertGreater(
            handles[cap_key][1],
            datetime.now(UTC) + timedelta(hours=5),
        )

    async def test_feature_patch_sides_share_explicit_cache_key(self):
        class FeaturePatch(BaseModel):
            ok: bool = True

        cache = GeminiPromptCache()
        handles: OrderedDict[str, tuple[str, datetime]] = OrderedDict()
        cache.bind(handles, "shared-feature-scope")
        create = AsyncMock(return_value=SimpleNamespace(name="caches/shared-1"))
        client = SimpleNamespace(
            aio=SimpleNamespace(caches=SimpleNamespace(create=create))
        )
        shared_source = AISource(
            artifact_id=uuid4(),
            display_name="plan.json",
            category="implementation_plan",
            media_type="application/json",
            content="Shared plan bytes",
        )
        base = AIRequest(
            system_instruction="Sys",
            messages=(AIMessage(role="user", text="Base"),),
            sources=(shared_source,),
            response_schema=FeaturePatch,
            model="gemini-3.6-flash",
            prompt_version="build-v1",
            thinking_level="medium",
        )
        fe = replace(base, prompt_version="build-v1-frontend")
        be = replace(base, prompt_version="build-v1-backend")
        await cache.get(client, fe, lambda s: s)
        hit = await cache.get(client, be, lambda s: s)
        self.assertEqual(hit, ("caches/shared-1", 1))
        self.assertEqual(create.await_count, 1)
