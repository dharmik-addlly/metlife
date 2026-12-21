"""Execute provisioned toolchains using bounded disposable container storage.

Only dependency setup may use its configured network. Before checks the host detaches
that network; the same isolated project environment retains its installed packages.
"""

import asyncio
import hashlib
import json
from pathlib import Path
from secrets import token_urlsafe
from time import perf_counter
from typing import Literal
from uuid import uuid4
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from core.v1.services.build.container_process import remove_container, run_container
from core.v1.services.build.native_contract import (
    executed_acceptance_names,
    failed_acceptance_names,
    native_evidence,
    native_reports,
    profile_hash,
)
from core.v1.services.build.profile_harness import ACCEPTANCE_ADMIN_KEYS
from core.v1.services.build.schemas import BuildCheck, BuildProject, VerificationSuite
from core.v1.services.build.validation import executor_identity, files_hash
from model.api.v1.build_runtime import BuildRuntimeProfile


class ProfileBuildRunner:
    """Run trusted profile commands without prescribing the application language."""

    def __init__(
        self,
        profile: BuildRuntimeProfile,
        image_id: str,
        timeout: int,
        *,
        visual_review: bool = False,
    ) -> None:
        """Pin toolchain bytes, resource policy and the total attempt budget."""
        self.profile, self.image_id, self.timeout = profile, image_id, timeout
        self.visual_review = visual_review

    async def check(
        self,
        project: BuildProject,
        verification: VerificationSuite,
        workspace: Path,
        attempt: int,
        *,
        negative_control: bool = False,
        case_ids: set[str] | None = None,
        priority_cases: tuple[str, ...] = (),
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
        isolated = bool(self.profile.acceptance_server)
        developer_reports = base / "developer-reports"
        if isolated:
            developer_reports.mkdir()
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
        runtime = self.profile
        if isolated:
            # Only the disposable app and verifier share these credentials.
            fixtures = {}
            if "JWT_SECRET" in runtime.environment:
                fixtures["JWT_SECRET"] = token_urlsafe(40)
            if runtime.id == "react-fastapi":
                email_key, password_key = ACCEPTANCE_ADMIN_KEYS
                fixtures[email_key] = "aiae-acceptance-admin@example.com"
                fixtures[password_key] = "Qa9-" + token_urlsafe(32)
            runtime = runtime.model_copy(
                update={"environment": runtime.environment | fixtures}
            )
        policy.write_text(runtime.model_dump_json())
        policy.chmod(0o644)
        harness = base / "profile_harness.py"
        harness.write_bytes(Path(__file__).with_name("profile_harness.py").read_bytes())
        harness.chmod(0o644)
        name = "aiae-build-" + uuid4().hex
        verification_sha = files_hash(verification.files)
        executor_sha = executor_identity()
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
        verifier_name = name + "-verify"
        preflight_name = name + "-imports"
        import_key = hashlib.sha256(
            f"{self.image_id}:{self.profile.controller}:{executor_sha}:{verification_sha}".encode()
        ).hexdigest()
        imports_checked = workspace / f"verifier-imports-{import_key}"
        if isolated:
            if not imports_checked.is_file():
                commands.insert(
                    0,
                    (
                        "verification preflight",
                        self.verifier_command(
                            base, None, preflight_name, [], phase="verify_imports"
                        ),
                    ),
                )
            commands.extend(
                [
                    (
                        "start candidate HTTP server",
                        [
                            "docker",
                            "exec",
                            name,
                            self.profile.controller,
                            "-I",
                            "/profile_harness.py",
                            "start_acceptance",
                        ],
                    ),
                    (
                        "independent acceptance",
                        self.verifier_command(
                            base,
                            name,
                            verifier_name,
                            [case.test_name for case in selected.cases]
                            if negative_control or case_ids is not None
                            else [],
                            phase="verify_probe" if negative_control else "verify",
                            priority_cases=priority_cases
                            if not negative_control
                            else (),
                        ),
                    ),
                ]
            )
        try:
            for phase, command in commands:
                remaining = self.timeout - (perf_counter() - started)
                if remaining <= 0:
                    timed_out = True
                    break
                preflight = phase == "verification preflight"
                verifying = phase == "independent acceptance"
                container = (
                    preflight_name
                    if preflight
                    else verifier_name
                    if verifying
                    else name
                )
                exit_code, timed_out, output = await run_container(
                    command,
                    container,
                    remaining,
                    cleanup=preflight or verifying,
                )
                if isolated and not (preflight or verifying):
                    output = "\n".join(
                        line
                        for line in output.splitlines()
                        if _candidate_log_line(line, phase)
                    )
                log += f"\nPhase: {phase}\n" + output
                if timed_out or exit_code:
                    break
                if preflight:
                    imports_checked.touch()
                if isolated and phase == "checks":
                    _write_developer_results(
                        developer_reports, output, self.profile.developer_reports
                    )
            if (
                exit_code == 0
                and not timed_out
                and not negative_control
                and self.visual_review
                and self.profile.id in {"react-fastapi", "python-browser"}
                and (base / "project" / "prototype.html").is_file()
            ):
                remaining = self.timeout - (perf_counter() - started)
                if remaining > 0:
                    visual_name = name + "-visual" if isolated else name
                    visual_command = (
                        self.verifier_command(
                            base, name, visual_name, [], phase="visual_verify"
                        )
                        if isolated
                        else [
                            "docker",
                            "exec",
                            name,
                            "/work/venv/bin/python",
                            "-I",
                            "/profile_harness.py",
                            "visual",
                        ]
                    )
                    visual_exit, visual_timeout, output = await run_container(
                        visual_command,
                        visual_name,
                        min(20, remaining),
                        cleanup=isolated,
                    )
                    if not visual_exit and not visual_timeout:
                        try:
                            pairs = json.loads(output)
                        except ValueError:
                            log += "\nVisual review output was unavailable.\n"
                        else:
                            (base / "visual-review.json").write_text(
                                json.dumps(
                                    {
                                        "project_sha256": files_hash(project.files),
                                        "pairs": pairs,
                                    }
                                )
                            )
                    else:
                        log += (
                            "\nVisual review capture was unavailable.\n"
                            + output[-1600:]
                        )
        finally:
            await asyncio.shield(remove_container(name))
        summary = dict(tests_run=0, failures=0, errors=1, skipped=0)
        reports = {}
        if phase != "verification preflight":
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
            verification_sha256=verification_sha,
            image_id=self.image_id,
            executor_sha256=executor_sha,
            purpose="negative_control" if negative_control else "baseline",
            executed_test_ids=sorted(
                case.test_id
                for case in selected.cases
                if case.test_name in executed_acceptance_names(reports)
            ),
            runtime_id=self.profile.id,
            runtime_sha256=profile_hash(self.profile),
            acceptance_boundary="isolated_http" if isolated else "in_process",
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
        mounts = [
            (base / "profile_harness.py", "/profile_harness.py"),
            (base / "runtime.json", "/runtime.json"),
            (base / "project", "/project"),
        ]
        if not profile.acceptance_server:
            mounts.append((base / "verification", "/verification"))
        for source, destination in mounts:
            command.extend(_read_only_mount(source, destination))
        return [*command, self.image_id, "-I", "/profile_harness.py", "idle"]

    def verifier_command(
        self,
        base: Path,
        candidate_name: str | None,
        name: str,
        selected: list[str],
        *,
        phase: Literal[
            "verify", "verify_probe", "visual_verify", "verify_imports"
        ] = "verify",
        priority_cases: tuple[str, ...] = (),
    ) -> list[str]:
        """Start a read-only verifier with only the inputs its phase needs."""
        profile = self.profile
        mounts = _read_only_mount(base / "profile_harness.py", "/profile_harness.py")
        if phase == "visual_verify":
            mounts += _read_only_mount(
                base / "project" / "prototype.html", "/prototype.html"
            )
        else:
            mounts += _read_only_mount(base / "verification", "/verification")
        if phase in {"verify", "verify_probe"}:
            mounts += _read_only_mount(base / "runtime.json", "/runtime.json")
            mounts += _read_only_mount(base / "developer-reports", "/developer-reports")
        return [
            "docker",
            "run",
            "--rm",
            "--init",
            "--name",
            name,
            "--network=container:" + candidate_name
            if candidate_name
            else "--network=none",
            "--pull=never",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--cpus=1",
            f"--memory={profile.memory_mb}m",
            f"--pids-limit={profile.pids}",
            f"--tmpfs=/tmp:rw,nosuid,nodev,size={profile.tmp_mb * 1024 * 1024}",
            "--entrypoint=" + profile.controller,
            *mounts,
            self.image_id,
            "-I",
            "/profile_harness.py",
            phase,
            *(
                ["--aiae-priority-cases", json.dumps(priority_cases)]
                if priority_cases
                else []
            ),
            *selected,
        ]


def _read_only_mount(source: Path, destination: str) -> list[str]:
    """Bind a host-owned input to its fixed read-only container path."""
    return [
        "--mount",
        f"type=bind,source={source.resolve()},target={destination},readonly",
    ]


def _write_developer_results(
    directory: Path, output: str, filenames: list[str]
) -> None:
    """Give the verifier case outcomes without logs or private application files."""
    try:
        reports = native_reports(output)
        results = [
            {
                "report": filename,
                "name": node.get("name"),
                "classname": node.get("classname"),
                "passed": all(
                    node.find(tag) is None for tag in ("failure", "error", "skipped")
                ),
            }
            for filename in filenames
            for node in fromstring(reports[f"developer/{filename}"]).iter("testcase")
        ]
    except KeyError, ValueError, ParseError, DefusedXmlException:
        # Final evidence parsing reports missing or invalid native records.
        return
    (directory / "results.json").write_text(json.dumps(results))


def _candidate_log_line(line: str, phase: str) -> bool:
    """Only the independent container can provide acceptance records."""
    if not line.startswith("AIAE_NATIVE_REPORT="):
        return True
    if phase != "checks":
        return False
    try:
        record = json.loads(line.partition("=")[2])
    except ValueError:
        return False
    return isinstance(record, dict) and record.get("kind") == "developer"
