"""Execute provisioned toolchains using bounded disposable container storage.

Only dependency setup may use its configured network. Before checks the host detaches
that network; the same isolated project environment retains its installed packages.
"""

import ast
import asyncio
import base64
import hashlib
import json
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from secrets import token_urlsafe
from statistics import median
from time import perf_counter
from typing import Literal
from uuid import uuid4
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from core.v1.services.agents.runtime.concurrency import gather_ordered
from core.v1.services.build.container_process import (
    _disk_io,
    remove_container,
    run_container,
)
from core.v1.services.build.native_contract import (
    executed_acceptance_names,
    failed_acceptance_names,
    native_evidence,
    native_reports,
    profile_hash,
)
from core.v1.services.build.profile_harness import ACCEPTANCE_ADMIN_KEYS, SPLIT_REPORTS
from core.v1.services.build.schemas import BuildCheck, BuildProject, VerificationSuite
from core.v1.services.build.validation import executor_identity, files_hash
from model.api.v1.build_runtime import BuildRuntimeProfile


def _acceptance_lanes(
    names: list[str], priority: tuple[str, ...], durations: dict[str, float] | None
) -> tuple[list[str], list[str]]:
    """Balance measured work and retain the original priority order on each server."""
    order = {key: index for index, key in enumerate(priority)}
    ordered = sorted(names, key=lambda key: order.get(key, len(order)))
    if not durations:
        return ordered[::2], ordered[1::2]
    default = median(durations.values())
    weights = {key: durations.get(key, default) for key in ordered}
    lanes = ([], [])
    elapsed = [0.0, 0.0]
    for key in sorted(ordered, key=weights.get, reverse=True):
        index = 0 if elapsed[0] <= elapsed[1] else 1
        lanes[index].append(key)
        elapsed[index] += weights[key]
    position = {key: index for index, key in enumerate(ordered)}
    for lane in lanes:
        lane.sort(key=position.get)
    return lanes


def _prepare_prototype_visual_cache(
    build_root: Path | None, base: Path, image_id: str, isolated: bool
) -> Path | None:
    """Stage cached immutable prototype renders for isolated visual verification."""
    if not isolated or build_root is None:
        return None
    proto_file = base / "project" / "prototype.html"
    key = hashlib.sha256(proto_file.read_bytes() + image_id.encode("utf-8")).hexdigest()
    cache_path = build_root / "prototype-visuals" / f"{key}.json"
    if cache_path.is_file():
        with suppress(OSError):
            (base / "prototype-visuals.json").write_bytes(cache_path.read_bytes())
    return cache_path


def _store_prototype_visual_cache(cache_path: Path | None, pairs: object) -> None:
    """Cache complete desktop and mobile prototype JPEGs when absent."""
    if cache_path is None or cache_path.is_file() or not isinstance(pairs, list):
        return
    cached = {
        f"{p['width']}x{p['height']}": p["prototype"]
        for p in pairs
        if isinstance(p, dict) and isinstance(p.get("prototype"), str)
    }
    if {"1200x800", "390x844"} <= cached.keys():
        with suppress(OSError):
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cached))


def parallel_acceptance(names: list[str], durations: dict[str, float]) -> bool:
    """Use measured cases when representative, otherwise retain the size cutoff."""
    known = {name: durations[name] for name in names if name in durations}
    if len(known) < 2 or len(known) * 2 < len(names):
        return len(names) >= 12
    default = median(known.values())
    lanes = _acceptance_lanes(names, (), known)
    # The shorter lane is the time we can hide. Leave room for extra
    # container setup, server startup and contention on a two-core host.
    return min(sum(known.get(name, default) for name in lane) for lane in lanes) >= 5


def _requires_shared_runner(suite: VerificationSuite) -> bool:
    """Honor ordered pytest cases and shared fixture lifetimes in frozen suites."""
    for file in suite.files:
        if not file.path.endswith(".py"):
            continue
        try:
            tree = ast.parse(file.content)
        except SyntaxError:
            return True
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr
                in {
                    "dependency",
                    "order",
                    "run",
                    "incremental",
                }
                and isinstance(node.value, ast.Attribute)
                and node.value.attr == "mark"
            ):
                return True
            if (
                isinstance(node, ast.Call)
                and any(
                    keyword.arg == "scope"
                    and (
                        not isinstance(keyword.value, ast.Constant)
                        or keyword.value.value != "function"
                    )
                    for keyword in node.keywords
                )
                and (
                    (
                        isinstance(node.func, ast.Attribute)
                        and node.func.attr == "fixture"
                    )
                    or (isinstance(node.func, ast.Name) and node.func.id == "fixture")
                )
            ):
                return True
            if isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef)
            ) and node.name in {
                "setUpClass",
                "setUpModule",
                "setup_module",
                "setup_class",
                "pytest_collection_modifyitems",
            }:
                return True
    return False


class ProfileBuildRunner:
    """Run trusted profile commands without prescribing the application language."""

    def __init__(
        self,
        profile: BuildRuntimeProfile,
        image_id: str,
        timeout: int,
        *,
        visual_review: bool = False,
        build_root: Path | None = None,
    ) -> None:
        """Pin toolchain bytes, resource policy and the total attempt budget."""
        self.profile, self.image_id, self.timeout = profile, image_id, timeout
        self.visual_review = visual_review
        self.build_root = build_root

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
        case_durations: dict[str, float] | None = None,
        on_verification: Callable[[], None] | None = None,
        developer_receipt: BuildCheck | None = None,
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
        isolated = bool(self.profile.acceptance_server)
        developer_reports = base / "developer-reports"
        names = [case.test_name for case in selected.cases]
        if case_durations:
            case_durations = {
                name: case_durations[name] for name in names if name in case_durations
            }
        # Each verifier needs its own server, database, clock and reset controls.
        # Small runs and fault probes are cheaper in one container.
        shared_runner = (
            isolated
            and self.profile.id == "react-fastapi"
            and _requires_shared_runner(selected)
        )
        if shared_runner:
            priority_cases = ()
        split = (
            not shared_runner
            and isolated
            and self.profile.id == "react-fastapi"
            and self.profile.build_cpus >= 2
            and self.profile.acceptance_reports == ["acceptance.xml"]
            and self.profile.acceptance_filter_args == ["-k", "${TEST_NAMES}"]
            and self.profile.acceptance_filter_joiner == " or "
            and not negative_control
            and parallel_acceptance(names, case_durations or {})
        )

        def stage() -> None:
            """Materialize immutable inputs outside the workflow event loop."""
            base.mkdir(parents=True, exist_ok=False)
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
            harness.write_bytes(
                Path(__file__).with_name("profile_harness.py").read_bytes()
            )
            harness.chmod(0o644)

        await _disk_io(stage)
        name = "aiae-build-" + uuid4().hex
        verification_sha = files_hash(verification.files)
        executor_sha = executor_identity()
        reused = ""
        if isolated and not negative_control and developer_receipt:
            reused = self._developer_evidence(
                developer_receipt,
                files_hash(project.files),
                verification_sha,
                executor_sha,
            )
        started = perf_counter()
        phase_timings = {}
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
        setup_commands = list(commands)
        commands.append(
            (
                "acceptance build" if reused else "checks",
                [
                    *controller,
                    "acceptance_build"
                    if reused
                    else "probe"
                    if negative_control
                    else "task"
                    if case_ids is not None
                    else "checks",
                    *(
                        [case.test_name for case in selected.cases]
                        if not reused and (negative_control or case_ids is not None)
                        else []
                    ),
                ],
            )
        )
        verifier_name = name + "-verify"
        secondary_name = name + "-secondary"
        secondary = None
        # Both apps mount the same read-only inputs but install into private
        # workspaces. Only overlap offline installs, after imports have passed.
        secondary_start = (
            "setup"
            if self.profile.parallel_installs
            and self.profile.dependency_network == "none"
            else "checks"
        )
        split_reports: list[str] = []
        preflight_name = name + "-imports"
        import_key = hashlib.sha256(
            f"{self.image_id}:{self.profile.controller}:{executor_sha}:{verification_sha}".encode()
        ).hexdigest()
        imports_checked = workspace / f"verifier-imports-{import_key}"
        preflight_command = None
        if isolated:
            if not imports_checked.is_file():
                preflight_command = self.verifier_command(
                    base, None, preflight_name, [], phase="verify_imports"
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
                        []
                        if split
                        else self.verifier_command(
                            base,
                            name,
                            verifier_name,
                            names if negative_control or case_ids is not None else [],
                            phase="verify_probe" if negative_control else "verify",
                            priority_cases=priority_cases
                            if not negative_control
                            else (),
                        ),
                    ),
                ]
            )

        async def prepare_secondary() -> tuple[int, bool, str]:
            """Provision a second isolated app from the same immutable project."""
            for step, cmd in [
                *setup_commands,
                ("build", [*controller, "acceptance_build"]),
                ("start candidate HTTP server", [*controller, "start_acceptance"]),
            ]:
                remaining = self.timeout - (perf_counter() - started)
                if remaining <= 0:
                    return 1, True, ""
                code, expired, text = await run_container(
                    [secondary_name if part == name else part for part in cmd],
                    secondary_name,
                    remaining,
                    cleanup=False,
                )
                if code or expired:
                    return code, expired, f"Secondary {step}: {text}"
            return 0, False, ""

        try:
            for phase, command in commands:
                phase_started = perf_counter()
                remaining = self.timeout - (phase_started - started)
                if remaining <= 0:
                    timed_out = True
                    break
                verifying = phase == "independent acceptance"
                if secondary is not None and secondary.done():
                    # Avoid starting another phase or review after a known failure.
                    exit_code, timed_out, output = secondary.result()
                    if exit_code or timed_out:
                        log += "\n" + output
                        break
                    # Both developer checks and secondary provisioning passed.
                    # With no separate priority group, overlap the primary
                    # server launch too. Later failures still invalidate review.
                    if (
                        phase == "start candidate HTTP server"
                        and on_verification is not None
                        and len(set(priority_cases).intersection(names))
                        in (0, len(names))
                    ):
                        on_verification()
                        on_verification = None
                if verifying and secondary is None and on_verification is not None:
                    on_verification()
                if split and phase == secondary_start:
                    secondary = asyncio.create_task(prepare_secondary())
                if phase == "start" and preflight_command is not None:
                    # The application container is idle until setup. The verifier
                    # uses only its own read-only test mount and no network.
                    preflight, startup = await gather_ordered(
                        (
                            run_container(preflight_command, preflight_name, remaining),
                            run_container(command, name, remaining, cleanup=False),
                        )
                    )
                    exit_code, timed_out, output = preflight
                    log += "\nPhase: verification preflight\n" + output
                    if timed_out or exit_code:
                        phase = "verification preflight"
                        break
                    imports_checked.touch()
                    exit_code, timed_out, output = startup
                elif verifying and secondary is not None:
                    exit_code, timed_out, output = await secondary
                    if exit_code or timed_out:
                        log += "\n" + output
                        break
                    (
                        exit_code,
                        timed_out,
                        output,
                        split_reports,
                    ) = await self._verify_groups(
                        base,
                        (name, secondary_name),
                        selected,
                        priority_cases,
                        case_durations,
                        started + self.timeout,
                        on_verification,
                    )
                else:
                    exit_code, timed_out, output = await run_container(
                        command,
                        verifier_name if verifying else name,
                        remaining,
                        cleanup=verifying,
                    )
                phase_timings[phase] = round((perf_counter() - phase_started) * 1000)
                if isolated and not verifying:
                    output = "\n".join(
                        line
                        for line in output.splitlines()
                        if _candidate_log_line(line, phase)
                    )
                log += f"\nPhase: {phase}\n" + output
                if timed_out or exit_code:
                    break
                if reused and phase == "acceptance build":
                    assert developer_receipt is not None
                    log += "\nReused developer reports from attempt "
                    log += f"{developer_receipt.attempt}\n"
                    log += reused
                    _write_developer_results(
                        developer_reports, reused, self.profile.developer_reports
                    )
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
                    proto_cache_path = _prepare_prototype_visual_cache(
                        self.build_root, base, self.image_id, isolated
                    )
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
                    visual_started = perf_counter()
                    visual_exit, visual_timeout, output = await run_container(
                        visual_command,
                        visual_name,
                        min(40, remaining),
                        cleanup=isolated,
                    )
                    phase_timings["visual capture"] = round(
                        (perf_counter() - visual_started) * 1000
                    )
                    if not visual_exit and not visual_timeout:
                        try:
                            pairs = json.loads(output)
                        except ValueError:
                            log += "\nVisual review output was unavailable.\n"
                        else:
                            _store_prototype_visual_cache(proto_cache_path, pairs)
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
            servers = [name]
            if secondary is not None:
                secondary.cancel()
                await asyncio.gather(secondary, return_exceptions=True)
                servers.append(secondary_name)
            # Drain every removal before the caller can discard the workspace,
            # even on cancellation or if Docker fails to remove one of the apps.
            removals = asyncio.gather(
                *(remove_container(server) for server in servers),
                return_exceptions=True,
            )
            try:
                results = await asyncio.shield(removals)
            except asyncio.CancelledError:
                await removals
                raise
            for error in results:
                if isinstance(error, BaseException):
                    raise error
        summary = dict(tests_run=0, failures=0, errors=1, skipped=0)
        reports = {}
        # A failed gate can stop execution before any test report is produced.
        # Keep the actual failure as the diagnostic instead of listing every
        # report that the blocked test commands would have generated.
        if phase != "verification preflight" and (
            not (exit_code or timed_out) or "AIAE_NATIVE_REPORT=" in log
        ):
            try:
                profile = self.profile
                expected = selected
                if split_reports:
                    profile = profile.model_copy(
                        update={"acceptance_reports": split_reports}
                    )
                    # A failed affected group deliberately stops before the
                    # remaining lanes. Validate every assigned case in that
                    # group. A zero exit always requires the entire suite.
                    if (
                        exit_code
                        and not timed_out
                        and set(split_reports)
                        <= {
                            SPLIT_REPORTS["verify_affected"],
                            SPLIT_REPORTS["verify_affected_secondary"],
                        }
                    ):
                        priority = set(priority_cases)
                        scheduled = [
                            c for c in selected.cases if c.test_name in priority
                        ]
                        deferred = len(selected.cases) - len(scheduled)
                        if scheduled and deferred:
                            expected = selected.model_copy(update={"cases": scheduled})
                            log += f"\nDeferred {deferred} cases after failure.\n"
                summary, reports = native_evidence(log, expected, profile)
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
        executed = executed_acceptance_names(reports)
        return BuildCheck(
            attempt=attempt,
            project_sha256=files_hash(project.files),
            verification_sha256=verification_sha,
            image_id=self.image_id,
            executor_sha256=executor_sha,
            purpose="negative_control" if negative_control else "baseline",
            executed_test_ids=sorted(
                case.test_id for case in selected.cases if case.test_name in executed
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
            phase_timings_ms=phase_timings,
            **summary,
        )

    def _developer_evidence(
        self, prior: BuildCheck, source: str, verification: str, executor: str
    ) -> str:
        """Reuse passing developer JUnit only after a verification-only repair."""
        if (
            self.profile.id != "react-fastapi"
            or self.profile.dependency_network != "none"
            or prior.purpose != "baseline"
            or prior.acceptance_boundary != "isolated_http"
            or prior.runtime_id != self.profile.id
            or prior.runtime_sha256 != profile_hash(self.profile)
            or prior.image_id != self.image_id
            or prior.executor_sha256 != executor
            or prior.project_sha256 != source
            or prior.verification_sha256 == verification
            or prior.timed_out
            or prior.errors
            or prior.skipped
            or not prior.failed_test_names
            or prior.failures != len(prior.failed_test_names)
            or "checks" not in prior.phase_timings_ms
            or "independent acceptance" not in prior.phase_timings_ms
        ):
            return ""
        records = []
        try:
            for path in self.profile.developer_reports:
                raw = prior.test_reports[f"developer/{path}"].encode()
                if len(raw) > 120_000:
                    return ""
                tree = fromstring(raw)
                if tree.tag not in {"testsuite", "testsuites"} or not list(
                    tree.iter("testcase")
                ):
                    return ""
                if any(
                    tree.find(f".//{tag}") is not None
                    for tag in ("failure", "error", "skipped")
                ):
                    return ""
                records.append(
                    "AIAE_NATIVE_REPORT="
                    + json.dumps(
                        {
                            "kind": "developer",
                            "path": path,
                            "content": base64.b64encode(raw).decode(),
                        }
                    )
                )
        except KeyError, ValueError, ParseError, DefusedXmlException:
            return ""
        return "\n".join(records)

    async def _verify_groups(
        self,
        base: Path,
        servers: tuple[str, str],
        selected: VerificationSuite,
        priority: tuple[str, ...],
        durations: dict[str, float] | None,
        deadline: float,
        on_verification: Callable[[], None] | None = None,
    ) -> tuple[int, bool, str, list[str]]:
        """Finish both affected lanes before spending time on unrelated cases."""
        names = [case.test_name for case in selected.cases]
        affected = set(priority).intersection(names)
        first = affected if len(affected) < len(names) else set()
        groups = (
            (
                [name for name in names if name in first],
                ("verify_affected", "verify_affected_secondary"),
            ),
            (
                [name for name in names if name not in first],
                ("verify", "verify_secondary"),
            ),
        )
        output, reports = [], []
        for group, phases in groups:
            if not group:
                continue
            lanes = _acceptance_lanes(group, priority, durations)
            jobs = []
            for server, phase, cases in zip(servers, phases, lanes, strict=True):
                if not cases:
                    # An empty selector instructs pytest to run the entire suite.
                    continue
                filename = SPLIT_REPORTS[phase]
                reports.append(filename)
                verifier = server + "-" + phase
                command = self.verifier_command(
                    base,
                    server,
                    verifier,
                    cases,
                    phase=phase,
                    priority_cases=tuple(case for case in cases if case in affected),
                )
                jobs.append((command, verifier, filename, cases))
            remaining = deadline - perf_counter()
            if remaining <= 0:
                return 1, True, "\n".join(output), reports
            # Start speculative review alongside the final group. A failure or
            # invalid report from either affected lane would discard the review.
            # With a single group this still overlaps the whole acceptance run.
            if phases[0] == "verify" and on_verification is not None:
                on_verification()
            results = await gather_ordered(
                run_container(command, verifier, remaining)
                for command, verifier, _, _ in jobs
            )
            output.extend(text for _, _, text in results)
            code = next((code for code, _, _ in results if code), 0)
            expired = any(expired for _, expired, _ in results)
            if code or expired:
                return code, expired, "\n".join(output), reports
            try:
                for (_, _, filename, cases), (_, _, text) in zip(
                    jobs, results, strict=True
                ):
                    self._require_lane(text, selected, filename, cases)
            except ValueError as error:
                output.append("Native evidence rejected: " + str(error)[:1500])
                return 1, False, "\n".join(output), reports
        return 0, False, "\n".join(output), reports

    def _require_lane(
        self,
        text: str,
        selected: VerificationSuite,
        filename: str,
        cases: list[str],
    ) -> None:
        """Reject stale, incomplete or extra JUnit evidence before the next group."""
        required = set(cases)
        lane = selected.model_copy(
            update={"cases": [c for c in selected.cases if c.test_name in required]}
        )
        policy = self.profile.model_copy(
            update={"developer_reports": [], "acceptance_reports": [filename]}
        )
        # native_evidence requires every assigned name. Exact cardinality also
        # excludes duplicate cases and evidence belonging to a different lane.
        counts, _ = native_evidence(text, lane, policy)
        if counts != dict(tests_run=len(cases), failures=0, errors=0, skipped=0):
            raise ValueError(f"Incomplete or unexpected cases in {filename}.")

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
            f"--cpus={profile.build_cpus}",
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
            "verify",
            "verify_probe",
            "verify_secondary",
            "verify_affected",
            "verify_affected_secondary",
            "visual_verify",
            "verify_imports",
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
            cached_visuals = base / "prototype-visuals.json"
            if cached_visuals.is_file():
                mounts += _read_only_mount(cached_visuals, "/prototype-visuals.json")
        else:
            mounts += _read_only_mount(base / "verification", "/verification")
        if phase in SPLIT_REPORTS or phase == "verify_probe":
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
