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
    async def exercise(
        self, *, stale=False, finding=False, prior=None, count=1, retry=False
    ):
        run = SimpleNamespace(
            id=uuid4(),
            state="review_ready",
            system_version_id=uuid4(),
            context_package_id=uuid4(),
            repo_path="repo",
            allowed_paths=["app.py"],
            intent="Preserve the public contract",
            plan={"files": ["app.py"], "steps": ["Use the new implementation"]},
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
        assessment = CodeReviewAssessment(
            summary="Read contracts",
            verdict="ready",
            findings=[
                dict(
                    severity="medium",
                    path="app.py",
                    evidence="Hardcoded window",
                    recommendation="Use constant",
                )
            ]
            if finding
            else [],
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                return_value=AIResult(
                    assessment, "test", "test-model", 1, 1, 1, "c" * 64
                )
            )
        )
        session = SimpleNamespace(
            scalar=AsyncMock(return_value=count),
            add=Mock(),
            commit=AsyncMock(),
            refresh=AsyncMock(),
        )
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
                            prior,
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
            state = stack.enter_context(patch.object(CodeChangeService, "_set_state"))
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
                self.assertEqual(request.prompt_version, "code-review-v5")
                self.assertEqual(
                    facts["required_outcomes"], {"S1": "Use the new implementation"}
                )
                session.commit.assert_awaited_once()
                self.assertEqual(event.call_args.args[3]["auto_repair"], retry)
                state.assert_called_once_with(
                    run, "repair_ready" if retry else "awaiting_review_approval"
                )
                self.assertEqual(session.add.call_count, 0 if retry else 1)

    def test_citation_id_resolves_exact_source_indentation(self):
        delta = "diff --git a/app.py b/app.py\n@@ -1 +1 @@\n-old()\n+    new()"
        numbered = build_review._numbered_diff(delta, ["app.py"])
        self.assertEqual(numbered, delta.replace("+    new()", "D4 +    new()"))
        self.assertEqual(build_review._numbered_diff(delta, []), delta)

    def test_cannot_store_oversize_lines_or_use_binary_file_headers(self):
        header = "diff --git a/app.py b/app.py\nnew file mode 100644\n"
        for delta in (
            "GIT binary patch\nliteral 10\n",
            "@@ -0,0 +1 @@\n+" + "x" * 1200,
        ):
            self.assertEqual(
                build_review._changed_lines(header + delta, ["app.py"]), {"app.py": {}}
            )

    def test_mode_only_supports_empty_files(self):
        mode = "new file mode 100644"
        diff = "diff --git a/app.py b/app.py\n" + mode + "\n"
        result = CodeReviewAssessment(
            summary="Reviewed",
            verdict="ready",
            outcome_checks=[
                dict(
                    outcome_id="S1",
                    status="supported",
                    path="app.py",
                    quote=mode,
                    rationale="Created file.",
                )
            ],
        )

        def verdict(delta):
            return build_review.grounded_review(
                result, {"S1": "Create module"}, delta, ["app.py"]
            ).verdict

        self.assertEqual(verdict(diff), "ready")
        self.assertEqual(verdict(diff + "@@ -0,0 +1 @@\n+run()\n"), "needs_attention")

    def test_ready_review_must_support_every_step_with_changed_lines(self):
        delta = (
            "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n"
            "@@ -1 +1 @@\n-old()\n+new()\n"
        )
        row = dict(
            outcome_id="S1",
            status="supported",
            path="app.py",
            quote="+new()",
            rationale="Uses the new function.",
        )
        for rows, verdict in [
            ([], "needs_attention"),
            ([row, row], "needs_attention"),
            ([row | {"path": "other.py"}], "needs_attention"),
            ([row | {"quote": "old()"}], "needs_attention"),
            ([row | {"quote": "+++ b/app.py"}], "needs_attention"),
            ([row | {"quote": "    +new()"}], "ready"),
            ([row | {"quote": "+    new()"}], "needs_attention"),
            ([row | {"quote": "D6"}], "ready"),
            ([row | {"quote": "D5"}], "needs_attention"),
            ([row | {"quote": "D6", "path": "other.py"}], "needs_attention"),
            ([row | {"quote": "D3"}], "needs_attention"),
            ([row], "ready"),
        ]:
            result = CodeReviewAssessment(
                summary="Reviewed", verdict="ready", outcome_checks=rows
            )
            review = build_review.grounded_review(
                result, {"S1": "Use new()"}, delta, ["app.py"]
            )
            self.assertEqual(review.verdict, verdict)
            if verdict == "ready":
                self.assertEqual(review.outcome_checks[0].quote, "+new()")

    async def test_reviewer_can_trigger_one_repair_within_patch_budget(self):
        with patch.object(
            build_review,
            "CodeChangeConfig",
            return_value=SimpleNamespace(AIAE_CODE_MAX_PATCH_ATTEMPTS=3),
        ):
            await self.exercise(finding=True, retry=True)
            await self.exercise(finding=True, prior=object())
            await self.exercise(finding=True, count=3)

    async def test_full_supporting_context_and_approved_scope_reach_reviewer(self):
        await self.exercise()

    async def test_changed_context_after_model_response_stops_review_persistence(self):
        await self.exercise(stale=True)
