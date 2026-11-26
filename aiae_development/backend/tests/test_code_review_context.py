"""The reviewer sees refreshed source and cannot publish stale review evidence."""

import hashlib
import json
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIResult
from core.v1.services.code_change import build_review
from core.v1.services.code_change.build_workflow import CodeBuildWorkflow
from core.v1.services.code_change.service import CodeChangeService
from model.api.v1.code_change import CodeReviewAssessment
from utils.v1.errors import ConflictError


class CodeReviewContextTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, *, stale=False):
        run = SimpleNamespace(
            id=uuid4(),
            state="review_ready",
            system_version_id=uuid4(),
            context_package_id=uuid4(),
            repo_path="repo",
            allowed_paths=["app.py"],
            intent="Preserve the public contract",
            plan={"files": ["app.py"]},
            base_sha="a" * 40,
            worktree_path="/work",
        )
        diff = "diff --git a/app.py b/app.py\n-old\n+new"
        digest = hashlib.sha256(diff.encode()).hexdigest()
        repo = SimpleNamespace(repo=Path("/repo"), worktree=lambda *args: Path("/work"))
        context = {
            "files": [
                dict(
                    path="contract.md",
                    sha256="b" * 64,
                    content="Keep the function pure.",
                )
            ],
            "gaps": [],
        }
        assessment = CodeReviewAssessment(summary="Read contracts", verdict="ready")
        provider = SimpleNamespace(
            generate=AsyncMock(
                return_value=AIResult(
                    assessment, "test", "test-model", 1, 1, 1, "c" * 64
                )
            )
        )
        session = SimpleNamespace(add=Mock(), commit=AsyncMock(), refresh=AsyncMock())
        with ExitStack() as stack:
            for name, value in {
                "_load": run,
                "_require_operator": None,
                "_approved_package": object(),
                "_repository": repo,
                "_package_text": "Approved project evidence",
            }.items():
                stack.enter_context(
                    patch.object(
                        CodeChangeService, name, new=AsyncMock(return_value=value)
                    )
                )
            stack.enter_context(
                patch.object(
                    build_review,
                    "_latest_event",
                    new=AsyncMock(
                        side_effect=[
                            SimpleNamespace(payload={"diff_sha256": digest}),
                            None,
                        ]
                    ),
                )
            )
            stack.enter_context(
                patch.object(
                    build_review.LocalRepository,
                    "diff",
                    new=AsyncMock(return_value=(["app.py"], diff)),
                )
            )
            stack.enter_context(
                patch.object(
                    build_review,
                    "load_checks",
                    new=AsyncMock(
                        return_value=[SimpleNamespace(status="passed", sequence=1)]
                    ),
                )
            )
            stack.enter_context(
                patch.object(build_review, "approved_profiles", new=AsyncMock())
            )
            stack.enter_context(patch.object(build_review, "require_test_evidence"))
            stack.enter_context(
                patch.object(build_review, "check_payload", return_value={})
            )
            stack.enter_context(patch.object(build_review, "get_artifact_storage"))
            stack.enter_context(
                patch.object(
                    build_review, "refresh_context", new=AsyncMock(return_value=context)
                )
            )
            stack.enter_context(
                patch.object(build_review, "require_edit_authority", new=AsyncMock())
            )
            stack.enter_context(
                patch.object(
                    build_review,
                    "verify_context",
                    new=AsyncMock(
                        side_effect=ConflictError("Context changed") if stale else None
                    ),
                )
            )
            event = stack.enter_context(patch.object(CodeChangeService, "_event"))
            stack.enter_context(patch.object(CodeChangeService, "_set_state"))
            stack.enter_context(
                patch.object(build_review, "_response", return_value=run)
            )
            if stale:
                with self.assertRaises(ConflictError):
                    await CodeBuildWorkflow.assess_review(
                        session, object(), uuid4(), run.id, provider, uuid4()
                    )
                event.assert_not_called()
                session.commit.assert_not_awaited()
            else:
                await CodeBuildWorkflow.assess_review(
                    session,
                    SimpleNamespace(user_id=uuid4()),
                    uuid4(),
                    run.id,
                    provider,
                    uuid4(),
                )
                request = provider.generate.call_args.args[0]
                facts = json.loads(request.messages[0].text)
                self.assertEqual(facts["repository_context"], context)
                self.assertEqual(
                    facts["untrusted_approved_context_package"],
                    "Approved project evidence",
                )
                self.assertEqual(request.prompt_version, "code-review-v3")
                session.commit.assert_awaited_once()

    async def test_full_supporting_context_and_approved_scope_reach_reviewer(self):
        await self.exercise()

    async def test_changed_context_after_model_response_stops_review_persistence(self):
        await self.exercise(stale=True)
