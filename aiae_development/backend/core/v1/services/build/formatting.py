"""Run the provisioned formatter in an isolated worker.

Preserve protected files, file identities and executable flags before hashing.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import uuid4

from pydantic import Field

from config.v1.build_config import RUNTIME_PROFILES_DIR
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.container_process import remove_container
from core.v1.services.build.python_layout import normalize_python_layout
from core.v1.services.build.runtime_seeds import RuntimeSeeds
from core.v1.services.build.schemas import BuildProject
from core.v1.services.build.validation import files_hash
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.errors import ProviderUnavailableError


class FormatAhead:
    """Overlap one isolated formatting and lint pass with the next coding turn."""

    def __init__(
        self, normalize: Callable[[BuildProject], Awaitable[BuildProject]]
    ) -> None:
        """Start with no pending snapshot or formatting task."""
        self.normalize = normalize
        self.pending: asyncio.Task[BuildProject] | None = None
        self.snapshot: BuildProject | None = None

    def prefetch(self, project: BuildProject) -> None:
        """Bound speculation to one saved patch at a time."""
        if self.pending is not None:
            if not self.pending.done() or project == self.snapshot:
                return
            if not self.pending.cancelled():
                self.pending.exception()
        self.snapshot = project.model_copy(deep=True)
        self.pending = asyncio.create_task(self.normalize(self.snapshot))

    async def __call__(self, project: BuildProject) -> BuildProject:
        """Only return a matching result. The caller still runs all formal checks."""
        if self.pending is not None and self.snapshot == project:
            task, self.pending, self.snapshot = self.pending, None, None
            return await task
        await self.close()
        return await self.normalize(project)

    async def close(self) -> None:
        """Discard stale diagnostics and stop any unpublished formatter."""
        if self.pending is not None:
            self.pending.cancel()
            await asyncio.gather(self.pending, return_exceptions=True)
            self.pending = self.snapshot = None


class FormattedSource(RuntimeSeeds):
    """Retain native lint feedback alongside normalized files and cache hits."""

    lint_errors: list[str] = Field(default_factory=list)


def _rejection(error: bytes) -> None:
    """Keep provider diagnostics identical for cold and warm formatting."""
    if b"heap out of memory" in error.lower():
        raise ProviderUnavailableError(
            "build_formatter_capacity",
            message="The formatter exceeded the selected runtime memory limit.",
        )
    raise ValueError(
        "Provisioned formatter rejected source: "
        + error.decode(errors="replace")[-1800:]
    )


class FormatterSession:
    """Keep one isolated, non-networked formatter alive for one build."""

    def __init__(self) -> None:
        """Allocate a private session and defer startup until the first command."""
        self.name = "aiae-source-format-" + uuid4().hex
        self.process = None
        self.command = None
        self.lock = asyncio.Lock()

    async def run(self, command: list[str], payload: bytes) -> bytes:
        """Read a single JSON response or discard the process on interruption."""
        async with self.lock:
            if self.process and self.command != command:
                await self.close()
            try:
                async with asyncio.timeout(60):
                    if self.process is None:
                        self.command = command
                        self.process = await asyncio.create_subprocess_exec(
                            *command,
                            "--worker",
                            stdin=asyncio.subprocess.PIPE,
                            stdout=asyncio.subprocess.PIPE,
                            stderr=asyncio.subprocess.PIPE,
                            limit=3_000_000,
                        )
                    process = self.process
                    process.stdin.write(payload + b"\n")
                    await process.stdin.drain()
                    output = await process.stdout.readline()
                    if not output.endswith(b"\n") or len(output) > 3_000_000:
                        _rejection(
                            await process.stderr.read(65536)
                            if not output
                            else b"Invalid formatter response"
                        )
                    return output
            except BaseException:
                await asyncio.shield(self.close())
                raise

    async def close(self) -> None:
        """Release the task-local process and all its source material."""
        process, self.process = self.process, None
        if process is None:
            return
        if process.returncode is None:
            process.kill()
        await remove_container(self.name)
        await process.wait()


async def format_project(
    project: BuildProject,
    profile: BuildRuntimeProfile | None,
    image_id: str,
    root: Path,
    *,
    validate_lint: bool = False,
    session: FormatterSession | None = None,
) -> BuildProject:
    """Formatting never counts as a passed check; native quality gates still run."""
    if profile is None or profile.formatter_entrypoint is None:
        return project
    protected_paths = frozenset((*profile.managed_files, "prototype.html"))
    mounts = []
    scripts = None
    if profile.id == "react-fastapi":
        project = normalize_python_layout(project, protected_paths)
        if profile.formatter_entrypoint == "/opt/aiae-fullstack/format_project.py":
            # Use the worker's trusted formatter with the pinned image's tools,
            # including installations provisioned before lint diagnostics existed.
            directory = RUNTIME_PROFILES_DIR.parents[4] / "dockerfiles/fullstack"
            scripts = hashlib.sha256()
            for filename in ("format_project.py", "format_project.mjs"):
                path = directory / filename
                scripts.update(hashlib.sha256(path.read_bytes()).digest())
                target = f"/opt/aiae-fullstack/{filename}"
                mounts.extend(
                    ["--mount", f"type=bind,src={path},dst={target},readonly"]
                )

    def cache_key(source_hash: str) -> str:
        """Bind normalized bytes to the exact formatter implementation and image."""
        return hashlib.sha256(
            (
                source_hash
                + image_id
                + profile.formatter_entrypoint
                + (scripts.hexdigest() if scripts else "")
            ).encode()
        ).hexdigest()

    key = cache_key(files_hash(project.files))
    path = root / "format-cache" / (key + ".json")
    cached = path.exists()
    if cached:
        value = FormattedSource.model_validate_json(path.read_bytes())
    else:
        worker = session if scripts is not None else None
        name = worker.name if worker else "aiae-source-format-" + uuid4().hex
        payload = {
            "files": [file.model_dump() for file in project.files],
            "protected_paths": [*profile.managed_files, "prototype.html"],
        }
        command = [
            "docker",
            "run",
            "--interactive",
            "--rm",
            "--name",
            name,
            "--pull=never",
            "--network=none",
            "--read-only",
            "--user=65534:65534",
            f"--memory={profile.memory_mb}m",
            "--pids-limit=64",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--tmpfs=/tmp:rw,size=64m",
            *(["--label", f"aiae.formatter={scripts.hexdigest()}"] if worker else []),
            *mounts,
            "--entrypoint=python3",
            image_id,
            "-I",
            profile.formatter_entrypoint,
        ]
        data = json.dumps(payload).encode()
        if worker:
            output = await worker.run(command, data)
        else:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                output, error = await asyncio.wait_for(
                    process.communicate(data), timeout=60
                )
                if process.returncode or len(output) > 3_000_000:
                    _rejection(error)
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                await asyncio.shield(remove_container(name))
        value = FormattedSource.model_validate_json(output)
    original = {file.path: file for file in project.files}
    if {file.path for file in value.files} != original.keys() or any(
        file.executable != original[file.path].executable
        or (file.path in protected_paths and file != original[file.path])
        for file in value.files
    ):
        raise ValueError(
            "Formatter changed file identity or a protected runtime asset."
        )
    normalized = project.model_copy(update={"files": value.files})
    if not cached:
        # Cache diagnostics with the formatted bytes even when validation
        # rejects them. A repeat must still surface the same lint errors.
        await asyncio.to_thread(save_snapshot, path, value)
        normalized_path = path.with_name(cache_key(files_hash(value.files)) + ".json")
        if normalized_path != path:
            await asyncio.to_thread(save_snapshot, normalized_path, value)
    if validate_lint and value.lint_errors:
        raise ValueError(
            "Native lint preflight:\n" + "\n".join(value.lint_errors)[:1800]
        )
    return normalized
