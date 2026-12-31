"""Run a generated folder in a restricted, disposable Docker container.

No Git or shell commands are needed. Missing images use configured Dockerfiles.
Containers receive read-only project/tests, disposable data and no network.
"""

import json
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.build.container_process import (
    _disk_io,
    bounded_check,
    run_container,
)
from core.v1.services.build.image_provisioning import image_identity as image_identity
from core.v1.services.build.native_contract import executed_acceptance_names
from core.v1.services.build.profile_runner import ProfileBuildRunner
from core.v1.services.build.schemas import BuildCheck, BuildProject, VerificationSuite
from core.v1.services.build.validation import executor_identity, files_hash
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.errors import ConflictError


class DockerBuildRunner:
    """Materialize immutable attempt folders and collect bounded real evidence."""

    def __init__(
        self,
        settings: BuildConfig,
        image_id: str,
        profile: BuildRuntimeProfile | None = None,
        *,
        visual_review: bool = False,
    ) -> None:
        """Pin the image once for all attempts in one build."""
        self.settings = settings
        self.image_id = image_id
        self.profile = profile
        self.visual_review = visual_review

    @bounded_check
    async def check(
        self,
        project: BuildProject,
        verification: VerificationSuite,
        workspace: Path,
        attempt: int,
        *,
        negative_control: bool = False,
        case_ids: set[str] | None = None,
        capture_visuals: bool = True,
        priority_cases: tuple[str, ...] = (),
        case_durations: dict[str, float] | None = None,
        on_verification: Callable[[], None] | None = None,
        developer_receipt: BuildCheck | None = None,
    ) -> BuildCheck:
        """Write a fresh attempt; the coding model never modifies protected tests."""
        if self.profile:
            return await ProfileBuildRunner(
                self.profile,
                self.image_id,
                self.settings.AIAE_BUILD_TIMEOUT_SECONDS,
                visual_review=self.visual_review and capture_visuals,
                build_root=self.settings.AIAE_BUILD_ROOT,
            ).check(
                project,
                verification,
                workspace,
                attempt,
                negative_control=negative_control,
                case_ids=case_ids,
                priority_cases=priority_cases,
                case_durations=case_durations,
                on_verification=on_verification,
                developer_receipt=developer_receipt,
            )
        if project.runtime_id != "python-stdlib":
            raise ConflictError("This build requires its saved runtime profile.")
        # Saved stdlib builds can replay their pinned image for final verification.
        base = workspace / f"attempt-{attempt}"
        harness = base / "harness.py"

        def stage() -> None:
            """Materialize immutable inputs outside the workflow event loop."""
            for folder, files in (
                ("project", project.files),
                ("verification", verification.files),
            ):
                target = base / folder
                target.mkdir(parents=True, exist_ok=False)
                for file in files:
                    path = target / file.path
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(file.content)
                    path.chmod(0o755 if file.executable else 0o644)
            harness.write_text(Path(__file__).with_name("check_harness.py").read_text())
            harness.chmod(0o644)

        await _disk_io(stage)
        name = "aiae-build-" + uuid4().hex
        command = [
            "docker",
            "run",
            "--rm",
            "--init",
            "--name",
            name,
            "--pull=never",
            "--network=none",
            "--read-only",
            "--memory=256m",
            "--cpus=1",
            "--pids-limit=64",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--tmpfs=/tmp:rw,nosuid,size=67108864",
            "--workdir=/project",
            "--env=AIAE_DATA_DIR=/tmp/data",
            "--env=PYTHONDONTWRITEBYTECODE=1",
        ]
        for source, destination in (
            (base / "project", "/project"),
            (base / "verification", "/verification"),
            (harness, "/harness.py"),
            (Path(__file__).with_name("development.py"), "/development.py"),
        ):
            command.extend(
                [
                    "--mount",
                    f"type=bind,source={source.resolve()},target={destination},readonly",
                ]
            )
        command.extend([self.image_id, "python", "-I", "/harness.py"])
        if negative_control:
            command.append("--negative-control")
        selected = [
            c for c in verification.cases if case_ids is None or c.test_id in case_ids
        ]
        if (
            not selected
            or case_ids is not None
            and {c.test_id for c in selected} != case_ids
        ):
            raise ValueError("Task checks require known, nonempty native case IDs.")
        command.extend(c.test_name for c in selected)
        started = perf_counter()
        exit_code, timed_out, log = await run_container(
            command, name, self.settings.AIAE_BUILD_TIMEOUT_SECONDS
        )
        summary = dict(tests_run=0, failures=0, errors=1, skipped=0)
        # The harness emits one complete evidence record; ignore any trailing log noise.
        lines = log.rstrip().splitlines()
        result_index = next(
            (
                i
                for i in range(len(lines) - 1, -1, -1)
                if lines[i].startswith("AIAE_CHECK_RESULT=")
            ),
            None,
        )
        if result_index is not None and not timed_out:
            try:
                record = json.loads(lines[result_index].partition("=")[2])
                if isinstance(record, dict) and isinstance(
                    record.get("test_reports"), dict
                ):
                    summary = record
                    log = "\n".join(lines[:result_index] + lines[result_index + 1 :])
            except ValueError:
                log += "\nThe native unittest summary was unreadable."
        reports = summary.get("test_reports", {})
        observed = executed_acceptance_names(reports)
        if exit_code == 0 and observed != {c.test_name for c in selected}:
            exit_code = 1
            log += "\nThe native acceptance report does not match the selected cases."
        return BuildCheck(
            runtime_id="python-stdlib",
            attempt=attempt,
            project_sha256=files_hash(project.files),
            verification_sha256=files_hash(verification.files),
            image_id=self.image_id,
            executor_sha256=executor_identity(),
            purpose="negative_control" if negative_control else "baseline",
            executed_test_ids=sorted(
                c.test_id for c in selected if c.test_name in observed
            ),
            exit_code=exit_code,
            timed_out=timed_out,
            log=log,
            latency_ms=int((perf_counter() - started) * 1000),
            **summary,
        )
