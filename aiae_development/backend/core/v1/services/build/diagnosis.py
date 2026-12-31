"""Ask the model which boundary owns a failure before spending a source repair.

Source citations are validated locally. Retry and edit permissions remain host policy
so a model diagnosis cannot weaken QA or change container privileges.
"""

import ast
import json
import re
from collections.abc import Awaitable, Callable, Iterable
from contextlib import suppress
from dataclasses import replace
from inspect import isawaitable
from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.editing import FileEdit, ProjectRepair
from core.v1.services.build.model_generation import diagnostic_log
from core.v1.services.build.prompt_context import (
    pack_build_sources,
    source_gate_context,
)
from core.v1.services.build.schemas import (
    BuildCheck,
    BuildDiagnosis,
    BuildProject,
    VerificationRevision,
    VerificationSuite,
)
from core.v1.services.build.source_evidence import (
    INLINE_SOURCE_BUDGET,
    SourceEvidence,
    _compiler_locations,
    page_design_sources,
)
from core.v1.services.build.structured_generation import (
    generate_checked,
    request_digest,
)
from core.v1.services.build.validation import files_hash
from core.v1.services.build.verification_generation import verification_context
from core.v1.services.build.verification_integrity import verification_case_citations
from core.v1.services.requirements.baseline_contract import compact_scenario_rows
from utils.v1.errors import ProviderUnavailableError


class DiagnosedRepair(BuildDiagnosis):
    """Offer an optional source patch without authorizing test or runtime edits."""

    repair: ProjectRepair | None = None


def _scenario_rows(request: AIRequest) -> AIRequest:
    """Share scenario headings only after case ownership and scope are resolved."""
    return replace(request, sources=tuple(map(compact_scenario_rows, request.sources)))


def _acceptance_assertions(
    check: BuildCheck,
) -> set[tuple[str, str, str, str]] | None:
    """Identify stable assertion evidence without using model wording or suite bytes."""
    if (
        check.purpose != "baseline"
        or not check.tests_run
        or not check.exit_code
        or check.timed_out
    ):
        return None
    failures = set()
    try:
        for path, raw in check.test_reports.items():
            if not path.startswith("acceptance/"):
                continue
            for case in fromstring(raw).iter("testcase"):
                if case.find("error") is not None:
                    return None
                for failure in case.findall("failure"):
                    message = " ".join(failure.get("message", "").split())
                    name = case.get("name", "")
                    if not (message and name):
                        return None
                    # A balanced rerun can move this case to the other verifier.
                    # The report filename is not part of the assertion identity.
                    failures.add(
                        ("acceptance", case.get("classname", ""), name, message)
                    )
    except ParseError, DefusedXmlException:
        return None
    return failures or None


def repeated_verification_failure(
    checks: list[BuildCheck],
    revisions: list[VerificationRevision],
    task_id: str | None,
) -> bool:
    """Stop after two test-only corrections produce the same native assertions."""
    if len(checks) < 3:
        return False
    current = checks[-1]
    failure = _acceptance_assertions(current)
    if failure is None:
        return False
    edits = {
        (revision.previous_sha256, revision.revised_sha256)
        for revision in revisions
        if revision.task_id == task_id
    }
    changed_suite = current.verification_sha256
    corrections = 0
    for prior in reversed(checks[:-1]):
        if (
            prior.project_sha256 != current.project_sha256
            or prior.image_id != current.image_id
            or prior.runtime_id != current.runtime_id
            or prior.runtime_sha256 != current.runtime_sha256
            or prior.executor_sha256 != current.executor_sha256
            or _acceptance_assertions(prior) != failure
        ):
            return False
        if prior.verification_sha256 == changed_suite:
            continue
        if (prior.verification_sha256, changed_suite) not in edits:
            return False
        changed_suite = prior.verification_sha256
        corrections += 1
        if corrections == 2:
            return True
    return False


def source_gate_failure(result: BuildCheck) -> bool:
    """Identify executed source quality gates before any native tests ran."""
    if result.test_reports or result.tests_run or result.timed_out:
        return False
    for line in result.log.splitlines():
        if not line.startswith("AIAE_STEP_RESULT="):
            continue
        try:
            step = json.loads(line.partition("=")[2])
        except ValueError:
            continue
        if step.get("exit_code") and step.get("stage") in {
            "lint",
            "typecheck",
            "build",
        }:
            return True
    return False


def _unused_imports(project: BuildProject, result: BuildCheck) -> ProjectRepair | None:
    """Apply only Ruff's exact, safe removals inside multi-name imports."""
    if (
        not source_gate_failure(result)
        or result.project_sha256 != files_hash(project.files)
        or result.timed_out
        or result.exit_code != 1
        or result.purpose != "baseline"
    ):
        return None
    matches = list(
        re.finditer(
            r"(?m)^F401 \[\*\] `([\w.]+)` imported but unused\n"
            r"  --> ([\w./-]+\.py):(\d{1,8}):\d{1,8}$",
            result.log,
        )
    )
    if not matches or len(matches) > 20:
        return None
    if not re.search(rf"(?m)^Found {len(matches)} errors?\.$", result.log):
        return None
    files = {f.path: f.content for f in project.files}
    edits = []
    for match in matches:
        symbol, path, number = match.groups()
        text = files.get(path)
        if not text or path.endswith("__init__.py"):
            return None
        line = int(number)
        lines = text.splitlines(keepends=True)
        if not 1 <= line <= len(lines):
            return None
        old = lines[line - 1]
        module, _, name = symbol.rpartition(".")
        if old.strip() != name + "," or text.count(old) != 1:
            return None
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return None
        if not any(
            isinstance(node, ast.ImportFrom)
            and node.module == module
            and not node.level
            and len(node.names) > 1
            and any(
                alias.name == name and not alias.asname and alias.lineno == line
                for alias in node.names
            )
            for node in tree.body
        ):
            return None
        edits.append(FileEdit(path=path, old_text=old, new_text=""))
    # Multiple removals must leave a valid import and distinct anchors.
    for path in {edit.path for edit in edits}:
        updated = files[path]
        for edit in edits:
            if edit.path == path:
                updated = updated.replace(edit.old_text, "")
        try:
            ast.parse(updated)
        except SyntaxError:
            return None
    return ProjectRepair(edits=edits)


def reject_repeated_source_failure(
    source_sha256: str,
    current: BuildCheck,
    history: Iterable[BuildCheck],
    *,
    active_case_ids: set[str] | None = None,
) -> None:
    """Reject previously failing bytes under the same runner and frozen suite."""
    if not (current.executor_sha256 and current.runtime_sha256 and current.image_id):
        return
    for check in history:
        if (
            check.project_sha256 == source_sha256
            and check.purpose == "baseline"
            and check.executor_sha256 == current.executor_sha256
            and check.runtime_sha256 == current.runtime_sha256
            and check.image_id == current.image_id
            and check.verification_sha256 == current.verification_sha256
            and (
                source_gate_failure(check)
                or (
                    not check.timed_out
                    and check.exit_code == 1
                    and check.failures
                    and not check.skipped
                    and check.test_reports
                    and check.executed_test_ids
                    and set(check.executed_test_ids)
                    == (
                        active_case_ids
                        if active_case_ids is not None
                        else set(current.executed_test_ids or ())
                    )
                    and check.failed_test_names
                )
            )
        ):
            raise ValueError(
                "This patch restores the exact source of a failed quality check "
                f"({source_sha256[:12]}). Address the underlying diagnostic "
                "without reverting to a previously rejected implementation."
            )


def _playwright_text_selector_failure(
    result: BuildCheck, verification: VerificationSuite
) -> BuildDiagnosis | None:
    """Recognize a failed literal selector that tries to join separate text engines."""
    if "TimeoutError" not in result.log or "waiting for locator" not in result.log:
        return None
    failed = set(result.failed_test_names)
    paths, names = [], []
    for file in verification.files:
        if not file.path.endswith(".py"):
            continue
        try:
            tree = ast.parse(file.content)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if (
                not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                or node.name not in failed
            ):
                continue
            for call in ast.walk(node):
                if not (
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "wait_for_selector"
                    and call.args
                    and isinstance(call.args[0], ast.Constant)
                    and isinstance(selector := call.args[0].value, str)
                    and re.fullmatch(r"text=[^,\n]+(?:,\s*text=[^,\n]+)+", selector)
                    and f'waiting for locator("{selector}")' in result.log
                ):
                    continue
                paths.append("verification/" + file.path)
                names.append(node.name)
                break
    if not paths:
        return None
    return BuildDiagnosis(
        category="verification",
        explanation=(
            "Playwright's text selector treats the comma-separated engine clauses "
            "as a single text query. Use get_by_text with the required visible "
            "message, or a regular expression for legitimate alternatives. Keep "
            "the browser workflow and every required assertion."
        ),
        evidence=("Executed Playwright locator timeouts in: " + ", ".join(names))[
            :3000
        ],
        affected_paths=sorted(set(paths))[:20],
    )


def browser_locator_gaps(
    result: BuildCheck, verification: VerificationSuite, project: BuildProject
) -> str:
    """List literal hooks absent from candidate source in the same failed journey."""
    if result.acceptance_boundary != "isolated_http" or not any(
        marker in result.log for marker in ("Locator", "waiting for locator")
    ):
        return ""
    failed = set(result.failed_test_names)
    ui_source = "\n".join(
        file.content
        for file in project.files
        if file.path.endswith(
            (".tsx", ".jsx", ".html", ".vue", ".svelte", ".js", ".ts")
        )
    )
    if not failed or not ui_source:
        return ""
    missing = set()
    for file in verification.files:
        if not file.path.endswith(".py"):
            continue
        try:
            tree = ast.parse(file.content)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if node.name not in failed:
                continue
            for call in ast.walk(node):
                if not (
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute)
                    and call.args
                    and isinstance(call.args[0], ast.Constant)
                    and isinstance(selector := call.args[0].value, str)
                ):
                    continue
                if call.func.attr in {"locator", "wait_for_selector"}:
                    match = re.fullmatch(
                        r"""\[data-testid=(['"])([\w-]+)\1\]""", selector
                    )
                    if not match:
                        continue
                    selector = match[2]
                elif call.func.attr != "get_by_test_id":
                    continue
                if (
                    re.fullmatch(r"[\w-]{1,100}", selector)
                    and selector not in ui_source
                ):
                    missing.add(selector)
    if not missing:
        return ""
    return (
        "The failing browser test stopped at its first unmet assertion. "
        "These literal UI hooks from that same test are absent as strings in the "
        "candidate source: " + ", ".join(sorted(missing)[:12]) + ". "
        "Check the complete user journey and bind the hooks to real visible "
        "controls or live values. Do not add placeholders, weaken tests, or assume "
        "a hook is absent at runtime if the UI builds it dynamically."
    )


def _missing_verifier_imports(
    result: BuildCheck, verification: VerificationSuite
) -> BuildDiagnosis | None:
    """Route trusted verifier preflight failures directly to test repair."""
    prefix = "Phase: verification preflight\nAIAE_VERIFIER_MISSING_IMPORTS="
    log = result.log.lstrip("\n")
    if result.exit_code != 3 or not log.startswith(prefix):
        return None
    try:
        missing = json.loads(log.removeprefix(prefix).splitlines()[0])
    except ValueError, IndexError:
        return None
    if not isinstance(missing, dict):
        return None
    files = [file.path for file in verification.files if file.path in missing][:8]
    if not files:
        return None
    return BuildDiagnosis(
        category="verification",
        explanation=(
            "The isolated QA image does not provide the listed imports. Use a "
            "provisioned module or the Python standard library and preserve all "
            "original test cases and assertions."
        ),
        evidence=json.dumps({path: missing[path] for path in files})[:3000],
        affected_paths=["verification/" + path for path in files],
    )


def _browser_launch_failure(result: BuildCheck) -> BuildDiagnosis | None:
    """Recognize an offline browser crash before any page assertion ran."""
    if result.acceptance_boundary != "isolated_http" or result.timed_out:
        return None
    failures = [
        (path, case.get("name", ""), failure.text or "")
        for path, report in result.test_reports.items()
        for case in fromstring(report).iter("testcase")
        for failure in case
        if failure.tag in {"failure", "error"}
    ]
    if not failures or not all(
        path.startswith("acceptance/")
        and "TargetClosedError: BrowserType.launch:" in output
        and any(
            marker in output
            for marker in ("SIGSEGV", "Cannot fork", "Resource temporarily unavailable")
        )
        for path, _, output in failures
    ):
        return None
    return BuildDiagnosis(
        category="transient",
        explanation="Chromium exited during startup in the offline verifier.",
        evidence=(
            "Browser launch failed before the page test could run: "
            + ", ".join(name for _, name, _ in failures)
        )[:3000],
        affected_paths=[],
    )


def _startup_constraint_failure(
    result: BuildCheck, project: BuildProject
) -> BuildDiagnosis | None:
    """Route a proven candidate SQLite uniqueness error without a model verdict."""
    if result.acceptance_boundary != "isolated_http" or result.exit_code <= 0:
        return None
    _, _, output = result.log.partition(
        "\nPhase: start candidate HTTP server\nCandidate startup output:\n"
    )
    trace = output.partition("\nNative evidence rejected:")[0]
    error = re.search(
        r"(?m)^(?:sqlalchemy\.exc\.IntegrityError: \(sqlite3\.IntegrityError\)"
        r"|sqlite3\.IntegrityError:) (UNIQUE constraint failed: [\w., ]+)$",
        trace,
    )
    if error is None:
        return None
    existing = {file.path for file in project.files}
    paths = [
        path
        for path in re.findall(r'(?m)^  File "/work/project/([^"]+)", line \d+', trace)
        if path in existing
    ]
    if not paths:
        return None
    return BuildDiagnosis(
        category="application",
        explanation=(
            "The candidate application violated a database uniqueness constraint "
            "during startup. Prevent duplicate entries within a single initialization "
            "and across restarts. Keep the uniqueness constraint in place."
        ),
        evidence=error[1],
        affected_paths=[paths[-1]],
    )


def _startup_readiness_timeout(result: BuildCheck) -> BuildDiagnosis | None:
    """Allow a same-source recheck after an unexplained pre-acceptance timeout."""
    if (
        result.acceptance_boundary != "isolated_http"
        or result.timed_out
        or result.exit_code <= 0
        or result.executed_test_ids
        or result.failed_test_names
    ):
        return None
    _, _, startup = result.log.partition("\nPhase: start candidate HTTP server\n")
    launch, _, verifier = startup.partition("\nPhase: independent acceptance\n")
    trace = (verifier or launch).partition("\nNative evidence rejected:")[0]
    deadline = re.search(
        r"(?m)^RuntimeError: The candidate HTTP server did not start within "
        r"\d+(?:\.\d+)?s\.$",
        trace,
    )
    output = launch.partition("Candidate startup output:\n")[2]
    startup_lines = output.partition("Traceback (most recent call last):")[0]
    if (
        deadline is None
        or 'File "/profile_harness.py"' not in trace
        or 'File "/work/project/' in trace
        or any(
            line.strip() and not line.startswith("INFO:")
            for line in startup_lines.splitlines()
        )
    ):
        return None
    return BuildDiagnosis(
        category="transient",
        explanation=(
            "The candidate did not become ready before acceptance testing. "
            "The runner recorded no application exception. Recheck the same "
            "source and tests once in a fresh container to establish whether "
            "the startup failure repeats."
        ),
        evidence=deadline[0],
        affected_paths=[],
    )


def _frontend_assertion(project: BuildProject, item: dict) -> BuildDiagnosis | None:
    """Locate a Testing Library assertion in the exact checked Vitest source."""
    trace = item["failure"].strip()
    if item["report"] != "developer/frontend.xml" or not trace.startswith(
        "TestingLibraryElementError:"
    ):
        return None
    match = re.search(r"\n\s*❯ (src/[\w./-]+\.test\.[jt]sx?):(\d{1,8}):\d+\Z", trace)
    if not match or item["class"] != match[1] or ".." in match[1].split("/"):
        return None
    path, number = "frontend/" + match[1], int(match[2])
    lines = next((f.content.splitlines() for f in project.files if f.path == path), [])
    if not 1 <= number <= len(lines):
        return None
    assertion = lines[number - 1].strip()
    if not assertion.startswith("expect(screen.getBy"):
        return None
    return BuildDiagnosis(
        category="application",
        affected_paths=[path],
        evidence=trace.splitlines()[0][:1500] + "\n" + trace.splitlines()[-1],
        explanation=(
            f"Developer check failed at {path}:{number}. Inspect the rendered UI "
            "and test setup against the approved behaviour. Preserve the assertion "
            "and all frozen tests."
        ),
    )


def _developer_assertion(
    project: BuildProject, result: BuildCheck, failures: list[dict]
) -> BuildDiagnosis | None:
    """Route only a fully located group of developer assertions to the coder."""
    if (
        result.purpose != "baseline"
        or result.timed_out
        or result.exit_code != 1
        or not failures
        or result.failures != len(failures)
        or result.failed_test_names
        or any(not path.startswith("developer/") for path in result.test_reports)
        or any(item["kind"] != "failure" or not item["test"] for item in failures)
        or result.project_sha256 != files_hash(project.files)
    ):
        return None
    if len(failures) == 1 and failures[0]["report"] == "developer/frontend.xml":
        return _frontend_assertion(project, failures[0])
    if len(failures) > 1:
        return _pytest_assertions(project, result, failures)
    item = failures[0]
    location = _pytest_location(project, item)
    if not location:
        return None
    path, number, _ = location
    return BuildDiagnosis(
        category="application",
        affected_paths=[path],
        evidence=item["failure"].strip()[-3000:],
        explanation=(
            f"Developer check {item['test'][:200]} failed at {path}:{number}. "
            "Inspect the implementation and test setup against the approved contract. "
            "The cited line identifies the failed check, not necessarily the defect. "
            "Preserve its assertion and all frozen tests."
        ),
    )


def _pytest_assertions(
    project: BuildProject, result: BuildCheck, failures: list[dict]
) -> BuildDiagnosis | None:
    """Keep every failed assertion and its actual pytest mismatch in one module."""
    # The native runner counts the missing acceptance report as one error
    # when a developer test stops the run before isolated acceptance starts.
    missing = (
        "Native evidence rejected: Missing native acceptance report: acceptance.xml; "
        "Native reports did not execute every frozen acceptance case."
    )
    rejected = [
        s for s in result.log.splitlines() if s.startswith("Native evidence rejected:")
    ]
    module = failures[0]["class"]
    if (
        result.executed_test_ids
        or result.skipped
        or result.tests_run < result.failures
        or result.errors > 1
        or rejected != [missing] * result.errors
        or not module
        or len({item["test"] for item in failures}) != len(failures)
        or any(
            item["report"] != "developer/backend.xml" or item["class"] != module
            for item in failures
        )
    ):
        return None
    path = module.replace(".", "/") + ".py"
    source = next((f.content for f in project.files if f.path == path), "")
    try:
        functions = ast.parse(source).body
    except SyntaxError, ValueError, RecursionError:
        return None
    owners = {
        node.lineno: function.name
        for function in functions
        if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef))
        for node in function.body
        if isinstance(node, ast.Assert)
    }
    evidence = []
    for item in failures:
        location = _pytest_location(project, item)
        if not location:
            return None
        filename, number, assertion = location
        if filename != path or owners.get(number) != item["test"]:
            return None
        trace = item["failure"].strip()
        start = re.search(r"(?m)^>[ \t]+" + re.escape(assertion) + r"\nE[ \t]", trace)
        if not start:
            return None
        evidence.append(f"{item['test']}\n{trace[start.start() :]}")
    text = "\n\n".join(evidence)
    if len(text) > 3000:
        return None
    return BuildDiagnosis(
        category="application",
        affected_paths=[path],
        evidence=text,
        explanation=(
            "Investigate all failed developer assertions together. Inspect the "
            "implementation and test setup against the approved contract. The "
            "locations identify failed checks. Preserve all assertions and tests."
        ),
    )


def _pytest_location(project: BuildProject, item: dict) -> tuple[str, int, str] | None:
    """Bind the terminal traceback location to an assertion in the checked file."""
    trace = item["failure"].strip()
    location = re.search(
        r"(?:^|\n)(backend/tests/[\w/]+\.py):(\d{1,8}): AssertionError\Z", trace
    )
    if not location:
        return None
    path, number = location[1], int(location[2])
    source = next((file.content for file in project.files if file.path == path), "")
    lines = source.splitlines()
    if not 1 <= number <= len(lines):
        return None
    assertion = lines[number - 1].strip()
    if not assertion.startswith("assert ") or assertion not in trace:
        return None
    return path, number, assertion


async def diagnose_failure(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    result: BuildCheck,
    verification: VerificationSuite,
    *,
    check_repair: Callable[[ProjectRepair], Awaitable[None] | None] | None = None,
    verification_revision: VerificationRevision | None = None,
    cache_root: Path | None = None,
    focused: bool = False,
) -> BuildDiagnosis:
    """Validate source citations; keep retry/stop/edit policy outside model control."""
    if startup_failure := _startup_constraint_failure(result, project):
        return startup_failure
    if startup_timeout := _startup_readiness_timeout(result):
        return startup_timeout
    if missing := _missing_verifier_imports(result, verification):
        return missing
    if browser_failure := _browser_launch_failure(result):
        return browser_failure
    selector_failure = _playwright_text_selector_failure(result, verification)
    if selector_failure is not None:
        return selector_failure
    paths = {file.path for file in project.files} | {
        "verification/" + file.path for file in verification.files
    }
    reports = {
        path: list(fromstring(raw).iter("testcase"))
        for path, raw in result.test_reports.items()
    }
    failures = [
        {
            "report": path,
            "test": node.get("name"),
            "file": node.get("file"),
            "class": node.get("classname"),
            "kind": error.tag,
            "message": error.get("message"),
            "failure": (
                trace[:2000] + "\n[trace excerpt cropped]\n" + trace[-4000:]
                if len(trace) > 6000
                else trace
            ),
        }
        for path, cases in reports.items()
        for node in cases
        for error in node
        if error.tag in {"failure", "error"}
        for trace in (error.text or "",)
    ]
    if (
        not focused
        and check_repair is None
        and (local := _developer_assertion(project, result, failures))
    ):
        return local

    def validate(value: BuildDiagnosis) -> None:
        """Reject invented paths and unsupported source ownership claims."""
        if not set(value.affected_paths) <= paths:
            raise ValueError(
                "Diagnosis must cite exact existing paths, never directories. "
                "Allowed paths: " + ", ".join(sorted(paths))
            )
        if (
            value.category in {"application", "verification"}
            and not value.affected_paths
        ):
            raise ValueError(
                "Source/test diagnoses require at least one affected path."
            )
        if value.category == "verification" and any(
            not path.startswith("verification/") for path in value.affected_paths
        ):
            raise ValueError("Verification diagnoses must identify frozen test paths.")
        if value.category == "application" and not any(
            path in {f.path for f in project.files} for path in value.affected_paths
        ):
            raise ValueError(
                "Application diagnoses require an application source path."
            )

    async def validate_response(value: BuildDiagnosis) -> None:
        """Apply the same source boundary checks before accepting a proposed patch."""
        validate(value)
        repair = value.repair if isinstance(value, DiagnosedRepair) else None
        if repair is not None:
            if value.category != "application" or check_repair is None:
                raise ValueError(
                    "Only a supported application diagnosis permits repair."
                )
            checked = check_repair(repair)
            if isawaitable(checked):
                await checked

    combined = check_repair is not None
    if combined and not focused and (patch := _unused_imports(project, result)):
        diagnostic = DiagnosedRepair(
            category="application",
            affected_paths=sorted({edit.path for edit in patch.edits}),
            explanation="Remove unused imports identified by the executed lint gate.",
            evidence="\n".join(
                line for line in result.log.splitlines() if line.startswith("F401 ")
            )[:3000],
            repair=patch,
        )
        await validate_response(diagnostic)
        return BuildDiagnosis.model_validate(diagnostic.model_dump(exclude={"repair"}))
    revision_messages = ()
    if (
        verification_revision
        and result.verification_sha256 == verification_revision.revised_sha256
        and result.failed_test_names
    ):
        revision_messages = (
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/diagnosis_messages",
                    "tested_fixture_revision",
                    revision=verification_revision.model_dump_json(
                        include={"changed_paths", "explanation", "revised_sha256"}
                    ),
                ),
            ),
        )
    check_data = result.model_dump(
        exclude={"attempt", "latency_ms", "test_reports", "log"}
    )
    # A missing named developer test can itself be the failing assertion.
    # Retain executed names while sending failure bodies only in the failure list.
    check_data["reported_tests"] = {
        path: [node.get("name") for node in cases] for path, cases in reports.items()
    }
    diagnostic_lines = []
    for line in diagnostic_log(result).splitlines():
        if line.startswith("AIAE_STEP_RESULT="):
            with suppress(ValueError, TypeError):
                step = json.loads(line.partition("=")[2])
                if isinstance(step, dict):
                    step.pop("latency_ms", None)
                    line = "AIAE_STEP_RESULT=" + json.dumps(step, sort_keys=True)
        diagnostic_lines.append(line)
    check_data["log"] = "\n".join(diagnostic_lines)
    # Preserve each failing assertion once when the XML repeats it in the traceback.
    for item in failures:
        if item["message"] and item["message"] in item["failure"]:
            item["message"] = None
    failure_context = json.dumps(failures, separators=(",", ":"))
    reported = {
        name.partition("[")[0]
        for name in (
            *result.failed_test_names,
            *(item["test"] for item in failures if item["test"]),
        )
    }
    native_cases = [case for case in verification.cases if case.test_name in reported]
    selected = (
        {case.test_id for case in native_cases}
        if reported
        and not result.timed_out
        and {c.test_name for c in native_cases} == reported
        else None
    )
    failing_scope = (
        verification.model_copy(
            update={
                "cases": native_cases,
                "platform_cases": [
                    case
                    for case in verification.platform_cases
                    if case.test_id in selected
                ],
            }
        )
        if selected
        else verification
    )
    static_failure = source_gate_failure(result)
    if (
        selected
        and not combined
        and reports
        and all(item["report"].startswith("acceptance/") for item in failures)
    ):
        # Drop routine installer output only for a completed setup. Retain
        # warnings, check diagnostics, server output and the acceptance log.
        before, setup_marker, rest = check_data["log"].partition("\nPhase: setup\n")
        setup, checks_marker, after = rest.partition("\nPhase: checks\n")
        if (
            setup_marker
            and checks_marker
            and "\nPhase: independent acceptance\n" in after
        ):
            receipts = "\n".join(
                line
                for line in setup.splitlines()
                if line.startswith(("Phase:", "AIAE_STEP_RESULT="))
                or re.search(r"error|warn|fail|conflict", line, re.I)
            )
            check_data["log"] = before + setup_marker + receipts + checks_marker + after
    check_context = json.dumps(check_data, sort_keys=True, separators=(",", ":"))
    context = (
        source_gate_context(request)
        if static_failure
        else verification_context(request, selected, include_visual_reference=combined)
    )
    context = _scenario_rows(pack_build_sources(context, executable_only=True))
    artifacts: dict[str, str | dict] = {}
    relevant_files = None
    if static_failure:
        # Lint, typecheck and build ran before any acceptance test. Keep the
        # public contract and explicit reads, but don't expand the frozen tests
        # into a broad application source lookup.
        relevant_files = {file.path for file in project.files}
    if selected and not combined and not static_failure:
        # Only the implicated test modules are needed for a broad source read.
        # Explicit file reads still cover the full frozen verification suite.
        with suppress(ValueError, SyntaxError):
            citations = verification_case_citations(verification, selected)
            if citations.keys() == selected:
                relevant_files = {file.path for file in project.files} | {
                    f"verification/{path}" for path, _ in citations.values()
                }
        context, artifacts = page_design_sources(
            context, include_prototype=True, failing_cases=selected
        )
    elif not combined and any(
        s.category == "build_task_scope" for s in request.sources
    ):
        # Keep every active test available when the failure is ambiguous, but
        # page supplementary designs instead of resending them on every read.
        context, artifacts = page_design_sources(context, include_prototype=True)
    # A verified static failure with exact compiler sites can start with the
    # numbered excerpts. The same source tools still expose the full project.
    diagnostics = "\n".join(
        [
            check_data["log"],
            *(item["failure"] or item["message"] or "" for item in failures),
        ]
    )
    sites = []
    if (
        static_failure
        and combined
        and result.project_sha256 == files_hash(project.files)
    ):
        sites = _compiler_locations(project.files, diagnostics)
    evidence = SourceEvidence(
        project,
        verification=() if combined else verification.files,
        inline_budget=INLINE_SOURCE_BUDGET
        if static_failure and combined and not sites
        else 0,
        artifacts=artifacts,
        relevant_files=relevant_files,
    )
    source_context = evidence.initial_context(
        (path for path, _ in sites),
        diagnostics=diagnostics,
        failing_tests=sorted(reported),
    )
    diagnosis_request = replace(
        context,
        response_schema=DiagnosedRepair if combined else BuildDiagnosis,
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_DIAGNOSIS)
        + (
            "\n"
            + load_agent_prompt(AgentPromptName.BUILD_REPAIR)
            + "\n\n"
            + load_agent_prompt(AgentPromptName.BUILD_DIAGNOSIS_REPAIR)
            if combined
            else ""
        ),
        messages=(
            *(
                m
                for m in request.messages[1:]
                if not (
                    static_failure
                    and m.text.startswith(
                        "Reviewed engineering choices and scope dispositions"
                    )
                )
            ),
            *revision_messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/diagnosis_messages",
                    "current_source",
                    prompt_project_project=source_context,
                    verification_metadata=(
                        verification.model_dump_json(include={"contract"})
                        if static_failure
                        else failing_scope.model_dump_json(exclude={"files"})
                    ),
                    check_feedback_result=check_context,
                    dumps_failures=failure_context,
                ),
            ),
        ),
    )

    async def reconsider() -> BuildDiagnosis:
        """Use one smaller structured request when the usual repair route stalls."""
        examples = failures[:4]
        failed_names = {
            item["test"].partition("[")[0] for item in examples if item["test"]
        } or reported
        selected = {
            case.test_id
            for case in verification.cases
            if case.test_name in failed_names
        }
        evidence_text = [
            text
            for item in examples
            for text in (item["message"], item["failure"])
            if text
        ]
        runner_lines = [line for line in diagnostic_lines if line.strip()]
        if not evidence_text:
            evidence_text = runner_lines
        native = [" ".join(text.split()) for text in evidence_text]

        def validate_focused(value: BuildDiagnosis) -> None:
            """Validate that a proposed repair is backed by the failed check."""
            validate(value)
            if value.category in {"application", "verification", "transient"}:
                quote = " ".join(value.evidence.split())
                if len(quote) < 8 or not any(
                    quote in observation for observation in native
                ):
                    raise ValueError(
                        "Quote the actual failing test or runner evidence."
                    )

        from core.v1.services.build.prompt_context import stable_build_prefix

        scoped = stable_build_prefix(
            _scenario_rows(verification_context(request, selected or None))
        )
        scoped = replace(
            scoped,
            response_schema=BuildDiagnosis,
            recovery=True,
            model=diagnosis_request.model,
            thinking_level=diagnosis_request.thinking_level,
            system_instruction=render_prompt(
                "build/diagnosis_messages", "focused_reassessment"
            ),
            messages=(
                *revision_messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "build/diagnosis_messages",
                        "current_source",
                        prompt_project_project=source_context,
                        verification_metadata=json.dumps(
                            sorted(selected), separators=(",", ":")
                        ),
                        check_feedback_result=json.dumps(
                            {
                                "exit_code": result.exit_code,
                                "reported_test_failures": len(failures),
                                "shown_test_failures": len(examples),
                                "runner_tail": "\n".join(runner_lines)[-4000:],
                            },
                            separators=(",", ":"),
                        ),
                        dumps_failures=json.dumps(examples, separators=(",", ":")),
                    ),
                ),
            ),
        )
        try:
            return await generate_checked(
                provider, scoped, validate_focused, max_attempts=1
            )
        except ProviderUnavailableError as error:
            if error.error_code not in {
                "provider_invalid_response",
                "provider_output_truncated",
            }:
                raise
            return BuildDiagnosis(
                category="unknown",
                explanation="The focused check could not establish a supported repair.",
                evidence=(
                    evidence_text[0][:3000]
                    if evidence_text
                    else f"Runner exit code {result.exit_code}."
                ),
            )

    cache = None
    if cache_root is not None and not result.timed_out and result.executor_sha256:
        digest = request_digest(
            diagnosis_request,
            provider,
            policy="failure-diagnosis-v7",
            executor=result.executor_sha256,
            repair=combined,
            **({"focused": True} if focused else {}),
            source=files_hash(project.files),
            suite=files_hash(verification.files),
        )
        cache = cache_root / "failure-diagnoses" / (digest + ".json")
        with suppress(OSError, ValueError):
            schema = DiagnosedRepair if combined else BuildDiagnosis
            cached = schema.model_validate_json(cache.read_text())
            if focused or cached.category in {"application", "verification"}:
                await validate_response(cached)
                return BuildDiagnosis.model_validate(
                    cached.model_dump(exclude={"repair"})
                )
    if focused:
        diagnosis = await reconsider()
    else:
        try:
            diagnosis = await evidence.generate(
                provider,
                diagnosis_request,
                validate_response,
                prefer_targeted_read=True,
                lookup_cache=cache.with_suffix(".reads.json") if cache else None,
            )
        except ProviderUnavailableError as error:
            # A rejected combined diagnosis and source patch stays rejected.
            if combined or error.error_code not in {
                "provider_invalid_response",
                "provider_output_truncated",
            }:
                raise
            diagnosis = await reconsider()
        else:
            if diagnosis.category == "unknown" and (failures or diagnostics.strip()):
                second = await reconsider()
                if second.category in {"application", "verification", "transient"}:
                    diagnosis = second
    if cache is not None and (
        focused or diagnosis.category in {"application", "verification"}
    ):
        with suppress(OSError):
            # Keep the verified edit with its exact failure. Revalidate it on use,
            # but never repeat the patch in later prompts or public diagnoses.
            schema = DiagnosedRepair if combined else BuildDiagnosis
            save_snapshot(
                cache,
                schema.model_validate(
                    diagnosis.model_dump(exclude={"source_requests"})
                ),
            )
    return BuildDiagnosis.model_validate(
        diagnosis.model_dump(exclude={"repair", "source_requests"})
    )
