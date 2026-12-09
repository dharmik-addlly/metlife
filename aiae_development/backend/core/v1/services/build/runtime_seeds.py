"""Read trusted manifests and lockfiles from the immutable worker image.

Reject model substitutions and preserve exact managed bytes.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from uuid import uuid4

from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.container_process import remove_container
from core.v1.services.build.schemas import BuildModel, BuildProject, ProjectFile
from core.v1.services.build.validation import validate_files
from model.api.v1.build_runtime import BuildRuntimeProfile


class RuntimeSeeds(BuildModel):
    """Persist only bounded text delivered by the immutable worker image."""

    files: list[ProjectFile]


async def runtime_seeds(
    profile: BuildRuntimeProfile | None, image_id: str, root: Path
) -> list[ProjectFile]:
    """Read only configured image paths; no host mounts, network or credentials."""
    if profile is None or not profile.managed_files:
        return []
    for target, source in profile.managed_files.items():
        ProjectFile(path=target, content="")
        if (
            not PurePosixPath(source).is_absolute()
            or ".." in PurePosixPath(source).parts
        ):
            raise ValueError("Managed file sources must be absolute image paths.")
    identity = hashlib.sha256(
        (image_id + json.dumps(profile.managed_files, sort_keys=True)).encode()
    ).hexdigest()
    path = root / "runtime-seeds" / (identity + ".json")
    if path.exists():
        value = RuntimeSeeds.model_validate_json(path.read_text())
    else:
        name = "aiae-runtime-seeds-" + uuid4().hex
        script = (
            "import json,pathlib,sys; mapping=json.loads(sys.argv[1]); "
            "assert sum(pathlib.Path(p).stat().st_size "
            "for p in mapping.values()) <= 1000000; "
            "print(json.dumps({'files':[{'path':k,"
            "'content':pathlib.Path(v).read_text()} "
            "for k,v in mapping.items()]}))"
        )
        process = await asyncio.create_subprocess_exec(
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--pull=never",
            "--network=none",
            "--read-only",
            "--memory=128m",
            "--pids-limit=32",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--entrypoint=python3",
            image_id,
            "-I",
            "-c",
            script,
            json.dumps(profile.managed_files),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(), timeout=30)
            if process.returncode or len(output) > 1_500_000:
                raise ValueError(
                    "Cannot read configured manifests from the provisioned image."
                )
            value = RuntimeSeeds.model_validate_json(output)
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
            await asyncio.shield(remove_container(name))
        save_snapshot(path, value)
    validate_files(value.files)
    if {file.path for file in value.files} != profile.managed_files.keys():
        raise ValueError("Runtime seed paths differ from operator policy.")
    return value.files


def attach_runtime_seeds(
    project: BuildProject,
    seeds: list[ProjectFile],
    *,
    repository_files: Sequence[ProjectFile] = (),
) -> BuildProject:
    """Attach image bytes, allowing only exact pinned repository files on import."""
    expected = {file.path: file for file in seeds}
    repository = {file.path: file for file in repository_files}
    for file in project.files:
        seed = expected.get(file.path)
        if seed is not None and file != seed and file != repository.get(file.path):
            raise ValueError(
                "Do not rewrite image-owned manifests or lockfiles: " + file.path
            )
    return project.model_copy(
        update={
            "files": [
                *[file for file in project.files if file.path not in expected],
                *seeds,
            ]
        }
    )


def prompt_project(project: BuildProject, *, number_lines: bool = False) -> str:
    """Keep full lock bytes in source evidence, using hashes in model context."""
    omitted = [
        file
        for file in project.files
        if file.path == "prototype.html"
        or PurePosixPath(file.path).name
        in {
            "package-lock.json",
            "uv.lock",
            "poetry.lock",
            "pnpm-lock.yaml",
            "yarn.lock",
        }
    ]
    hidden = {file.path for file in omitted}
    files = [file for file in project.files if file.path not in hidden]
    if number_lines:
        files = [
            file.model_copy(
                update={
                    "content": "\n".join(
                        f"{index}|{line}"
                        for index, line in enumerate(file.content.splitlines(), 1)
                    )
                }
            )
            for file in files
        ]
    source = project.model_copy(update={"files": files})
    return (
        source.model_dump_json()
        + "\nUnchanged host-preserved assets/locks (do not edit):\n"
        + json.dumps(
            [
                {
                    "path": file.path,
                    "sha256": hashlib.sha256(file.content.encode()).hexdigest(),
                }
                for file in omitted
            ]
        )
    )
