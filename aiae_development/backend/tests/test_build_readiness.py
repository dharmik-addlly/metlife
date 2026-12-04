"""Keep delegated choices distinct from authority to bypass blocked tasks."""

import hashlib
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.build.readiness import assess_readiness
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import ReadinessAssessment
from core.v1.services.build.validation import source_contract
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from utils.v1.errors import ConflictError


class BuildReadinessTests(unittest.IsolatedAsyncioTestCase):
    async def test_reviewed_scope_note_is_reused_but_blocked_tasks_still_stop(self):
        evidence = build_evidence()
        plan, _ = source_contract(evidence)
        note = "Business UAT remains pending after implementation and automated tests."
        plan.plan.open_decisions = [note]
        row = next(
            r for r in evidence.additional if r.source.category == "implementation_plan"
        )

        def changed():
            return replace(
                evidence,
                additional=tuple(
                    replace(
                        r, source=replace(row.source, content=plan.model_dump_json())
                    )
                    if r is row
                    else r
                    for r in evidence.additional
                ),
            )

        value = ReadinessAssessment(
            decisions=[
                dict(
                    decision_id="DEC-" + hashlib.sha256(note.encode()).hexdigest()[:16],
                    disposition="deferred",
                    rationale=(
                        "Business UAT is pending; "
                        "generation and isolated tests precede it"
                    ),
                    source_artifact_id=str(evidence.source.artifact_id),
                    source_quote=evidence.source.content,
                )
            ]
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(value, "scope"))
        )
        with (
            TemporaryDirectory() as tmp,
            patch(
                "core.v1.services.build.readiness.review_artifact",
                new_callable=AsyncMock,
            ) as review,
        ):
            first = await assess_readiness(
                provider, initial_request(changed()), changed(), Path(tmp)
            )
            second = await assess_readiness(
                provider, initial_request(changed()), changed(), Path(tmp)
            )
            self.assertEqual(first, second)
            provider.generate.assert_awaited_once()
            review.assert_awaited_once()
            answer = "Use the scheduled stakeholder review after automated testing."
            answer_value = value.model_copy(deep=True)
            answer_value.decisions[0].disposition = "stakeholder_answer"
            provider.generate.return_value = _agent_result(answer_value, "scope")
            with_reply = replace(
                changed(),
                build_decision_answers=((value.decisions[0].decision_id, answer),),
            )
            assessed = await assess_readiness(
                provider, initial_request(with_reply), with_reply, Path(tmp)
            )
            self.assertEqual(assessed.decisions[0].implementation_choice, answer)
            self.assertEqual(provider.generate.await_count, 2)
            plan.plan.tasks[0].readiness = "blocked"
            plan.plan.tasks[0].blockers = ["Required business authority absent"]
            with self.assertRaises(ConflictError):
                await assess_readiness(
                    provider, initial_request(changed()), changed(), Path(tmp)
                )
            self.assertEqual(provider.generate.await_count, 2)
