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
from core.v1.services.build.editing import ProjectRepair
from core.v1.services.build.model_generation import check_feedback
from core.v1.services.build.schemas import (
    BuildCheck,
    BuildDiagnosis,
    BuildProject,
    VerificationRevision,
    VerificationSuite,
)
from core.v1.services.build.source_evidence import SourceEvidence
from core.v1.services.build.structured_generation import (
    generate_checked,
    request_digest,
)
from core.v1.services.build.validation import files_hash
from core.v1.services.build.verification_generation import verification_context
from utils.v1.errors import ProviderUnavailableError


class DiagnosedRepair(BuildDiagnosis):
    """Offer an optional source patch without authorizing test or runtime edits."""

    repair: ProjectRepair | None = None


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
                    failures.add((path, case.get("classname", ""), name, message))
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


def reject_repeated_source_failure(
    source_sha256: str, current: BuildCheck, history: Iterable[BuildCheck]
) -> None:
    """Reject a patch that restores bytes rejected by the same source gates."""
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
            and source_gate_failure(check)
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
        for path, raw in result.test_reports.items()
        for node in fromstring(raw).iter("testcase")
        for error in node
        if error.tag in {"failure", "error"}
        for trace in (error.text or "",)
    ]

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
    check_data = json.loads(
        check_feedback(result.model_copy(update={"test_reports": {}}))
    )
    check_data.pop("attempt")
    check_data.pop("latency_ms")
    diagnostic_lines = []
    for line in check_data["log"].splitlines():
        if line.startswith("AIAE_STEP_RESULT="):
            with suppress(ValueError, TypeError):
                step = json.loads(line.partition("=")[2])
                if isinstance(step, dict):
                    step.pop("latency_ms", None)
                    line = "AIAE_STEP_RESULT=" + json.dumps(step, sort_keys=True)
        diagnostic_lines.append(line)
    check_data["log"] = "\n".join(diagnostic_lines)
    check_context = json.dumps(check_data, sort_keys=True)
    failure_context = json.dumps(failures)
    evidence = SourceEvidence(
        project, verification=() if combined else verification.files
    )
    diagnostics = "\n".join(
        [
            *(
                line
                for line in result.log.splitlines()
                if not line.startswith("AIAE_NATIVE_REPORT=")
            ),
            *(item["failure"] or item["message"] or "" for item in failures),
        ]
    )
    source_context = evidence.initial_context(
        (), diagnostics=diagnostics, failing_tests=result.failed_test_names
    )
    diagnosis_request = replace(
        verification_context(request, include_visual_reference=combined),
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
            *request.messages[1:],
            *revision_messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/diagnosis_messages",
                    "current_source",
                    prompt_project_project=source_context,
                    verification_metadata=verification.model_dump_json(
                        exclude={"files"}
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
        }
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
        runner_lines = [
            line
            for line in result.log.splitlines()
            if line.strip() and not line.startswith("AIAE_NATIVE_REPORT=")
        ]
        if not evidence_text:
            evidence_text = runner_lines
        native = [" ".join(text.split()) for text in evidence_text]

        def validate_focused(value: BuildDiagnosis) -> None:
            validate(value)
            if value.category in {"application", "verification", "transient"}:
                quote = " ".join(value.evidence.split())
                if len(quote) < 8 or not any(
                    quote in observation for observation in native
                ):
                    raise ValueError(
                        "Quote the actual failing test or runner evidence."
                    )

        scoped = verification_context(request, selected)
        scoped = replace(
            scoped,
            response_schema=BuildDiagnosis,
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
                        verification_metadata=json.dumps(sorted(selected)),
                        check_feedback_result=json.dumps(
                            {
                                "exit_code": result.exit_code,
                                "runner_tail": "\n".join(runner_lines)[-4000:],
                            }
                        ),
                        dumps_failures=json.dumps(examples),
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
            policy="failure-diagnosis-v1",
            repair=combined,
            **({"focused": True} if focused else {}),
            source=files_hash(project.files),
            suite=files_hash(verification.files),
        )
        cache = cache_root / "failure-diagnoses" / (digest + ".json")
        with suppress(OSError, ValueError):
            cached = BuildDiagnosis.model_validate_json(cache.read_text())
            validate(cached)
            if focused or cached.category in {"application", "verification"}:
                return cached
    if focused:
        diagnosis = await reconsider()
    else:
        try:
            diagnosis = await evidence.generate(
                provider, diagnosis_request, validate_response
            )
        except ProviderUnavailableError as error:
            # A rejected combined diagnosis and source patch stays rejected.
            if combined or error.error_code not in {
                "provider_invalid_response",
                "provider_output_truncated",
            }:
                raise
            diagnosis = await reconsider()
    if cache is not None and (
        focused or diagnosis.category in {"application", "verification"}
    ):
        with suppress(OSError):
            save_snapshot(
                cache,
                BuildDiagnosis.model_validate(diagnosis.model_dump(exclude={"repair"})),
            )
    return diagnosis
