"""Reuse one bounded developer container while keeping acceptance in fresh workers.

Keep installed dependencies between source edits, enforce configured command indices,
and remove the complete sandbox on timeout, cancellation or source-integrity failure.
"""

import asyncio
import hashlib
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from core.v1.services.build.container_process import remove_container, run_container
from core.v1.services.build.profile_runner import ProfileBuildRunner
from core.v1.services.build.schemas import BuildProject
from core.v1.services.build.validation import files_hash
from model.api.v1.build_runtime import BuildRuntimeProfile


class CodingWorkspace:
    """Expose only provisioned commands in an isolated per-task environment."""

    def __init__(self, profile: BuildRuntimeProfile, image_id: str, root: Path) -> None:
        """Pin runtime policy and allocate a unique per-task sandbox identity."""
        self.profile, self.image_id, self.root = profile, image_id, root
        self.name = "aiae-coding-" + uuid4().hex
        self.started = self.prepared = False
        self.counter = max(
            (
                int(p.stem.removeprefix("command-"))
                for p in root.glob("command-*.log")
                if p.stem.removeprefix("command-").isdigit()
            ),
            default=0,
        )

    async def close(self) -> None:
        """Cleanup runs even when a model call or a developer command is cancelled."""
        if self.started:
            await asyncio.shield(remove_container(self.name))
        self.started = self.prepared = False

    async def _invoke(
        self, project: BuildProject, indices: list[int], timeout: float
    ) -> tuple[int, bool, str, list[dict]]:
        """Synchronize source and collect configured-command results."""
        source = self.root / "project"
        (source / "coding_harness.py").write_bytes(
            Path(__file__).with_name("coding_harness.py").read_bytes()
        )
        (source / "coding-input.json").write_text(
            json.dumps(
                {"files": [f.model_dump() for f in project.files], "commands": indices}
            )
        )
        command = [
            "docker",
            "exec",
            self.name,
            self.profile.controller,
            "-I",
            "/project/coding_harness.py",
            "/project/coding-input.json",
        ]
        try:
            code, expired, log = await run_container(
                command, self.name, timeout, cleanup=False
            )
        except BaseException:
            await self.close()
            raise
        records = []
        for line in log.splitlines():
            if not line.startswith("AIAE_CODING_COMMAND="):
                continue
            try:
                record = json.loads(line.partition("=")[2])
                if (
                    not isinstance(record, dict)
                    or len(records) >= len(indices)
                    or record.get("index") != indices[len(records)]
                    or type(record.get("exit_code")) is not int
                ):
                    raise ValueError("Unexpected command record")
                records.append(record)
            except ValueError:
                return 1, expired, log + "\nInvalid command evidence.", []
        if not code and (
            [r["index"] for r in records] != indices
            or any(r["exit_code"] for r in records)
        ):
            code = 1
        return code, expired, log, records

    async def execute(
        self, project: BuildProject, indices: list[int], timeout: float
    ) -> dict:
        """Reuse dependencies and detach setup networking before checks."""
        if not indices or len(indices) != len(set(indices)):
            raise ValueError("Choose distinct provisioned command indices.")
        if any(
            i < 0
            or i >= len(self.profile.commands)
            or self.profile.commands[i].stage == "acceptance"
            for i in indices
        ):
            raise ValueError("Coding commands must be provisioned developer commands.")
        start = perf_counter()
        records, log, code, expired = [], "", 0, False

        def remaining() -> float:
            """Apply one deadline to startup, setup, networking and commands."""
            return max(0.01, timeout - (perf_counter() - start))

        if not self.started:
            self.root.mkdir(parents=True, exist_ok=True)
            for folder in ("project", "verification"):
                (self.root / folder).mkdir(exist_ok=True)
            (self.root / "runtime.json").write_text(self.profile.model_dump_json())
            (self.root / "profile_harness.py").write_bytes(
                Path(__file__).with_name("profile_harness.py").read_bytes()
            )
            self.started = True
            code, expired, log = await run_container(
                ProfileBuildRunner(self.profile, self.image_id, int(timeout)).command(
                    self.root, self.name
                ),
                self.name,
                remaining(),
                cleanup=False,
            )
        setup = (
            [
                i
                for i, c in enumerate(self.profile.commands)
                if c.stage in {"setup", "install"}
            ]
            if not self.prepared
            else []
        )
        if not code and not expired and not self.prepared:
            if setup:
                code, expired, output, prepared = await self._invoke(
                    project, setup, remaining()
                )
                records.extend(prepared)
                log += output
            if not code and not expired:
                if self.profile.dependency_network == "bridge":
                    code, expired, output = await run_container(
                        ["docker", "network", "disconnect", "bridge", self.name],
                        self.name,
                        remaining(),
                        cleanup=False,
                    )
                    log += output
                self.prepared = code == 0 and not expired
        selected = [i for i in indices if i not in setup]
        if not code and not expired and selected:
            code, expired, output, checked = await self._invoke(
                project, selected, remaining()
            )
            records.extend(checked)
            log += output
        self.counter += 1
        (self.root / f"command-{self.counter}.log").write_text(log)
        if (
            expired
            or not records
            or any(
                text in log
                for text in (
                    "Command-side edits rejected",
                    "Execution output exceeded",
                    "Invalid command evidence",
                )
            )
            or code
            and not self.prepared
        ):
            await self.close()
        return {
            "source_sha256": files_hash(project.files),
            "exit_code": code,
            "timed_out": expired,
            "commands": records,
            "output": log[-12000:],
            "output_truncated": len(log) > 12000,
            "output_sha256": hashlib.sha256(log.encode()).hexdigest(),
            "latency_ms": int((perf_counter() - start) * 1000),
        }
