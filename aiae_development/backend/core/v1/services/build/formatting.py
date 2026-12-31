"""Run the provisioned formatter in an isolated worker.

Preserve protected files, file identities and executable flags before hashing.
"""

from __future__ import annotations

import asyncio
import hashlib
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


class FormattedSource(RuntimeSeeds):
    """Retain native lint feedback alongside normalized files and cache hits."""

    lint_errors: list[str] = Field(default_factory=list)


async def format_project(
    project: BuildProject,
    profile: BuildRuntimeProfile | None,
    image_id: str,
    root: Path,
    *,
    validate_lint: bool = False,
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
        import json

        name = "aiae-source-format-" + uuid4().hex
        payload = {
            "files": [file.model_dump() for file in project.files],
            "protected_paths": [*profile.managed_files, "prototype.html"],
        }
        process = await asyncio.create_subprocess_exec(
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
            *mounts,
            "--entrypoint=python3",
            image_id,
            "-I",
            profile.formatter_entrypoint,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            output, error = await asyncio.wait_for(
                process.communicate(json.dumps(payload).encode()), timeout=60
            )
            if process.returncode or len(output) > 3_000_000:
                if b"heap out of memory" in error.lower():
                    raise ProviderUnavailableError(
                        "build_formatter_capacity",
                        message=(
                            "The worker ran out of formatter memory at the selected "
                            f"runtime limit of {profile.memory_mb} MiB."
                        ),
                    )
                raise ValueError(
                    "Provisioned formatter rejected source: "
                    + error.decode(errors="replace")[-1800:]
                )
            value = FormattedSource.model_validate_json(output)
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
            await asyncio.shield(remove_container(name))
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
    if validate_lint and value.lint_errors:
        raise ValueError(
            "Native lint preflight:\n" + "\n".join(value.lint_errors)[:1800]
        )
    if cached:
        return normalized
    # Normalization is idempotent. Validation and later unchanged checks must not
    # launch another formatter container for the already normalized source.
    await asyncio.to_thread(save_snapshot, path, value)
    normalized_path = path.with_name(cache_key(files_hash(value.files)) + ".json")
    if normalized_path != path:
        await asyncio.to_thread(save_snapshot, normalized_path, value)
    return normalized
