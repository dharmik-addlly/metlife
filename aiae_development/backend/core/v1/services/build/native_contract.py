"""Validate configured projects and native test reports across application stacks.

Profile commands define the tools; this module checks their observable artifacts and
counts executed JUnit cases instead of trusting model-written pass claims.
"""

import ast
import base64
import hashlib
import json
from pathlib import PurePosixPath
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from core.v1.services.build.client_preflight import client_issues
from core.v1.services.build.schemas import BuildProject, ProjectFile, VerificationSuite
from core.v1.services.build.verification_integrity import reject_placeholder_assertions
from model.api.v1.build_runtime import BuildRuntimeProfile


class NativeReportError(ValueError):
    """Keep partial real test results when a component report is missing or invalid."""

    def __init__(
        self, message: str, summary: dict[str, int], reports: dict[str, str]
    ) -> None:
        """Retain diagnostics without allowing incomplete evidence to pass."""
        super().__init__(message)
        self.summary, self.reports = summary, reports


def profile_hash(profile: BuildRuntimeProfile) -> str:
    """Bind execution and revisions to the exact operator-supplied configuration."""
    excluded = set() if profile.acceptance_server else {"acceptance_server"}
    if not profile.backend_feature_versions:
        excluded.add("backend_feature_versions")
    return hashlib.sha256(
        profile.model_dump_json(exclude=excluded).encode()
    ).hexdigest()


def validate_native_project(
    project: BuildProject, profile: BuildRuntimeProfile
) -> None:
    """Require the selected stack's manifests and developer test conventions."""
    paths = {file.path for file in project.files}
    issues = []
    if project.runtime_id != profile.id:
        issues.append(
            f"Use runtime_id={profile.id}; the selected profile cannot change."
        )
    if not {"README.md", *profile.required_files} <= paths:
        missing = sorted({"README.md", *profile.required_files} - paths)
        issues.append(f"Required profile files missing: {missing}")
    if not any(
        PurePosixPath(path).match(pattern)
        for path in paths
        for pattern in profile.developer_test_globs
    ):
        issues.append(
            "Include real developer tests matching these profile paths: "
            + str(profile.developer_test_globs)
        )
    issues.extend(source_issues(project, profile))
    delegated_tests = [
        file
        for file in project.files
        if file.path.endswith(".py")
        and "test_tc_" in file.content
        and any(
            PurePosixPath(file.path).match(pattern)
            for pattern in profile.developer_test_globs
        )
    ]
    reject_placeholder_assertions(delegated_tests, test_prefix="test_tc_")
    if issues:
        raise ValueError("\n".join(issues))


def source_issues(project: BuildProject, profile: BuildRuntimeProfile) -> list[str]:
    """Surface the same local errors during editing and at final validation."""
    if profile.id != "react-fastapi":
        return []
    lifespan = any(
        file.path == "backend/fastapi_application.py" and "lifespan=" in file.content
        for file in project.files
    )
    issues = []
    for file in project.files:
        if file.path.startswith("backend/") and file.path.endswith(".py"):
            issues.extend(_fastapi_response_unions(file.path, file.content))
            if file.path.startswith("backend/tests/"):
                issues.extend(client_issues(file, lifespan=lifespan))
    return issues


def _fastapi_response_unions(path: str, content: str) -> list[str]:
    """Report route signatures that would fail while constructing FastAPI."""
    try:
        tree = ast.parse(content, filename=path)
    except SyntaxError:
        return []  # Native checks report Python syntax diagnostics.
    responses = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.level == 0
        and node.module in {"fastapi", "fastapi.responses", "starlette.responses"}
        for alias in node.names
        if alias.name.endswith("Response")
    }
    methods = {"get", "post", "put", "patch", "delete", "head", "options", "api_route"}
    issues = []
    for node in ast.walk(tree):
        if (
            not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            or not (
                isinstance(node.returns, ast.BinOp)
                and isinstance(node.returns.op, ast.BitOr)
            )
            or not any(
                isinstance(member, ast.Name) and member.id in responses
                for member in ast.walk(node.returns)
            )
        ):
            continue
        for decorator in node.decorator_list:
            if (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and isinstance(decorator.func.value, ast.Name)
                and decorator.func.value.id in {"app", "router"}
                and decorator.func.attr in methods
                and not any(
                    arg.arg == "response_model" or arg.arg is None
                    for arg in decorator.keywords
                )
            ):
                issues.append(
                    f"{path}:{node.lineno}: declare response_model=None for "
                    f"{node.name} or annotate the common Response base class."
                )
                break
    return issues


def _check_poll_fixture(file: ProjectFile, names: set[str], supported: bool) -> None:
    """Limit the isolated poll interval to named manual checks with a real clock."""
    if "aiae_between_polls" not in file.content or not file.path.endswith(".py"):
        return
    tree = ast.parse(file.content, filename=file.path)
    markers = {
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "aiae_between_polls"
    }
    for test in tree.body:
        if not isinstance(test, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        selected = markers.intersection(test.decorator_list)
        if not selected:
            continue
        strings = {
            node.value
            for node in ast.walk(test)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        if (
            not supported
            or test.name not in names
            or not any("/clock/advance" in value for value in strings)
            or any("/restart" in value for value in strings)
            or not any(isinstance(node, ast.Assert) for node in ast.walk(test))
        ):
            raise ValueError(
                "Between-poll checks require an isolated timed manual action."
            )
        markers.difference_update(selected)
    if markers:
        raise ValueError("Use the between-poll marker only on an individual test.")


def validate_native_suite(
    suite: VerificationSuite, profile: BuildRuntimeProfile
) -> set[str]:
    """Keep native test identities explicit before freezing the acceptance files."""
    names = {case.test_name for case in suite.cases}
    for file in suite.files:
        _check_poll_fixture(
            file,
            names,
            bool(profile.acceptance_server)
            and profile.id == "react-fastapi"
            and "SCHEDULER_POLL_INTERVAL_SECONDS" in suite.contract,
        )
    issues = []
    if len(names) != len(suite.cases):
        issues.append("Acceptance test names must be unique in native reports.")
    source = "\n".join(file.content for file in suite.files)
    missing = sorted(name for name in names if name not in source)
    if missing:
        issues.append(
            "Each native acceptance test name must appear in test source. "
            f"Missing exact executable names: {missing}"
        )
    paths = {file.path for file in suite.files}
    if profile.acceptance_server:
        for file in suite.files:
            if not file.path.endswith(".py") or "AIAE_PROJECT_DIR" not in file.content:
                continue
            for node in ast.walk(ast.parse(file.content, filename=file.path)):
                key = None
                if isinstance(node, ast.Subscript):
                    key = node.slice
                elif (
                    isinstance(node, ast.Call)
                    and node.args
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"get", "getenv"}
                ):
                    key = node.args[0]
                if isinstance(key, ast.Constant) and key.value == "AIAE_PROJECT_DIR":
                    issues.append(
                        f"{file.path}:{node.lineno}: AIAE_PROJECT_DIR is unavailable "
                        "in isolated acceptance. Use the public application or the "
                        "trusted developer result for source-only assertions."
                    )
    for path in paths:
        relative = path
        if path.startswith("part-") and path.partition("/")[0][5:].isdigit():
            relative = path.partition("/")[2]
        if profile.verification_file_globs and not any(
            PurePosixPath(relative).full_match(pattern)
            for pattern in profile.verification_file_globs
        ):
            issues.append(
                "Protected verification may contain only operator-approved test "
                f"files, not application source or developer deliverables: {path}. "
                f"Allowed patterns: {profile.verification_file_globs}"
            )
    marker = "${VERIFICATION}/"
    for command in profile.commands:
        if command.stage != "acceptance":
            continue
        for argument in command.argv:
            prefix, separator, target = argument.partition(marker)
            if not separator or (prefix and not prefix.endswith("=")):
                continue
            target = target.rstrip("/")
            if not any(
                PurePosixPath(path).full_match(target) or path.startswith(target + "/")
                for path in paths
            ):
                issues.append(
                    "Protected verification files must match the selected acceptance "
                    f"command target: {target}. Current files: {sorted(paths)}"
                )
    if issues:
        raise ValueError("\n".join(issues))
    return names


def native_reports(log: str) -> dict[str, str]:
    """Preserve available diagnostics even when a later component never executes."""
    records = {}
    for line in log.splitlines():
        if line.startswith("AIAE_NATIVE_REPORT="):
            value = json.loads(line.partition("=")[2])
            if not isinstance(value, dict) or any(
                not isinstance(value.get(key), str)
                for key in ("kind", "path", "content")
            ):
                raise ValueError("Malformed native report record.")
            key = (value["kind"], value["path"])
            if key[0] + "/" + key[1] in records:
                raise ValueError("Duplicate native report evidence.")
            raw = base64.b64decode(value["content"], validate=True)
            if len(raw) > 120_000:
                raise ValueError("Native test report exceeds the evidence limit.")
            records[key[0] + "/" + key[1]] = raw.decode("utf-8")
    return records


def native_evidence(
    log: str, suite: VerificationSuite, profile: BuildRuntimeProfile
) -> tuple[dict[str, int], dict[str, str]]:
    """Parse all required component reports and require every frozen QA case."""
    records = native_reports(log)
    totals = dict(tests_run=0, failures=0, errors=0, skipped=0)
    saved, acceptance_names = {}, set()
    problems = []
    for kind, paths in (
        ("developer", profile.developer_reports),
        ("acceptance", profile.acceptance_reports),
    ):
        for path in paths:
            if kind + "/" + path not in records:
                problems.append(f"Missing native {kind} report: {path}")
                continue
            raw = records[kind + "/" + path].encode("utf-8")
            if len(raw) > 120_000:
                raise ValueError("Native test report exceeds the evidence limit.")
            try:
                tree = fromstring(raw)
            except (ParseError, DefusedXmlException) as error:
                problems.append("Invalid or unsafe JUnit XML: " + str(error))
                continue
            if tree.tag not in {"testsuite", "testsuites"}:
                problems.append("Expected JUnit testsuite/testsuites root.")
                continue
            cases = list(tree.iter("testcase"))
            if not cases:
                problems.append("Native test suite executed zero test cases.")
                continue
            if kind == "acceptance":
                acceptance_names.update(case.get("name") for case in cases)
            saved[kind + "/" + path] = raw.decode("utf-8")
            totals["tests_run"] += len(cases)
            for field, tag in (
                ("failures", "failure"),
                ("errors", "error"),
                ("skipped", "skipped"),
            ):
                totals[field] += sum(1 for _ in tree.iter(tag))
    if not {case.test_name for case in suite.cases} <= acceptance_names:
        problems.append("Native reports did not execute every frozen acceptance case.")
    if problems:
        totals["errors"] += 1
        raise NativeReportError("; ".join(problems), totals, records)
    return totals, saved


def failed_acceptance_names(records: dict[str, str]) -> list[str]:
    """Read assertion failures; malformed XML and collection errors prove nothing."""
    names = []
    for path, raw in records.items():
        if not path.startswith("acceptance/"):
            continue
        try:
            names.extend(
                case.get("name", "")
                for case in fromstring(raw).iter("testcase")
                if case.find("failure") is not None
            )
        except ParseError, DefusedXmlException:
            continue
    return names


def cited_developer_test_names(
    reports: dict[str, str], allowed_reports: list[str], case_bodies: list[str]
) -> set[str]:
    """Find exact passing report entries named in the frozen case evidence."""
    names = set()
    for report in allowed_reports:
        bodies = [
            body
            for body in case_bodies
            if repr(report) in body or f'"{report}"' in body
        ]
        if not bodies or not (raw := reports.get("developer/" + report)):
            continue
        try:
            cases = list(fromstring(raw).iter("testcase"))
        except ParseError, DefusedXmlException:
            continue
        by_name = {}
        for case in cases:
            name = case.get("name")
            passed = all(
                case.find(tag) is None for tag in ("failure", "error", "skipped")
            )
            by_name[name] = name not in by_name and passed
        names.update(
            name
            for name, passed in by_name.items()
            if name
            and passed
            and any(repr(name) in body or f'"{name}"' in body for body in bodies)
        )
    return names


def acceptance_durations(records: dict[str, str]) -> dict[str, float]:
    """Use native timings only for scheduling, never as evidence of a pass."""
    durations = {}
    for path, raw in records.items():
        if not path.startswith("acceptance/"):
            continue
        try:
            for case in fromstring(raw).iter("testcase"):
                if (name := case.get("name")) and (value := case.get("time")):
                    seconds = float(value)
                    if 0 < seconds <= 3600:
                        durations[name] = seconds
        except ValueError, ParseError, DefusedXmlException:
            continue
    return durations


def executed_acceptance_names(
    records: dict[str, str], *, include_skipped: bool = False
) -> set[str]:
    """Count actual native cases, excluding absent or skipped acceptance checks."""
    names = set()
    for path, raw in records.items():
        if not path.startswith("acceptance/"):
            continue
        try:
            names.update(
                case.get("name", "")
                for case in fromstring(raw).iter("testcase")
                if include_skipped or case.find("skipped") is None
            )
        except ParseError, DefusedXmlException:
            continue
    return names
