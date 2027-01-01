"""Reuse one bounded developer container while keeping acceptance in fresh workers.

Keep installed dependencies between source edits, enforce configured command indices,
and remove the complete sandbox on timeout, cancellation or source-integrity failure.
"""

import asyncio
import hashlib
import json
import re
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from time import perf_counter
from uuid import uuid4

from pydantic import Field, JsonValue

from core.v1.services.agents.runtime.tools import (
    Action,
    Contract,
    Policy,
    Tool,
    ToolSession,
)
from core.v1.services.build.container_process import (
    _disk_io,
    remove_container,
    run_container,
)
from core.v1.services.build.profile_runner import ProfileBuildRunner
from core.v1.services.build.schemas import BuildProject
from core.v1.services.build.validation import files_hash
from model.api.v1.build_runtime import BuildRuntimeProfile, RuntimeCommand


def command_excerpt(output: str) -> str:
    """Keep each failed command observable even when the combined log is cropped."""
    if len(output) <= 1800:
        return output
    return output[:850] + "\n[command output cropped]\n" + output[-850:]


def lint_locations(lines: list[str], *, cwd: str = ".") -> dict[str, list[int]]:
    """Resolve compiler, linter and test sites before the transcript is cropped."""
    locations: dict[str, list[int]] = {}
    path = None
    count = 0
    for line in lines:
        if match := re.fullmatch(r"/work/project/(frontend/.+\.[jt]sx?)", line):
            path = match[1]
            continue
        if result := re.match(
            r"\s*(?:-->\s+)?(?P<path>[\w./@-]+\.(?:pyi?|[jt]sx?|mjs|cjs))"
            r"(?:\((\d{1,7}),\d+\):\s*error|:(\d{1,7})(?::\d+)?(?:\s*$|:\s*\S))",
            line,
        ):
            raw = result["path"]
            root = "/work/project/"
            if raw.startswith(root):
                file = raw.removeprefix(root)
            else:
                file = str(PurePosixPath(cwd or ".") / raw)
            if file.startswith("/") or ".." in PurePosixPath(file).parts:
                continue
            number = int(result[2] or result[3])
        elif path and (js := re.match(r"\s*(\d{1,7}):\d+\s+error\b", line)):
            file, number = path, int(js[1])
        else:
            continue
        if number < 1 or number in locations.setdefault(file, []):
            continue
        locations[file].append(number)
        count += 1
        if count == 32:
            break
    return locations


class DeveloperRun(Contract):
    """Bind execution to a validated copy of the requested snapshot and commands."""

    project: BuildProject
    indices: list[int]
    timeout: float = Field(gt=0, le=3600)
    diagnostics: list[RuntimeCommand]


class DeveloperReceipt(Contract):
    """Retain exact sandbox diagnostics including receipts for reused checks."""

    source_sha256: str
    exit_code: int
    timed_out: bool
    commands: list[dict[str, JsonValue]]
    diagnostics: list[dict[str, JsonValue]] | None = None
    output: str
    output_truncated: bool | None = None
    output_sha256: str | None = None
    latency_ms: int
    reused: bool | None = None


class CodingWorkspace:
    """Expose provisioned checks and allowed diagnostics in one task sandbox."""

    def __init__(self, profile: BuildRuntimeProfile, image_id: str, root: Path) -> None:
        """Pin runtime policy and allocate a unique per-task sandbox identity."""
        self.profile, self.image_id, self.root = profile, image_id, root
        self.name = "aiae-coding-" + uuid4().hex
        self._tools = ToolSession(
            [
                Tool(
                    Policy(
                        name="developer_check",
                        description="Run provisioned sandbox checks",
                        permission="developer.execute",
                        risk="execute",
                        seconds=3600,
                    ),
                    DeveloperRun,
                    DeveloperReceipt,
                    self._execute,
                    lambda _: frozenset({self.name}),
                )
            ],
            frozenset({"developer.execute"}),
            approve=self._authorize,
        )
        self.started = self.prepared = False
        self._startup: asyncio.Task[tuple[int, bool, str]] | None = None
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

    def prewarm(self, timeout: float) -> None:
        """Start only the pinned idle controller while the model is working."""
        if not self.started and self._startup is None:
            self._startup = asyncio.create_task(self._launch(timeout))

    async def _launch(self, timeout: float) -> tuple[int, bool, str]:
        """Keep application setup and commands behind the developer tool policy."""
        await _disk_io(self._prepare)
        self.started = True
        return await run_container(
            ProfileBuildRunner(
                self.profile, self.image_id, max(1, int(timeout))
            ).command(self.root, self.name),
            self.name,
            timeout,
            cleanup=False,
        )

    async def start(self, timeout: float) -> tuple[int, bool, str]:
        """Join an in-flight launch within the remaining developer check budget."""
        if self.started and self._startup is None:
            return 0, False, ""
        try:
            async with asyncio.timeout(timeout) as budget:
                if self._startup is not None:
                    try:
                        result = await self._startup
                    except OSError:
                        pass
                    else:
                        if not result[0] and not result[1]:
                            return result
                    # A failed speculative startup gets one ordinary launch.
                    self._startup = None
                    await self.close()
                    timeout = max(
                        0.01, budget.when() - asyncio.get_running_loop().time()
                    )
                return await self._launch(timeout)
        except TimeoutError:
            return 1, True, "Developer container startup timed out."
        finally:
            self._startup = None

    async def close(self) -> None:
        """Cleanup runs even when a model call or a developer command is cancelled."""
        if self._startup is not None:
            self._startup.cancel()
            await asyncio.gather(self._startup, return_exceptions=True)
            self._startup = None
        if self.started:
            await asyncio.shield(remove_container(self.name))
        self.started = self.prepared = False
        self._failed_quality_check = None

    def _stage(
        self,
        project: BuildProject,
        indices: list[int],
        diagnostics: list[RuntimeCommand],
    ) -> None:
        """Serialize only validated inputs to the sandbox mount."""
        source = self.root / "project"
        (source / "coding-input.json").write_text(
            json.dumps(
                {
                    "files": [f.model_dump() for f in project.files],
                    "commands": indices,
                    "diagnostics": [command.model_dump() for command in diagnostics],
                }
            )
        )

    def _prepare(self) -> None:
        """Create the fixed controller files before launching the container."""
        self.root.mkdir(parents=True, exist_ok=True)
        for folder in ("project", "verification"):
            (self.root / folder).mkdir(exist_ok=True)
        (self.root / "project" / "coding_harness.py").write_bytes(
            Path(__file__).with_name("coding_harness.py").read_bytes()
        )
        (self.root / "runtime.json").write_text(self.profile.model_dump_json())
        (self.root / "profile_harness.py").write_bytes(
            Path(__file__).with_name("profile_harness.py").read_bytes()
        )

    async def _invoke(
        self,
        project: BuildProject,
        indices: list[int],
        diagnostics: list[RuntimeCommand],
        timeout: float,
    ) -> tuple[int, bool, str, list[dict], list[dict]]:
        """Synchronize source and collect configured-command results."""
        await _disk_io(self._stage, project, indices, diagnostics)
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
            if line.startswith("AIAE_CODING_TEST_FAILURE="):
                try:
                    failure = json.loads(line.partition("=")[2])
                except ValueError:
                    failure = None
                if isinstance(failure, dict) and records and records[-1]["exit_code"]:
                    records[-1].setdefault("test_failures", []).append(failure)
                command_output.append(line)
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
                    command = self.profile.commands[record["index"]]
                    if sites := lint_locations(command_output, cwd=command.cwd):
                        record["lint_locations"] = sites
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
        action = Action(
            name="developer_check",
            arguments={
                "project": project.model_dump(mode="json"),
                "indices": indices,
                "timeout": timeout,
                "diagnostics": [
                    cmd.model_dump(mode="json") for cmd in diagnostics or ()
                ],
            },
        )
        (result,) = await self._tools.run([action])
        return result.output | {
            "tool_queue_ms": round(result.queue_ms, 3),
            "tool_execution_ms": round(result.execution_ms, 3),
        }

    async def _authorize(self, action: Action) -> bool:
        """Apply the operator's provisioned developer policy before container access."""
        indices = action.arguments["indices"]
        diagnostics = [
            RuntimeCommand.model_validate(row)
            for row in action.arguments["diagnostics"]
        ]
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
        return True

    async def _execute(self, request: DeveloperRun) -> dict:
        """Run the approved request under exclusive ownership of the warm container."""
        project, timeout = request.project, request.timeout
        indices, diagnostics = request.indices, request.diagnostics
        source_sha = files_hash(project.files)
        check_key = (source_sha, tuple(indices))
        cached = self._failed_quality_check
        if not diagnostics and cached and cached[0] == check_key:
            return cached[1] | {"reused": True, "latency_ms": 0}
        if cached and cached[0][0] == source_sha and not diagnostics:
            failed = {c["index"]: c for c in cached[1]["commands"] if c["exit_code"]}
            if set(indices) <= failed.keys():
                # Only echo measured failures. No successful check is inferred.
                output = "\n".join(failed[i].get("output_excerpt", "") for i in indices)
                return {
                    "source_sha256": source_sha,
                    "commands": [failed[i] for i in indices],
                    "exit_code": failed[indices[0]]["exit_code"],
                    "timed_out": False,
                    "latency_ms": 0,
                    "reused": True,
                    "diagnostics": [],
                    "output_sha256": hashlib.sha256(output.encode()).hexdigest(),
                    "output": output,
                }
        self._failed_quality_check = None
        start = perf_counter()
        records, diagnostic_records, log, code, expired = [], [], "", 0, False

        def remaining() -> float:
            """Apply one deadline to startup, setup, networking and commands."""
            return max(0.01, timeout - (perf_counter() - start))

        code, expired, log = await self.start(remaining())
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
        await _disk_io((self.root / f"command-{self.counter}.log").write_text, log)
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
