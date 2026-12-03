"""Reuse one bounded developer container while keeping acceptance in fresh workers.

Keep installed dependencies between source edits, enforce configured command indices,
and remove the complete sandbox on timeout, cancellation or source-integrity failure.
"""

import asyncio
import hashlib
import json
from fnmatch import fnmatchcase
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from core.v1.services.build.container_process import remove_container, run_container
from core.v1.services.build.profile_runner import ProfileBuildRunner
from core.v1.services.build.schemas import BuildProject
from core.v1.services.build.validation import files_hash
from model.api.v1.build_runtime import BuildRuntimeProfile, RuntimeCommand


def command_excerpt(output: str) -> str:
    """Keep each failed command observable even when the combined log is cropped."""
    if len(output) <= 1800:
        return output
    return output[:850] + "\n[command output cropped]\n" + output[-850:]


class CodingWorkspace:
    """Expose provisioned checks and allowed diagnostics in one task sandbox."""

    def __init__(self, profile: BuildRuntimeProfile, image_id: str, root: Path) -> None:
        """Pin runtime policy and allocate a unique per-task sandbox identity."""
        self.profile, self.image_id, self.root = profile, image_id, root
        self.name = "aiae-coding-" + uuid4().hex
        self.started = self.prepared = False
        self._failed_quality_check: tuple[tuple[str, tuple[int, ...]], dict] | None = (
            None
        )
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
        self._failed_quality_check = None

    async def _invoke(
        self,
        project: BuildProject,
        indices: list[int],
        diagnostics: list[RuntimeCommand],
        timeout: float,
    ) -> tuple[int, bool, str, list[dict], list[dict]]:
        """Synchronize source and collect configured-command results."""
        source = self.root / "project"
        (source / "coding_harness.py").write_bytes(
            Path(__file__).with_name("coding_harness.py").read_bytes()
        )
        (source / "coding-input.json").write_text(
            json.dumps(
                {
                    "files": [f.model_dump() for f in project.files],
                    "commands": indices,
                    "diagnostics": [command.model_dump() for command in diagnostics],
                }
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
        records, diagnostic_records = [], []
        command_output = []
        for line in log.splitlines():
            if line.startswith("AIAE_CODING_DIAGNOSTIC="):
                try:
                    record = json.loads(line.partition("=")[2])
                    if (
                        not isinstance(record, dict)
                        or len(diagnostic_records) >= len(diagnostics)
                        or record.get("offset") != len(diagnostic_records)
                        or type(record.get("exit_code")) is not int
                    ):
                        raise ValueError("Unexpected diagnostic record")
                    if record["exit_code"]:
                        record["output_excerpt"] = command_excerpt(
                            "\n".join(command_output)
                        )
                    command_output.clear()
                    diagnostic_records.append(record)
                except ValueError:
                    return 1, expired, log + "\nInvalid diagnostic evidence.", [], []
                continue
            if not line.startswith("AIAE_CODING_COMMAND="):
                command_output.append(line)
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
                if record["exit_code"]:
                    record["output_excerpt"] = command_excerpt(
                        "\n".join(command_output)
                    )
                command_output.clear()
                records.append(record)
            except ValueError:
                return 1, expired, log + "\nInvalid command evidence.", [], []
        if not code and (
            [r["index"] for r in records] != indices
            or any(r["exit_code"] for r in records)
            or len(diagnostic_records) != len(diagnostics)
            or any(r["exit_code"] for r in diagnostic_records)
        ):
            code = 1
        return code, expired, log, records, diagnostic_records

    async def execute(
        self,
        project: BuildProject,
        indices: list[int],
        timeout: float,
        *,
        diagnostics: list[RuntimeCommand] | None = None,
    ) -> dict:
        """Reuse dependencies and detach setup networking before checks."""
        diagnostics = diagnostics or []
        if (not indices and not diagnostics) or len(indices) != len(set(indices)):
            raise ValueError("Choose distinct provisioned command indices.")
        if any(
            i < 0
            or i >= len(self.profile.commands)
            or self.profile.commands[i].stage == "acceptance"
            for i in indices
        ):
            raise ValueError("Coding commands must be provisioned developer commands.")
        if diagnostics and (
            len(diagnostics) > 4
            or not self.profile.allow_project_commands
            or any(
                command.stage in {"setup", "install", "acceptance"}
                or not any(
                    fnmatchcase(command.argv[0], pattern)
                    for pattern in self.profile.allowed_executables
                )
                for command in diagnostics
            )
        ):
            raise ValueError(
                "Diagnostic command is outside the provisioned tool policy."
            )
        source_sha = files_hash(project.files)
        check_key = (source_sha, tuple(indices))
        cached = self._failed_quality_check
        if not diagnostics and cached and cached[0] == check_key:
            return cached[1] | {"reused": True, "latency_ms": 0}
        self._failed_quality_check = None
        start = perf_counter()
        records, diagnostic_records, log, code, expired = [], [], "", 0, False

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
                code, expired, output, prepared, _ = await self._invoke(
                    project, setup, [], remaining()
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
        if not code and not expired and (selected or diagnostics):
            code, expired, output, checked, diagnostic_records = await self._invoke(
                project, selected, diagnostics, remaining()
            )
            records.extend(checked)
            log += output
        self.counter += 1
        (self.root / f"command-{self.counter}.log").write_text(log)
        if (
            expired
            or not (records or diagnostic_records)
            or any(
                text in log
                for text in (
                    "Command-side edits rejected",
                    "Execution output exceeded",
                    "Invalid command evidence",
                    "Invalid diagnostic evidence",
                )
            )
            or (code and not self.prepared)
        ):
            await self.close()
        result = {
            "source_sha256": source_sha,
            "exit_code": code,
            "timed_out": expired,
            "commands": records,
            "diagnostics": diagnostic_records,
            "output": log[-12000:],
            "output_truncated": len(log) > 12000,
            "output_sha256": hashlib.sha256(log.encode()).hexdigest(),
            "latency_ms": int((perf_counter() - start) * 1000),
        }
        failed_stages = {
            self.profile.commands[record["index"]].stage
            for record in records
            if record["exit_code"]
        }
        setup_requested = any(
            self.profile.commands[index].stage in {"setup", "install"}
            for index in indices
        )
        if (
            self.prepared
            and not diagnostics
            and not setup_requested
            and failed_stages
            and failed_stages <= {"lint", "typecheck"}
        ):
            self._failed_quality_check = check_key, result
        return result
