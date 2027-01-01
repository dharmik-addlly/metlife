"""Exercise actual Git against disposable bare remotes, with no repository execution."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from core.v1.services.code_change.repository_utils import git_bytes
from core.v1.services.github.delivery_git import publish_snapshot
from tests.test_build import project
from utils.v1.errors import ConflictError


class GitDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_bootstrap_publish_retry_and_foreign_feature_rejection(self):
        with TemporaryDirectory() as tmp:
            remote = Path(tmp) / "remote"
            remote.mkdir()
            env = {
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_AUTHOR_NAME": "QA",
                "GIT_AUTHOR_EMAIL": "qa@example.invalid",
                "GIT_COMMITTER_NAME": "QA",
                "GIT_COMMITTER_EMAIL": "qa@example.invalid",
            }

            async def native(*args, data=None):
                return (
                    (
                        await git_bytes(
                            *args, cwd=remote, input_data=data, environment=env
                        )
                    )
                    .decode()
                    .strip()
                )

            await native("init", "--bare", "--template=")
            tree = await native("mktree", data=b"")
            initial = await native("commit-tree", tree, "-m", "Existing main")
            await native("update-ref", "refs/heads/main", initial)

            async def routed(*args, **kwargs):
                changed = list(args)
                if "remote" in changed and "add" in changed:
                    changed[-1] = str(remote)
                return await git_bytes(*changed, **kwargs)

            branch = "feature/aiae-" + str(uuid4())
            with patch(
                "core.v1.services.github.delivery_git.git_bytes", side_effect=routed
            ):
                first = await publish_snapshot(
                    project(), "example/repo", branch, "test-token", None, "main"
                )
                second = await publish_snapshot(
                    project(),
                    "example/repo",
                    branch,
                    "test-token",
                    first["base_sha"],
                    "main",
                )
                self.assertTrue(first["development_created"])
                self.assertEqual(first["head_sha"], second["head_sha"])
                self.assertEqual(await native("rev-parse", "refs/heads/main"), initial)
                self.assertEqual(
                    await native("rev-parse", "refs/heads/development"), initial
                )
                self.assertEqual(
                    await native("show", branch + ":app.py"),
                    project().files[0].content.strip(),
                )
                foreign = await native(
                    "commit-tree",
                    tree,
                    "-p",
                    first["head_sha"],
                    "-m",
                    "Unapproved edit",
                )
                await native("update-ref", "refs/heads/" + branch, foreign)
                with self.assertRaisesRegex(ConflictError, "refusing overwrite"):
                    await publish_snapshot(
                        project(), "example/repo", branch, "test-token", initial, "main"
                    )
                self.assertEqual(await native("rev-parse", branch), foreign)
                blob = await native("hash-object", "-w", "--stdin", data=b"legacy")
                extra_tree = await native(
                    "mktree", data=f"100644 blob {blob}\tlegacy.py\n".encode()
                )
                extra = await native("commit-tree", extra_tree, "-m", "Legacy code")
                await native("update-ref", "refs/heads/development", extra)
                with self.assertRaisesRegex(ConflictError, "outside the tested"):
                    await publish_snapshot(
                        project(),
                        "example/repo",
                        "feature/aiae-" + str(uuid4()),
                        "test-token",
                        extra,
                        "main",
                    )
                self.assertEqual(await native("rev-parse", "development"), extra)
                replacement_branch = "feature/aiae-" + str(uuid4())
                replacement = await publish_snapshot(
                    project(),
                    "example/repo",
                    replacement_branch,
                    "test-token",
                    extra,
                    "main",
                    replace_base=True,
                )
                self.assertEqual(
                    await native("show", "-s", "--format=%P", replacement["head_sha"]),
                    extra,
                )
                self.assertEqual(
                    set(
                        (
                            await native(
                                "ls-tree", "-r", "--name-only", replacement_branch
                            )
                        ).splitlines()
                    ),
                    {file.path for file in project().files},
                )
                self.assertEqual(await native("rev-parse", "development"), extra)
                self.assertEqual(await native("rev-parse", "main"), initial)

    async def test_allowed_removals_delete_only_verified_prior_files(self):
        with TemporaryDirectory() as tmp:
            remote = Path(tmp) / "remote"
            remote.mkdir()
            env = {
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_AUTHOR_NAME": "QA",
                "GIT_AUTHOR_EMAIL": "qa@example.invalid",
                "GIT_COMMITTER_NAME": "QA",
                "GIT_COMMITTER_EMAIL": "qa@example.invalid",
            }

            async def native(*args, data=None):
                return (
                    (
                        await git_bytes(
                            *args, cwd=remote, input_data=data, environment=env
                        )
                    )
                    .decode()
                    .strip()
                )

            await native("init", "--bare", "--template=")
            stub = await native("hash-object", "-w", "--stdin", data=b"stub")
            foreign = await native("hash-object", "-w", "--stdin", data=b"foreign")
            base_tree = await native(
                "mktree",
                data=(
                    f"100644 blob {stub}\tguard_stub.py\n"
                    f"100644 blob {foreign}\texternal.py\n"
                ).encode(),
            )
            base = await native("commit-tree", base_tree, "-m", "Prior merged")
            await native("update-ref", "refs/heads/development", base)

            async def routed(*args, **kwargs):
                changed = list(args)
                if "remote" in changed and "add" in changed:
                    changed[-1] = str(remote)
                return await git_bytes(*changed, **kwargs)

            with patch(
                "core.v1.services.github.delivery_git.git_bytes", side_effect=routed
            ):
                with self.assertRaisesRegex(ConflictError, "external.py"):
                    await publish_snapshot(
                        project(),
                        "example/repo",
                        "feature/task-004-cleanup-" + uuid4().hex[:8],
                        "test-token",
                        base,
                        None,
                        allowed_removals=frozenset({"guard_stub.py"}),
                    )
                ignore = await native("hash-object", "-w", "--stdin", data=b"*.pyc\n")
                clean_tree = await native(
                    "mktree",
                    data=(
                        f"100644 blob {ignore}\t.gitignore\n"
                        f"100644 blob {stub}\tguard_stub.py\n"
                    ).encode(),
                )
                clean_base = await native(
                    "commit-tree", clean_tree, "-m", "Clean prior task"
                )
                await native("update-ref", "refs/heads/development", clean_base)
                branch = "feature/task-004-cleanup-" + uuid4().hex[:8]
                result = await publish_snapshot(
                    project(),
                    "example/repo",
                    branch,
                    "test-token",
                    clean_base,
                    None,
                    allowed_removals=frozenset({"guard_stub.py"}),
                )
            self.assertEqual(result["base_sha"], clean_base)
            delivered_paths = set(
                (await native("ls-tree", "-r", "--name-only", branch)).splitlines()
            )
            self.assertNotIn("guard_stub.py", delivered_paths)
            self.assertEqual(
                delivered_paths,
                {file.path for file in project().files} | {".gitignore"},
            )

    async def test_empty_remote_gets_development_before_feature(self):
        with TemporaryDirectory() as tmp:
            remote = Path(tmp) / "remote"
            remote.mkdir()
            await git_bytes("init", "--bare", "--template=", cwd=remote)

            async def routed(*args, **kwargs):
                changed = list(args)
                if "remote" in changed and "add" in changed:
                    changed[-1] = str(remote)
                return await git_bytes(*changed, **kwargs)

            with patch(
                "core.v1.services.github.delivery_git.git_bytes", side_effect=routed
            ):
                result = await publish_snapshot(
                    project(),
                    "example/repo",
                    "feature/aiae-" + str(uuid4()),
                    "test-token",
                    None,
                    None,
                )
            self.assertTrue(result["development_created"])
            refs = (
                await git_bytes("for-each-ref", "--format=%(refname)", cwd=remote)
            ).decode()
            self.assertIn("refs/heads/development", refs)
            self.assertNotIn("refs/heads/main", refs)

    async def test_workflow_scope_rejection_surfaces_safe_hint(self):
        async def fail_push(*args, **kwargs):
            if "push" in args:
                raise ConflictError(
                    "Git command failed: refusing to allow a Personal Access Token "
                    "to create or update workflow `.github/workflows/ci.yml` "
                    "without `workflow` scope (secret-token-value)"
                )
            if "ls-remote" in args:
                return b""
            return b""

        with (
            patch(
                "core.v1.services.github.delivery_git.git_bytes", side_effect=fail_push
            ),
            self.assertRaises(ConflictError) as caught,
        ):
            await publish_snapshot(
                project(),
                "example/repo",
                "feature/aiae-" + str(uuid4()),
                "secret-token-value",
                None,
                None,
            )
        msg = str(caught.exception)
        self.assertIn("workflow", msg)
        self.assertNotIn("secret-token-value", msg)
