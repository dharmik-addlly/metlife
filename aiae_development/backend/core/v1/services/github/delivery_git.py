"""Publish an exact tested snapshot through isolated Git operations.

Keep credentials out of source, command output and repository URLs.
"""

import os
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from core.v1.integrations.github.client import GitHubUnavailableError
from core.v1.services.build.schemas import BuildProject
from core.v1.services.build.validation import files_hash, validate_files
from core.v1.services.code_change.repository_utils import git_bytes
from utils.v1.errors import ConflictError


async def publish_snapshot(
    project: BuildProject,
    repository: str,
    branch: str,
    token: str,
    expected_base: str | None,
    default_branch: str | None,
    *,
    commit_text: str | None = None,
    replace_base: bool = False,
    allowed_removals: frozenset[str] = frozenset(),
) -> dict[str, str | bool]:
    """Create development if absent, then a new feature without checkout or force."""
    if replace_base and not expected_base:
        raise ConflictError("Replacement requires its approved, pinned base commit.")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ConflictError("Invalid bound repository.")
    if (
        not (
            re.fullmatch(r"feature/aiae-[0-9a-f-]{36}", branch)
            or re.fullmatch(
                r"feature/(?:task-[0-9]{3,}|build)-[a-z0-9]+(?:-[a-z0-9]+)*-[0-9a-f]{8}",
                branch,
            )
        )
        or len(branch) > 140
    ):
        raise ConflictError("Invalid delivery feature branch.")
    validate_files(project.files)
    forbidden_parts = {
        ".data",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
        ".venv",
        "venv",
        "node_modules",
    }
    if any(
        token in file.content
        or Path(file.path).suffix.lower() in {".db", ".sqlite", ".sqlite3", ".pyc"}
        or bool(set(Path(file.path).parts) & forbidden_parts)
        for file in project.files
    ):
        raise ConflictError(
            "Source contains a credential or runtime asset; refusing delivery."
        )
    source_hash = files_hash(project.files)
    with TemporaryDirectory(prefix="aiae-delivery-") as directory:
        root = Path(directory)
        askpass = root / "askpass.py"
        askpass.write_text(
            f"#!{sys.executable}\nimport os,sys\n"
            "print('x-access-token' if 'username' in sys.argv[1].lower() "
            "else os.environ['AIAE_DELIVERY_TOKEN'])\n"
        )
        askpass.chmod(0o700)
        repo = root / "repository"
        repo.mkdir()
        environment = {
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ASKPASS": str(askpass),
            "AIAE_DELIVERY_TOKEN": token,
            "GIT_AUTHOR_NAME": "AIAE",
            "GIT_COMMITTER_NAME": "AIAE",
            "GIT_AUTHOR_EMAIL": "aiae@example.invalid",
            "GIT_COMMITTER_EMAIL": "aiae@example.invalid",
            "GIT_LFS_SKIP_SMUDGE": "1",
        }

        async def git(*args: str, data: bytes | None = None) -> str:
            """Run isolated Git operations with credentials supplied outside the URL."""
            try:
                value = await git_bytes(
                    "-c",
                    "credential.helper=",
                    "-c",
                    "core.hooksPath=" + os.devnull,
                    "-c",
                    "http.followRedirects=false",
                    *args,
                    cwd=repo,
                    timeout=60,
                    input_data=data,
                    environment=environment,
                )
                return value.decode().strip()
            except ConflictError as error:
                if isinstance(error.__cause__, TimeoutError):
                    raise GitHubUnavailableError(reason="timeout") from error
                # Git may echo a credential helper or remote failure. Never forward it.
                detail = str(error).lower()
                if "workflow" in detail and (
                    "personal access token" in detail
                    or "scope" in detail
                    or "permission" in detail
                    or "refusing to allow" in detail
                ):
                    raise ConflictError(
                        "Git delivery could not push .github/workflows/ci.yml. "
                        "Reconnect GitHub with the 'workflow' PAT scope "
                        "(or GitHub App workflows: write permission) and retry."
                    ) from error
                raise ConflictError(
                    "Git delivery failed; verify repository access and retry."
                ) from error

        await git("init", "--bare", "--template=")
        await git(
            "remote", "add", "origin", "https://github.com/" + repository + ".git"
        )
        heads = dict(
            (parts[1].removeprefix("refs/heads/"), parts[0])
            for line in (await git("ls-remote", "--heads", "origin")).splitlines()
            if len(parts := line.split()) == 2
        )
        created = "development" not in heads
        protected = {
            key: value
            for key, value in heads.items()
            if key not in {"development", branch}
        }
        if created:
            if expected_base:
                raise ConflictError(
                    "Development was removed; reconnect before delivery."
                )
            base = heads.get(default_branch)
            if base:
                await git("fetch", "--quiet", "origin", base)
            else:
                if heads:
                    raise ConflictError(
                        "Cannot identify the repository's default baseline."
                    )
                tree = await git("mktree", data=b"")
                base = await git(
                    "commit-tree", tree, "-m", "Initialize AIAE development"
                )
            await git("push", "--quiet", "origin", base + ":refs/heads/development")
            heads["development"] = base
        base = expected_base or heads["development"]
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", base):
            raise ConflictError("Invalid repository baseline identity.")
        if branch not in heads and heads["development"] != base:
            raise ConflictError(
                "Development changed; integrate and retest before publishing."
            )
        await git("fetch", "--quiet", "origin", base)
        baseline_paths = set(
            (await git("ls-tree", "-r", "--name-only", base)).splitlines()
        )
        project_paths = {file.path for file in project.files}
        untested = baseline_paths - project_paths - {".gitignore"} - allowed_removals
        if untested and not replace_base:
            raise ConflictError(
                "Development contains files outside the tested application snapshot; "
                "analyze, integrate and retest before delivery: "
                + ", ".join(sorted(untested))
            )
        removed = (
            sorted((baseline_paths & allowed_removals) - project_paths)
            if not replace_base
            else []
        )
        await git("read-tree", "--empty" if replace_base or removed else base)
        # Use private numbered inputs so project paths never become filesystem
        # destinations or command arguments. Git hashes the exact bytes in order.
        blobs = root / "blobs"
        blobs.mkdir()
        names = []
        for index, file in enumerate(project.files):
            (blobs / str(index)).write_bytes(file.content.encode())
            names.append(f"../blobs/{index}\n")
        hashes = (
            await git(
                "hash-object",
                "-w",
                "--no-filters",
                "--stdin-paths",
                data="".join(names).encode(),
            )
        ).splitlines()
        if len(hashes) != len(project.files):
            raise ConflictError("Git did not return a blob for every tested file.")
        entries = bytearray()
        if (
            removed
            and ".gitignore" in baseline_paths
            and ".gitignore" not in project_paths
        ):
            kept = (await git("ls-tree", "-z", base, "--", ".gitignore")).rstrip("\0")
            if kept:
                entries.extend(kept.encode() + b"\0")
        for file, blob in zip(project.files, hashes, strict=True):
            mode = "100755" if file.executable else "100644"
            entries.extend(f"{mode} {blob}\t{file.path}\0".encode())
        await git("update-index", "--add", "-z", "--index-info", data=bytes(entries))
        tree = await git("write-tree")
        message = commit_text or "AIAE source " + source_hash + "\n"
        if branch in heads:
            head = heads[branch]
            await git("fetch", "--quiet", "origin", head)
            if (
                await git("show", "-s", "--format=%T", head) != tree
                or await git("show", "-s", "--format=%P", head) != base
                or await git("show", "-s", "--format=%B", head) != message.strip()
            ):
                raise ConflictError(
                    "Existing feature differs from tested source; refusing overwrite."
                )
        else:
            head = await git("commit-tree", tree, "-p", base, data=message.encode())
            await git("push", "--quiet", "origin", head + ":refs/heads/" + branch)
        after = dict(
            (parts[1].removeprefix("refs/heads/"), parts[0])
            for line in (await git("ls-remote", "--heads", "origin")).splitlines()
            if len(parts := line.split()) == 2
        )
        unchanged = protected == {
            key: value
            for key, value in after.items()
            if key not in {"development", branch}
        }
        if after.get(branch) != head or not unchanged:
            raise ConflictError(
                "Remote branches changed during delivery; inspect and retry."
            )
        return {
            "base_sha": base,
            "head_sha": head,
            "development_created": created,
            "source_sha256": source_hash,
            "source_policy_passed": True,
            "other_refs_unchanged": unchanged,
        }
