"""Schedule earlier feedback while preserving independent acceptance evidence.

Order acceptance cases by change impact and reuse only measured developer work
inside the issuing tool session. An inherited result cannot satisfy finish checks.
"""

import json
from functools import cache

from config.v1.build_config import RUNTIME_PROFILES_DIR
from core.v1.services.build.coding_contracts import CodingTurn
from core.v1.services.build.coding_workspace import CodingWorkspace
from core.v1.services.build.schemas import BuildProject, VerificationSuite
from core.v1.services.build.validation import files_hash
from core.v1.services.telemetry.observations import record_build_reuse
from model.api.v1.build_runtime import BuildRuntimeProfile


def affected_cases(
    project: BuildProject,
    previous: BuildProject | None,
    verification: VerificationSuite,
    assigned: set[str],
    active: set[str],
) -> tuple[str, ...]:
    """Run the new task first, then impacted requirements. Never filter the suite."""
    if not previous:
        return tuple(
            case.test_name for case in verification.cases if case.test_id in active
        )
    old = {f.path: f for f in previous.files}
    new = {f.path: f for f in project.files}
    changed = {p for p in old.keys() | new.keys() if old.get(p) != new.get(p)}
    requirements = {
        req
        for task in (*project.tasks, *previous.tasks)
        if changed.intersection(task.paths)
        for req in task.requirement_ids
    }
    direct, related = [], []
    for case in verification.cases:
        if case.test_id not in active:
            continue
        if case.test_id in assigned:
            direct.append(case.test_name)
        elif requirements.intersection(case.requirement_ids):
            related.append(case.test_name)
    return tuple(direct + related)


@cache
def _component_linters() -> dict[tuple[str, tuple[str, ...]], str]:
    """Only trust exact component-local commands from built-in React/FastAPI."""
    path = RUNTIME_PROFILES_DIR / "react-fastapi.json"
    profile = json.loads(path.read_text())[0]
    commands = {}
    for cmd in profile["commands"]:
        stage, cwd, argv = cmd["stage"], cmd["cwd"], cmd["argv"]
        if stage not in {"lint", "typecheck"}:
            continue
        key = cwd, tuple(argv)
        if cwd == "frontend" and (
            argv[-1] == "src"
            or (
                stage == "typecheck"
                and len(argv) > 1
                and argv[1].endswith("typescript/bin/tsc")
            )
        ):
            commands[key] = "backend/"
        elif cwd == "." and (
            (argv[0] == "ruff" and "--isolated" in argv)
            or (
                stage == "typecheck"
                and argv[0].endswith("/mypy")
                and len(argv) > 3
                and all(arg.startswith("backend/") for arg in argv[3:])
            )
        ):
            commands[key] = "frontend/"
    return commands


class DeveloperChecks:
    """Reuse measured passes within one live tool session. Finish always runs fresh."""

    def __init__(self, profile: BuildRuntimeProfile) -> None:
        """Identify required commands and independently reusable lint checks."""
        self.required = {
            i
            for i, cmd in enumerate(profile.commands)
            if cmd.stage not in {"setup", "install", "acceptance"}
        }
        self.quality = {
            i
            for i, cmd in enumerate(profile.commands)
            if cmd.stage in {"lint", "typecheck"}
        }
        self.setup = [
            i
            for i, cmd in enumerate(profile.commands)
            if cmd.stage in {"setup", "install"}
        ]
        self.independent = {
            i: root
            for i, cmd in enumerate(profile.commands)
            if profile.id == "react-fastapi"
            and cmd.stage in {"lint", "typecheck"}
            and (root := _component_linters().get((cmd.cwd, tuple(cmd.argv))))
        }
        self.batches: dict[tuple[str, tuple[int, ...]], int] = {}
        self.static: dict[int, tuple[str, int]] = {}
        self.deferred: dict[int, str] = {}

    def finish_commands(self, source: str, requested: list[int]) -> list[int]:
        """Include any deferred lint that still needs an exact-source receipt."""
        missing = sorted(
            i
            for i, sha in self.deferred.items()
            if sha == source and i not in requested
        )
        return [*missing, *requested]

    async def run(
        self,
        workspace: CodingWorkspace,
        project: BuildProject,
        turn: CodingTurn,
        timeout: float,
        sequence: int,
    ) -> dict:
        """Run requested checks and record reusable passes for this source."""
        indices = turn.commands
        if (
            turn.diagnostics
            or not set(indices) <= self.required
            or len(indices) != len(set(indices))
        ):
            self.batches.clear()
            self.static.clear()
            options = {"diagnostics": turn.diagnostics} if turn.diagnostics else {}
            return {
                "execution": await workspace.execute(
                    project, indices, timeout, **options
                )
            }

        source = files_hash(project.files)
        key = source, tuple(indices)
        if turn.decision == "continue" and key in self.batches:
            record_build_reuse("developer_checks", test_execution=True)
            return {"previous_passing_check": self.batches[key]}
        fingerprints = {
            root: files_hash([f for f in project.files if not f.path.startswith(root)])
            for root in {self.independent[i] for i in indices if i in self.independent}
        }
        reused = {
            i: self.static[i][1]
            for i in indices
            if turn.decision == "continue"
            and i in self.static
            and self.static[i][0] == fingerprints[self.independent[i]]
        }
        selected = [i for i in indices if i not in reused]
        self.deferred.update(dict.fromkeys(reused, source))
        observed = {"reused_lint_steps": reused} if reused else {}
        if not selected:
            if reused:
                record_build_reuse("developer_checks", test_execution=True)
            return observed
        check = await workspace.execute(project, selected, timeout)
        observed["execution"] = check
        # A cold workspace prepends setup receipts to its first requested batch.
        records = check["commands"]
        setup = records[: len(self.setup)]
        if [c["index"] for c in setup] == self.setup and not any(
            c["exit_code"] for c in setup
        ):
            records = records[len(self.setup) :]
        passed = {c["index"] for c in records if c["exit_code"] == 0}
        if (
            check.get("source_sha256") != source
            or check.get("timed_out") is not False
            or [c["index"] for c in records] != selected
            or check.get("reused")
        ):
            self.batches.clear()
            self.static.clear()
            return observed
        if check["exit_code"] != 0 or not set(selected) <= passed:
            self.batches.clear()
            self.static.clear()
            # A failed lint in one component does not invalidate a measured
            # pass in the other. Finish still requires a fresh complete run.
            if set(selected) <= self.quality and passed != set(selected):
                for i in passed & self.independent.keys():
                    self.static[i] = fingerprints[self.independent[i]], sequence
            return observed
        # Only actual executions count towards finish.
        self.batches = {
            batch: step
            for batch, step in self.batches.items()
            if batch[0] == source and set(batch[1]) <= set(selected)
        }
        self.batches[source, tuple(selected)] = sequence
        for i in selected:
            self.deferred.pop(i, None)
            if i in self.independent:
                self.static[i] = fingerprints[self.independent[i]], sequence
        return observed
