"""Integration tests for file lifecycle, diagnostics, routing and publication."""

import hashlib
import json
import os
import subprocess
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx

from config.v1.code_change_config import CodeChangeConfig
from core.v1.integrations.code_router import RoleRouter
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.quality_review import candidate_pointer
from core.v1.services.code_change.check_execution import execute_check
from core.v1.services.code_change.layout import ABSENT
from core.v1.services.code_change.observations import _mcp, observe
from core.v1.services.code_change.patch_journal import journal_path
from core.v1.services.code_change.repository_search import repository_inventory
from core.v1.services.code_change.sandbox_pool import _snapshot
from core.v1.services.code_change.working_memory import context_budget, support
from model.api.v1.code_context import RepositorySelection
from model.api.v1.code_verification import CodeCheckProfile
from scripts.repository_delivery import branch, open_pull
from tests.code_context_fixture import CodeContextFixture
from utils.v1.errors import BadRequestError, ConflictError

OPERATIONS = [
    dict(kind="create", path="src/new.ts"),
    dict(kind="rename", path="src/move.ts", destination="src/moved.ts"),
    dict(kind="delete", path="src/obsolete.ts"),
]


def create_decision():
    return dict(
        rationale="Implement approved layout",
        edits=[
            dict(
                path="src/new.ts",
                expected_sha256=ABSENT,
                old_text="",
                new_text="export const width = 9;\n",
            )
        ],
    )


class EngineeringAgentTests(CodeContextFixture):
    async def prepare(self):
        self.write("src/obsolete.ts", "unused\n")
        self.write("src/move.ts", "export const count = 2;\n")
        self.git("add", "src")
        self.git("commit", "-qm", "structural edits")
        self.sha = self.git("rev-parse", "HEAD").decode().strip()
        return await self.create_plan(operations=OPERATIONS)

    async def test_structural_operations_and_followup_repair(self):
        tree = await self.prepare()
        await self.edit(decision=create_decision())
        self.assertFalse((tree / "src/obsolete.ts").exists())
        self.assertFalse((tree / "src/move.ts").exists())
        self.assertIn("count = 2", (tree / "src/moved.ts").read_text())
        self.assertIn("width = 9", (tree / "src/new.ts").read_text())
        self.assertFalse((self.repo / "src/new.ts").exists())
        self.assertEqual(len(self.session.changes), 4)
        self.run.state = "repair_ready"

        async def repair(prompt):
            self.assertEqual(prompt["pending_operations"], [])
            file = next(f for f in prompt["files"] if f["path"] == "src/new.ts")
            return dict(
                rationale="Repair created file",
                edits=[
                    dict(
                        path=file["path"],
                        expected_sha256=file["sha256"],
                        old_text="width = 9",
                        new_text="width = 8",
                    )
                ],
            )

        await self.edit(decision=repair)
        self.assertIn("width = 8", (tree / "src/new.ts").read_text())
        self.assertFalse(journal_path(self.repository, self.run).exists())

    async def test_rollback_restores_all_sources_and_index(self):
        tree = await self.prepare()
        self.session.commit.side_effect = RuntimeError("commit failed")
        with self.assertRaisesRegex(RuntimeError, "commit failed"):
            await self.edit(decision=create_decision())
        self.assertIn("unused", (tree / "src/obsolete.ts").read_text())
        self.assertTrue((tree / "src/move.ts").exists())
        self.assertFalse((tree / "src/new.ts").exists())
        self.assertFalse((tree / "src/moved.ts").exists())
        self.assertEqual(
            await self.repository.diff(tree, self.run.allowed_paths), ([], "")
        )

    def test_remote_snapshot_refuses_secrets_and_links(self):
        for marker in (".env.dev", ".npmrc", "link.py"):
            with self.subTest(marker=marker), TemporaryDirectory() as folder:
                root = Path(folder)
                if marker == "link.py":
                    (root / marker).symlink_to("absent.py")
                else:
                    (root / marker).write_text("sentinel")
                with self.assertRaises((BadRequestError, ConflictError)):
                    _snapshot(root, BytesIO())

    async def test_structural_change_requires_explicit_disjoint_grants(self):
        for path in (
            "../x",
            ".env.dev",
            ".git/hooks/x",
            "src/service.ts",
            "link.ts",
            "./wrong",
        ):
            with (
                self.subTest(path=path),
                self.assertRaises((ConflictError, BadRequestError)),
            ):
                await self.create_plan(operations=[dict(kind="create", path=path)])

    async def test_index_tracks_modifications_removals_and_unsafe_files(self):
        initial = await repository_inventory(self.repo, self.sha)
        initial[0]["path"] = "forged"
        self.assertNotIn(
            "forged",
            [f["path"] for f in await repository_inventory(self.repo, self.sha)],
        )
        self.git("mv", "src/service.ts", "src/main.ts")
        self.write("src/main.ts", "source")
        self.write(".env.bad", "bad")
        self.git("add", ".")
        self.git("commit", "-qm", "move")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        index = {
            row["path"]: row["bytes"]
            for row in await repository_inventory(self.repo, sha)
        }
        self.assertEqual(index["src/main.ts"], 6)
        self.assertNotIn("src/service.ts", index)
        self.assertNotIn(".env.bad", index)

    async def test_search_parallel_chunks_preserve_path_scope_and_order(self):
        from core.v1.services.code_change.repository_search import search_repository

        paths = ["src/service.ts", "package.json", "AGENTS.md", "tests/service.test.ts"]
        groups = [[p] for p in paths]
        with patch(
            "core.v1.services.code_change.repository_search._batches",
            return_value=groups,
        ):
            result = await search_repository(self.repo, self.sha, paths, ["needle"])
        self.assertEqual(
            result["matches"],
            (await search_repository(self.repo, self.sha, paths, ["needle"]))[
                "matches"
            ],
        )

    def test_temporary_file_collision_leaves_unrelated_bytes_untouched(self):
        from core.v1.services.code_change.edit_transaction import (
            PreparedEdit,
            replace_file,
        )

        temp = self.repo / "src/.new.ts.fixture.aiae-tmp"
        temp.write_bytes(b"other")
        with self.assertRaises(FileExistsError):
            replace_file(
                self.repo,
                PreparedEdit("src/new.ts", None, b"candidate", 0o644),
                "fixture",
            )
        self.assertEqual(temp.read_bytes(), b"other")
        self.assertFalse((self.repo / "src/new.ts").exists())

    async def test_editor_calls_approved_tools_once_before_patch(self):
        await self.create_plan()

        async def diagnostic(prompt):
            if "diagnostics" not in prompt:
                return dict(
                    decision="run_tools",
                    tools=["git/diff", "git/diff"],
                    rationale="Inspect candidate",
                )
            self.assertEqual(
                prompt["diagnostics"], [{"name": "git/diff", "result": ""}]
            )

        await self.edit(decision=diagnostic)
        self.assertEqual(len(self.edit_calls), 2)
        self.assertEqual(
            self.session.events[-1].payload["turns"][0]["tools"], ["git/diff"]
        )
        with self.assertRaises(BadRequestError):
            await observe(
                ["git/diff", "check/shell"], self.repo, self.run.plan, [object()]
            )

    async def test_approved_diff_branch_is_replayable_without_checkout_mutation(self):
        tree = await self.prepare()
        await self.edit(decision=create_decision())
        paths, diff = await self.repository.diff(tree, self.run.allowed_paths)
        digest = hashlib.sha256(diff.encode()).hexdigest()
        review = dict(
            run_id=str(self.run.id),
            base_sha=self.sha,
            state="ready_for_pr_ci",
            review_decision="approve",
            review_assessment={"verdict": "ready"},
            changed_paths=paths,
            diff=diff,
            diff_sha256=digest,
        )
        with self.assertRaises(ValueError):
            await branch(
                self.repo, review | {"review_decision": None}, self.run.id, digest
            )
        receipt = await branch(self.repo, review, self.run.id, digest)
        self.assertEqual(receipt, await branch(self.repo, review, self.run.id, digest))
        self.assertEqual(self.git("status", "--porcelain"), b"")
        self.assertIn(b"width = 9", self.git("show", receipt["branch"] + ":src/new.ts"))


class EngineeringRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_successful_auto_remove_skips_second_docker_command(self):
        from core.v1.services.build import container_process

        for code, autoremove, remote in [
            (0, True, False),
            (0, True, True),
            (1, True, True),
            (0, False, False),
        ]:
            proc = SimpleNamespace(
                returncode=code,
                stdout=SimpleNamespace(read=AsyncMock(return_value=b"")),
                wait=AsyncMock(),
            )
            cmd = (
                ["docker"]
                + (["--context", "worker"] if remote else [])
                + ["run"]
                + (["--rm"] if autoremove else [])
                + ["image"]
            )
            with (
                patch("asyncio.create_subprocess_exec", AsyncMock(return_value=proc)),
                patch.object(
                    container_process, "remove_container", AsyncMock()
                ) as remove,
            ):
                await container_process.run_container(cmd, "name", 1)
                self.assertEqual(remove.await_count, int(code != 0 or not autoremove))
                if remote and code:
                    self.assertEqual(remove.await_args.kwargs["context"], "worker")

    async def test_lifecycle_probe_follows_existing_handoff_without_resubmission(self):
        from scripts.lifecycle_probe import queued_handoff

        queued = SimpleNamespace(action="start_test_cases")
        session = SimpleNamespace(
            scalars=AsyncMock(return_value=SimpleNamespace(one_or_none=lambda: queued))
        )
        self.assertIs(
            await queued_handoff(
                session, 1, SimpleNamespace(action="start_test_cases")
            ),
            queued,
        )
        with self.assertRaisesRegex(AssertionError, "Unrelated"):
            await queued_handoff(session, 1, SimpleNamespace(action="start_build"))

    async def test_changed_sandbox_requires_new_approval(self):
        from core.v1.services.code_change.verification import approved_profiles

        session = SimpleNamespace(scalar=AsyncMock(return_value=None))
        run = SimpleNamespace(
            id=1, plan={"docker_contexts": ["worker-1"], "check_image": "a"}
        )
        for changed in [
            dict(AIAE_CODE_DOCKER_CONTEXTS='["worker-2"]', AIAE_CODE_CHECK_IMAGE="a"),
            dict(AIAE_CODE_DOCKER_CONTEXTS='["worker-1"]', AIAE_CODE_CHECK_IMAGE="b"),
        ]:
            with (
                patch.dict(os.environ, changed),
                self.assertRaisesRegex(ConflictError, "Sandbox configuration changed"),
            ):
                await approved_profiles(session, run)

    async def test_draft_pull_checks_base_and_reuses_exact_remote(self):
        receipt = dict(
            branch="feature/aiae-task",
            base="a" * 40,
            commit="b" * 40,
            diff_sha256="c" * 64,
        )
        checkout = Path(".")
        url = b"https://github.com/team/project.git\n"
        git = AsyncMock(return_value=url)
        pr = {
            "base": {"sha": receipt["base"]},
            "head": {"sha": receipt["commit"]},
            "html_url": "https://github.com/team/project/pull/1",
        }
        created = []

        def respond(request):
            path = request.url.path
            if path.endswith("/main"):
                return httpx.Response(200, json={"object": pr["base"]})
            if path.endswith("/feature/aiae-task"):
                return (
                    httpx.Response(200, json={"object": pr["head"]})
                    if created
                    else httpx.Response(404)
                )
            self.assertTrue(path.endswith("/pulls"))
            if request.method == "POST":
                self.assertIs(json.loads(request.content)["draft"], True)
                created.append(pr)
                return httpx.Response(201, json=pr)
            return httpx.Response(200, json=created)

        client = httpx.AsyncClient
        with (
            patch.dict(os.environ, AIAE_GITHUB_TOKEN="fixture"),
            patch("scripts.repository_delivery.git_bytes", git),
            patch(
                "scripts.repository_delivery.httpx.AsyncClient",
                side_effect=lambda **kwargs: client(
                    transport=httpx.MockTransport(respond), **kwargs
                ),
            ),
        ):
            for _ in range(2):
                result = await open_pull(checkout, receipt, "team/project", "main")
                self.assertEqual(result["pull_request"], pr["html_url"])
            self.assertEqual(len(created), 1)
            self.assertEqual(git.await_count, 3)
            self.assertIn(
                "--force-with-lease=refs/heads/feature/aiae-task:",
                git.await_args_list[1].args,
            )
            with self.assertRaisesRegex(ValueError, "advanced"):
                await open_pull(
                    checkout, receipt | {"base": "f" * 40}, "team/project", "main"
                )
            git.return_value = b"https://github.com/team/other.git"
            with self.assertRaisesRegex(ValueError, "origin"):
                await open_pull(checkout, receipt, "team/project", "main")

    def test_verification_contract_pointer_only_accepts_one_explicit_path(self):
        location = (
            "Shared public verification contract (/contract) "
            "and assembled partitions part-000..part-004"
        )
        self.assertEqual(candidate_pointer(location, "VerificationSuite"), "/contract")
        self.assertEqual(candidate_pointer(location, "Other"), location)
        for suffix in (" or /files/0", " (/cases/0)", " or $.files[0]"):
            self.assertEqual(
                candidate_pointer(location + suffix, "VerificationSuite"),
                location + suffix,
            )

    def test_escaped_pointer_preserves_exact_evidence_boundary(self):
        path = "/requirements/3/implementation_details/2/detail"
        self.assertEqual(
            candidate_pointer(path.replace("/", r"\/"), "RequirementsBaselineOutput"),
            path,
        )
        self.assertNotEqual(
            candidate_pointer(r"\/unrelated\/3", "RequirementsBaselineOutput"),
            "/unrelated/3",
        )

    def test_adaptive_rounds_and_explicit_context_expansion(self):
        settings = CodeChangeConfig(_env_file=None)
        self.assertEqual(context_budget(settings, 1), 4)
        self.assertEqual(context_budget(settings, 30, 5), 8)
        files = [dict(path="a", content="a" * 50000, sha256="a" * 64)]
        summary, compact = support(files, {}, set())
        self.assertEqual(compact, {"a"})
        self.assertNotIn("content", summary[0])
        self.assertEqual(support(files, {}, compact)[0], files)

    async def test_model_routing_is_explicit(self):
        default = SimpleNamespace(generate=AsyncMock(return_value="ok"))
        router = RoleRouter(default, {"code-review": "default:review-model"})
        request = AIRequest(
            "review", (), (), RepositorySelection, "base", "code-review-v3", "low"
        )
        await router.generate(request)
        self.assertEqual(default.generate.call_args.args[0].model, "review-model")

    async def test_mcp_handshake_tool_scope_and_identity(self):
        methods = []

        def handler(req):
            body = json.loads(req.content)
            methods.append(body["method"])
            if body["method"] == "notifications/initialized":
                return httpx.Response(202)
            if body["method"] == "initialize":
                result = dict(protocolVersion="2025-06-18", capabilities={"tools": {}})
            else:
                self.assertEqual(body["params"], dict(name="lint_status", arguments={}))
                self.assertEqual(req.headers["Mcp-Session-Id"], "proof")
                result = dict(content=[dict(type="text", text="ok")])
            return httpx.Response(
                200,
                headers={"Mcp-Session-Id": "proof"},
                json=dict(jsonrpc="2.0", id=body["id"], result=result),
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("httpx.AsyncClient", return_value=client):
            self.assertEqual(
                await _mcp("lint_status", "http://127.0.0.1:9000/mcp"), "ok"
            )
        self.assertEqual(
            methods, ["initialize", "notifications/initialized", "tools/call"]
        )
        with self.assertRaises(ConflictError):
            await _mcp("bad", "http://unregistered.invalid")

    @unittest.skipUnless(
        os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1", "Requires Docker"
    )
    async def test_remote_transport_streams_without_host_mounts(self):
        profile = CodeCheckProfile(
            kind="quality",
            purpose="Read the exact snapshot",
            argv=[
                "python3",
                "-c",
                "from pathlib import Path; assert Path('file').read_text()=='value'",
            ],
        )
        with (
            TemporaryDirectory() as temp,
            patch.dict(
                os.environ,
                AIAE_CODE_DOCKER_CONTEXTS=json.dumps(
                    [
                        subprocess.check_output(
                            ["docker", "context", "show"], text=True
                        ).strip()
                    ]
                ),
                AIAE_CODE_CHECK_IMAGE="python:3.14-slim",
            ),
        ):
            root = Path(temp)
            (root / "file").write_text("value")
            result = await execute_check(profile, root, root / "reports/report.xml")
            self.assertEqual(result["status"], "passed", result)
