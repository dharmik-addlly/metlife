"""Service harness using real repository files and a controlled model boundary."""

import json
import os
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from core.v1.services.code_change.service import CodeChangeService
from model.api.v1.code_change import CodeRunCreate
from tests.code_context_session import CodeContextSession
from tests.repository_fixture import RepositoryFixture


class CodeContextFixture(RepositoryFixture):
    async def create_plan(self, plan_hook=None, *, discover=False, operations=None):
        env = patch.dict(
            os.environ,
            {
                "AIAE_CODE_CHECK_PROFILES": json.dumps(
                    {
                        "project-tests": {
                            "argv": ["project-test-runner", "--junit", "${REPORT}"],
                            "purpose": "Run the repository behavioral tests",
                            "kind": "test",
                            "report_format": "junit",
                        }
                    }
                )
            },
        )
        env.start()
        self.addCleanup(env.stop)
        self.principal = SimpleNamespace(is_workspace_admin=True, user_id=uuid4())
        self.system_id = uuid4()
        self.request = CodeRunCreate(
            system_version_id=uuid4(),
            context_package_id=uuid4(),
            repository="repo",
            intent="Change needle from one to two",
            allowed_paths=[] if discover else ["src/service.ts"],
            discover_paths=discover,
            operations=operations or [],
        )
        self.package = SimpleNamespace(checksum_sha256="approved-context-hash")
        self.session = CodeContextSession(self)
        self.provider_calls = []

        async def generate(request):
            self.provider_calls.append(request)
            if len(self.provider_calls) == 1:
                output = {
                    "status": "inspect",
                    "paths": ["AGENTS.md", "package.json"],
                    "queries": ["needle"],
                    "gaps": [],
                }
            elif len(self.provider_calls) == 2:
                output = {"status": "ready", "paths": [], "queries": [], "gaps": []}
            else:
                if plan_hook:
                    plan_hook()
                output = {
                    "summary": "Change the approved needle value",
                    "steps": ["Update value and verify behavior"],
                    "files": list(
                        dict.fromkeys(
                            ["src/service.ts"]
                            + [
                                p
                                for op in self.request.operations
                                for p in (op.path, op.destination)
                                if p
                            ]
                        )
                    ),
                    "verification_profile_ids": ["project-tests"],
                    "checks": [],
                    "risks": [],
                }
            return SimpleNamespace(
                output=output,
                model="test-model",
                latency_ms=0,
                input_token_count=0,
                output_token_count=0,
            )

        self.events = Mock(side_effect=self.session.record_event)
        with ExitStack() as stack:
            for name, value in {
                "_approved_package": self.package,
                "_repository": self.repository,
                "_package_text": "Approved behavior",
            }.items():
                stack.enter_context(
                    patch.object(CodeChangeService, name, AsyncMock(return_value=value))
                )
            stack.enter_context(
                patch(
                    "core.v1.services.code_change.service_plan.ConversationScopeService.load_visible",
                    AsyncMock(
                        return_value=SimpleNamespace(
                            system=SimpleNamespace(
                                working_version_id=self.request.system_version_id
                            )
                        )
                    ),
                )
            )
            stack.enter_context(patch.object(CodeChangeService, "_event", self.events))
            stack.enter_context(
                patch(
                    "core.v1.services.code_change.service_plan._response",
                    side_effect=lambda run: run,
                )
            )
            self.run = await CodeChangeService.create(
                self.session,
                self.principal,
                self.system_id,
                self.request,
                SimpleNamespace(generate=generate),
                object(),
                uuid4(),
            )
        self.plan_payload = self.events.call_args.args[3]
        worktree = await self.repository.create_worktree(self.run.id, self.sha)
        self.run.worktree_path = str(worktree)
        self.run.state = "workspace_ready"
        self.changes = self.session.changes
        return worktree

    async def edit(self, before="1", after="2", hook=None, decision=None):
        self.edit_calls = []

        async def generate(request):
            self.edit_calls.append(json.loads(request.messages[0].text))
            if callable(decision):
                output = await decision(self.edit_calls[-1])
                if output:
                    return SimpleNamespace(output=output, model="test-model")
            file = self.edit_calls[-1]["files"][0]
            if hook:
                hook()
            if decision and not callable(decision):
                return SimpleNamespace(output=decision, model="test-model")
            return SimpleNamespace(
                output={
                    "rationale": "Implement approved behavior",
                    "edits": [
                        {
                            "path": file["path"],
                            "expected_sha256": file["sha256"],
                            "old_text": f"needle = {before}",
                            "new_text": f"needle = {after}",
                        }
                    ],
                },
                model="test-model",
            )

        self.session.add.reset_mock()
        with ExitStack() as stack:
            for name, value in {
                "_load": self.run,
                "_require_operator": None,
                "_approved_package": self.package,
                "_repository": self.repository,
            }.items():
                stack.enter_context(
                    patch.object(CodeChangeService, name, AsyncMock(return_value=value))
                )
            stack.enter_context(patch.object(CodeChangeService, "_event", self.events))
            stack.enter_context(
                patch(
                    "core.v1.services.code_change.edit_evidence.load_checks",
                    AsyncMock(return_value=self.session.checks),
                )
            )
            stack.enter_context(
                patch(
                    "core.v1.services.code_change.service_edit._response",
                    side_effect=lambda run: run,
                )
            )
            result = await CodeChangeService.edit(
                self.session,
                self.principal,
                self.system_id,
                self.run.id,
                SimpleNamespace(generate=generate),
                uuid4(),
            )
        return result
