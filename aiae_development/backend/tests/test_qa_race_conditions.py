"""Focused regression tests for QA tracker race-condition and guard fixes."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.schemas import StageChangeOutput
from core.v1.services.context.chat_changes import may_request_change
from core.v1.services.lifecycle.artifact_decision_service import (
    queue_build_after_repository_connection,
)
from utils.v1.enum import LifecycleStage


class QARaceConditionAndGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_retry_pending_build_locks_version_before_checking_runs(self):
        system_id = uuid4()
        version_id = uuid4()
        workspace_id = uuid4()
        fake_system = SimpleNamespace(
            id=system_id,
            working_version_id=version_id,
            current_stage=LifecycleStage.BUILD,
        )
        fake_principal = SimpleNamespace(
            user_id=uuid4(),
            workspace_id=workspace_id,
        )

        session = AsyncMock()
        session.get.return_value = fake_system
        # Simulate another worker already having queued start_build under the lock.
        session.scalar.side_effect = [fake_system, uuid4()]
        with (
            patch(
                "core.v1.services.lifecycle.artifact_decision_service."
                "SystemVersionLockService.lock_exact",
                new_callable=AsyncMock,
            ) as lock_mock,
            patch(
                "core.v1.services.lifecycle.artifact_decision_service._queue_next_stage",
                new_callable=AsyncMock,
            ) as queue_mock,
        ):
            await queue_build_after_repository_connection(
                session, fake_principal, system_id, uuid4()
            )
        lock_mock.assert_awaited_once_with(session, system_id, version_id)
        queue_mock.assert_not_awaited()

    def test_stage_change_schema_carries_er_routing_fields(self):
        split_change = StageChangeOutput(
            kind="entity_relationship_design",
            change="Break leads into leads and lead_contacts.",
            requires_mapping_refresh=True,
        )
        self.assertTrue(split_change.requires_mapping_refresh)
        self.assertIsNone(split_change.pk_rename_target)

        pk_change = StageChangeOutput(
            kind="entity_relationship_design",
            change="Standardize every table primary key to id.",
            pk_rename_target="id",
        )
        self.assertEqual(pk_change.pk_rename_target, "id")
        self.assertFalse(pk_change.requires_mapping_refresh)
        self.assertTrue(
            may_request_change("split the leads table into leads and lead_contacts")
        )

    def test_prototype_storage_rejection_names_exact_offending_lines(self):
        from core.v1.services.prototype.validation import _inspect_document

        html = (
            "<!doctype html><html><head><title>T</title><style></style></head>"
            "<body><div data-screen-id='SCR-001'></div><script>"
            "try { localStorage.setItem('k', 'v'); } catch (e) {}\n"
            "const x = localStorage.getItem('k');\n"
            "</script></body></html>"
        )
        doc = _inspect_document(html)
        joined = "\n".join(doc.issues)
        self.assertIn("Browser storage and cookies are unavailable", joined)
        self.assertIn("localStorage.setItem('k', 'v')", joined)
        self.assertIn("localStorage.getItem('k')", joined)

    def test_plan_revision_adds_reasoning_headroom_and_storage_repair_is_lean(self):
        from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
        from core.v1.services.prototype.application_revision import (
            plan_revision_request,
        )
        from core.v1.services.prototype.draft_cache import _application_repair
        from core.v1.services.prototype.schemas import (
            PrototypeApplication,
            PrototypeCoverage,
            PrototypePlan,
        )

        plan = PrototypePlan(
            title="Todo",
            summary="Summary",
            design_guidance="Clean modern UI.",
            screens=[],
            coverage=[
                PrototypeCoverage(
                    requirement_id="REQ-001",
                    disposition="no_ui",
                    screen_ids=[],
                    rationale="Backend only.",
                )
            ],
            browser_checks=[],
            open_decisions=[],
        )
        req = AIRequest(
            system_instruction="S" * 5000,
            messages=(AIMessage("user", "Draft"),),
            sources=(),
            response_schema=PrototypePlan,
            model="gemini-3.6-flash",
            prompt_version="prototype-v57",
            thinking_level="medium",
        )
        revised = plan_revision_request(req, plan, ["Update summary"])
        self.assertEqual(revised.max_output_tokens, 8192)
        self.assertEqual(revised.thinking_level, "medium")

        app = PrototypeApplication(
            html=(
                "<!doctype html><html><head><title>T</title><style></style></head>"
                "<body><div data-screen-id='SCR-001'></div></body></html>"
            )
        )
        repair = _application_repair(
            req,
            app,
            [
                "Browser storage and cookies are unavailable.\n"
                "Remove these forbidden storage/cookie lines: localStorage.setItem()"
            ],
            None,
        )
        self.assertEqual(repair.thinking_level, "low")
        self.assertEqual(repair.sources, ())
        self.assertLess(len(repair.system_instruction), 4000)

    async def test_gemini_provider_adds_reasoning_headroom_for_medium_and_high(self):
        from dataclasses import replace
        from types import SimpleNamespace

        from pydantic import BaseModel

        from core.v1.integrations.gemini.provider import GeminiAIProvider
        from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest

        class _Out(BaseModel):
            ok: bool = True

        captured = []

        async def fake_generate(*, model, contents, config):
            captured.append(config.max_output_tokens)
            return SimpleNamespace(
                text='{"ok":true}',
                candidates=[
                    SimpleNamespace(
                        finish_reason="STOP",
                        content=SimpleNamespace(parts=[]),
                    )
                ],
                usage_metadata=None,
            )

        from config.v1.metiq_config import gemini_config

        provider = GeminiAIProvider(
            gemini_config,
            client_factory=lambda **_: SimpleNamespace(
                aio=SimpleNamespace(
                    models=SimpleNamespace(generate_content=fake_generate),
                    caches=None,
                )
            ),
        )
        base = AIRequest(
            system_instruction="Sys",
            messages=(AIMessage("user", "Go"),),
            sources=(),
            response_schema=_Out,
            model="gemini-3.6-flash",
            prompt_version="v1",
            thinking_level="low",
            max_output_tokens=8192,
        )
        await provider.generate(base)
        await provider.generate(replace(base, thinking_level="medium"))
        await provider.generate(replace(base, thinking_level="high"))
        self.assertEqual(captured, [8192, 20480, 32768])
