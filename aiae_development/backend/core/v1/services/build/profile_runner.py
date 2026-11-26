"""Execute provisioned toolchains using bounded disposable container storage.

Only dependency setup may use its configured network. Before checks the host detaches
that network; the same isolated project environment retains its installed packages.
"""

import asyncio
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from core.v1.services.build.container_process import remove_container, run_container
from core.v1.services.build.native_contract import (
    executed_acceptance_names,
    failed_acceptance_names,
    native_evidence,
    native_reports,
    profile_hash,
)
from core.v1.services.build.schemas import BuildCheck, BuildProject, VerificationSuite
from core.v1.services.build.validation import executor_identity, files_hash
from model.api.v1.build_runtime import BuildRuntimeProfile


class ProfileBuildRunner:
    """Run trusted profile commands without prescribing the application language."""

    def __init__(
        self, profile: BuildRuntimeProfile, image_id: str, timeout: int
    ) -> None:
        """Pin toolchain bytes, resource policy and the total attempt budget."""
        self.profile, self.image_id, self.timeout = profile, image_id, timeout

    async def check(
        self,
        project: BuildProject,
        verification: VerificationSuite,
        workspace: Path,
        attempt: int,
        *,
        negative_control: bool = False,
        case_ids: set[str] | None = None,
    ) -> BuildCheck:
        """Collect actual setup, build, native test and cleanup evidence."""
        selected = verification.model_copy(
            update={
                "cases": [
                    case
                    for case in verification.cases
                    if case_ids is None or case.test_id in case_ids
                ]
            }
        )
        if (
            not selected.cases
            or case_ids is not None
            and {c.test_id for c in selected.cases} != case_ids
        ):
            raise ValueError("Task checks require known, nonempty native case IDs.")
        if case_ids is not None and not self.profile.acceptance_filter_args:
            raise ValueError(
                "Task execution requires a provisioned native test selector."
            )
        base = workspace / f"attempt-{attempt}"
        base.mkdir(parents=True, exist_ok=False)
        for folder, files in (
            ("project", project.files),
            ("verification", verification.files),
        ):
            for file in files:
                target = base / folder / file.path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(file.content)
                target.chmod(0o755 if file.executable else 0o644)
        policy = base / "runtime.json"
        policy.write_text(self.profile.model_dump_json())
        policy.chmod(0o644)
        harness = base / "profile_harness.py"
        harness.write_bytes(Path(__file__).with_name("profile_harness.py").read_bytes())
        harness.chmod(0o644)
        name = "aiae-build-" + uuid4().hex
        started = perf_counter()
        log, exit_code, timed_out = "", 1, False
        commands = [("start", self.command(base, name))]
        controller = [
            "docker",
            "exec",
            name,
            self.profile.controller,
            "-I",
            "/profile_harness.py",
        ]
        commands.append(("setup", [*controller, "setup"]))
        if self.profile.dependency_network == "bridge":
            commands.append(
                (
                    "disconnect dependency network",
                    ["docker", "network", "disconnect", "bridge", name],
                )
            )
        commands.append(
            (
                "checks",
                [
                    *controller,
                    "probe"
                    if negative_control
                    else "task"
                    if case_ids is not None
                    else "checks",
                    *(
                        [case.test_name for case in selected.cases]
                        if negative_control or case_ids is not None
                        else []
                    ),
                ],
            )
        )
        try:
            for phase, command in commands:
                remaining = self.timeout - (perf_counter() - started)
                if remaining <= 0:
                    timed_out = True
                    break
                exit_code, timed_out, output = await run_container(
                    command, name, remaining, cleanup=False
                )
                log += f"\nPhase: {phase}\n" + output
                if timed_out or exit_code:
                    break
        finally:
            await asyncio.shield(remove_container(name))
        summary = dict(tests_run=0, failures=0, errors=1, skipped=0)
        reports = {}
        try:
            reports = native_reports(log)
            summary, reports = native_evidence(log, selected, self.profile)
        except ValueError as error:
            summary = getattr(error, "summary", summary)
            reports = getattr(error, "reports", reports)
            log += "\nNative evidence rejected: " + str(error)[:1500] + "\n"
            for path, content in reports.items():
                log += "\nAvailable report: " + path + "\n" + content[:6000] + "\n"
        log = "\n".join(
            line
            for line in log.splitlines()
            if not line.startswith(("AIAE_NATIVE_REPORT=",))
        )
        return BuildCheck(
            attempt=attempt,
            project_sha256=files_hash(project.files),
            verification_sha256=files_hash(verification.files),
            image_id=self.image_id,
            executor_sha256=executor_identity(),
            purpose="negative_control" if negative_control else "baseline",
            executed_test_ids=sorted(
                case.test_id
                for case in selected.cases
                if case.test_name in executed_acceptance_names(reports)
            ),
            runtime_id=self.profile.id,
            runtime_sha256=profile_hash(self.profile),
            test_reports=reports,
            failed_test_names=failed_acceptance_names(reports),
            exit_code=exit_code,
            timed_out=timed_out,
            log=log,
            latency_ms=int((perf_counter() - started) * 1000),
            **summary,
        )

    def command(self, base: Path, name: str) -> list[str]:
        """Start one non-root container with bounded executable project storage."""
        profile = self.profile
        command = [
            "docker",
            "run",
            "--rm",
            "--detach",
            "--init",
            "--name",
            name,
            "--pull=never",
            "--read-only",
            "--network=" + profile.dependency_network,
            f"--memory={profile.memory_mb}m",
            "--cpus=1",
            f"--pids-limit={profile.pids}",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            f"--tmpfs=/tmp:rw,nosuid,size={profile.tmp_mb * 1024 * 1024}",
            "--tmpfs=/work:rw,exec,nosuid,nodev,uid=65534,gid=65534,mode=0700,"
            f"size={profile.workspace_mb * 1024 * 1024}",
            "--entrypoint=" + profile.controller,
        ]
        for source, destination in (
            (base / "profile_harness.py", "/profile_harness.py"),
            (base / "runtime.json", "/runtime.json"),
            (base / "project", "/project"),
            (base / "verification", "/verification"),
        ):
            command.extend(
                [
                    "--mount",
                    f"type=bind,source={source.resolve()},target={destination},readonly",
                ]
            )
        return [*command, self.image_id, "-I", "/profile_harness.py", "idle"]
