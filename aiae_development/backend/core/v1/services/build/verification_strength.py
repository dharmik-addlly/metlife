"""Execute model-designed negative controls without changing baseline source or QA.

Each bounded experiment runs the original acceptance suite against a disposable
mutant. Only an actual mapped assertion failure demonstrates fault sensitivity.
"""

import ast
import hashlib
import json
import re
import textwrap
from collections import Counter
from dataclasses import replace
from difflib import unified_diff
from functools import partial
from pathlib import Path, PurePosixPath
from uuid import NAMESPACE_URL, uuid5
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from pydantic import Field

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.editing import FileEdit, ProjectRepair, apply_repair
from core.v1.services.build.model_generation import check_feedback, generate_checked
from core.v1.services.build.native_contract import (
    cited_developer_test_names,
    profile_hash,
)
from core.v1.services.build.runner import DockerBuildRunner
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildCheck,
    BuildDiagnosis,
    BuildModel,
    BuildProject,
    VerificationControlReview,
    VerificationExperiment,
    VerificationSuite,
)
from core.v1.services.build.validation import executor_identity, files_hash
from core.v1.services.build.verification_integrity import verification_case_citations
from core.v1.services.requirements.baseline_contract import scenario_conditions
from core.v1.services.requirements.case_baseline import case_sections
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.errors import ConflictError


class VerificationChallenge(BuildModel):
    """Describe one broken implementation and its expected failing cases."""

    title: str = Field(min_length=1)
    expected_test_ids: list[str] = Field(min_length=1)
    edits: list[FileEdit] = Field(min_length=1, max_length=3)


class VerificationChallenges(BuildModel):
    """Keep experiments bounded by operator policy rather than model preference."""

    experiments: list[VerificationChallenge] = Field(min_length=1, max_length=3)


def mutation_path(path: str) -> bool:
    """Scope control design to production source rather than unrelated test assets."""
    path = PurePosixPath(path)
    return not (
        any(p.lower() in {"tests", "test", "__tests__"} for p in path.parts)
        or path.suffix.lower()
        in {".json", ".toml", ".yaml", ".yml", ".xml", ".md", ".txt", ".lock"}
        or path.name.startswith(("test", "conftest", "pytest"))
        or path.name in {"prototype.html", "Dockerfile", "Makefile"}
        or ".test." in path.name
        or ".spec." in path.name
    )


def _complete_probe(check: BuildCheck, expected_ids: set[str]) -> bool:
    """Only interpret a fault when every selected case produced usable evidence."""
    return (
        check.purpose == "negative_control"
        and bool(expected_ids)
        and set(check.executed_test_ids or ()) == expected_ids
        and check.tests_run >= len(expected_ids)
        and not (check.timed_out or check.errors or check.skipped)
        # A runner error can leave assertion failures in a partial report.
        and check.exit_code == (1 if check.failures else 0)
    )


def surviving_controls(bundle: BuildBundle | None) -> list[VerificationExperiment]:
    """Bind a measured survivor to the exact baseline, protected files and runner."""
    if bundle is None or bundle.status != "checks_failed":
        return []
    baseline = bundle.checks[-1]
    if (
        not baseline.passed
        or baseline.project_sha256 != files_hash(bundle.project.files)
        or baseline.verification_sha256 != files_hash(bundle.verification.files)
    ):
        return []
    survivors = []
    for item in bundle.verification_experiments:
        if item.detected:
            continue
        trial = item.check
        paths = set(item.verification_files)
        files = [f for f in bundle.verification.files if f.path in paths]
        if (
            not item.control_reviews
            or item.control_reviews[-1].verdict != "coverage_gap"
            or not item.trials
            or item.trials[-1] != trial
            or not _complete_probe(trial, set(item.expected_test_ids))
            or trial.exit_code != 0
            or not files
            or len(files) != len(paths)
            or files_hash(files) != trial.verification_sha256
            or files_hash(item.mutant.files) != trial.project_sha256
            or trial.project_sha256 == baseline.project_sha256
            or (
                trial.image_id,
                trial.runtime_id,
                trial.runtime_sha256,
                trial.executor_sha256,
            )
            != (
                baseline.image_id,
                baseline.runtime_id,
                baseline.runtime_sha256,
                baseline.executor_sha256,
            )
        ):
            # Runner failures and ambiguous outcomes do not authorize fixture edits.
            return []
        survivors.append(item)
    return survivors


def control_diagnosis(
    suite: VerificationSuite, controls: list[VerificationExperiment]
) -> BuildDiagnosis | None:
    """Route a contract-cited surviving fault to its mapped independent fixtures."""
    if not controls:
        return None
    ids = {key for item in controls for key in item.expected_test_ids}
    cited = verification_case_citations(suite, ids)
    if set(cited) != ids or any(
        not _complete_probe(item.check, set(item.expected_test_ids))
        or item.check.failures
        or not item.control_reviews
        or item.control_reviews[-1].verdict != "coverage_gap"
        or set(item.control_reviews[-1].case_quotes) != set(item.expected_test_ids)
        for item in controls
    ):
        return None
    return BuildDiagnosis(
        category="verification",
        explanation="A measured mutation survived the mapped acceptance case.",
        evidence=json.dumps(
            [
                {
                    "cases": item.expected_test_ids,
                    "approved_case_quotes": item.control_reviews[-1].case_quotes,
                    "fault": item.title,
                    "review": item.control_reviews[-1].explanation,
                }
                for item in controls
            ],
            ensure_ascii=False,
        )[:3000],
        affected_paths=sorted({"verification/" + path for path, _ in cited.values()}),
    )


def _setup_expects_email(body: str, actual: str) -> bool:
    """Read only literal expected fields from a named, frozen acceptance case."""
    for node in ast.walk(ast.parse(textwrap.dedent(body))):
        if (
            not isinstance(node, ast.Call)
            or not isinstance(node.func, ast.Name)
            or node.func.id != "assert_http_setup"
        ):
            continue
        for arg in node.keywords:
            if arg.arg != "expected_fields" or not isinstance(arg.value, ast.Dict):
                continue
            for field, value in zip(arg.value.keys, arg.value.values, strict=True):
                if (
                    isinstance(field, ast.Constant)
                    and field.value == "email"
                    and isinstance(value, ast.Constant)
                    and value.value == actual
                ):
                    return True
    return False


def _approved_email_example(
    request: AIRequest, suite: VerificationSuite, case_ids: set[str], actual: str
) -> bool:
    """Require agreement between the approved outcome and its frozen HTTP setup."""
    sources = {s.category: str(s.content) for s in request.sources}
    outcomes = {
        key: then
        for key, _, _, then in scenario_conditions(
            sources.get("requirement_baseline", "")
        )
    }
    try:
        sections = case_sections(sources.get("test_case_baseline", ""))
        citations = verification_case_citations(suite, case_ids)
        for key, (_, body) in citations.items():
            section = sections.get(key, "")
            links = re.search(r"(?m)^- \*\*Scenarios:\*\* (.+)$", section)
            if not links or actual not in section:
                continue
            if not any(
                re.search(
                    r"\bemail " + re.escape(actual) + r"(?![\w@.-])",
                    outcomes.get(ref, ""),
                )
                for ref in links[1].split(", ")
            ):
                continue
            if _setup_expects_email(body, actual):
                return True
    except ValueError, SyntaxError, RecursionError:
        return False
    return False


def _reported_developer_test(
    check: BuildCheck, diagnosis: BuildDiagnosis
) -> str | None:
    """Bind a trusted assertion to the original JUnit report and test name."""
    missing = (
        "Native evidence rejected: Missing native acceptance report: acceptance.xml; "
        "Native reports did not execute every frozen acceptance case."
    )
    if check.errors and missing not in check.log.splitlines():
        return None
    try:
        report = fromstring(check.test_reports["developer/backend.xml"])
    except ParseError, DefusedXmlException, ValueError:
        return None
    failures = [
        (case.get("name"), failure.text)
        for case in report.iter("testcase")
        for failure in case
        if failure.tag in {"failure", "error"}
    ]
    if len(failures) != 1:
        return None
    name, text = failures[0]
    if text and text.strip().endswith(diagnosis.evidence):
        return name
    return None


def reconcile_developer_example(
    project: BuildProject,
    suite: VerificationSuite,
    check: BuildCheck,
    diagnosis: BuildDiagnosis,
    request: AIRequest,
    profile: BuildRuntimeProfile,
    case_ids: set[str],
    protected_paths: frozenset[str],
) -> BuildProject | None:
    """Correct only a generated test's contradictory casing of an approved example."""
    if (
        profile.id != "react-fastapi"
        or check.purpose != "baseline"
        or check.timed_out
        or check.exit_code != 1
        or check.failures != 1
        or check.skipped
        or check.errors > 1
        or check.executed_test_ids
        or check.failed_test_names
        or check.project_sha256 != files_hash(project.files)
        or check.verification_sha256 != files_hash(suite.files)
        or "developer/backend.xml" not in check.test_reports
        or any(not path.startswith("developer/") for path in check.test_reports)
        or diagnosis.category != "application"
        or len(diagnosis.affected_paths) != 1
    ):
        return None
    test_name = _reported_developer_test(check, diagnosis)
    if not test_name:
        return None
    [path] = diagnosis.affected_paths
    if path in protected_paths or not any(
        PurePosixPath(path).match(pattern) for pattern in profile.developer_test_globs
    ):
        return None
    location = re.search(
        re.escape(path) + r":(\d+): AssertionError\Z", diagnosis.evidence
    )
    mismatch = re.search(
        r"(?m)^E +AssertionError: assert '([\w.+-]+@[\w.-]+)' == '([\w.+-]+@[\w.-]+)'$",
        diagnosis.evidence,
    )
    if not location or not mismatch:
        return None
    actual, expected = mismatch.groups()
    if (
        actual == expected
        or actual.lower() != expected
        or not _approved_email_example(request, suite, case_ids, actual)
    ):
        return None
    file = next((f for f in project.files if f.path == path), None)
    if not file or not any(path in task.paths for task in project.tasks):
        return None
    try:
        functions = ast.parse(file.content).body
    except SyntaxError, RecursionError:
        return None
    for fn in functions:
        if not isinstance(fn, ast.FunctionDef) or fn.name != test_name:
            continue
        if not fn.lineno <= int(location[1]) <= fn.end_lineno:
            continue
        edits = []
        matched = False
        assertions = {node.test for node in fn.body if isinstance(node, ast.Assert)}
        for node in ast.walk(fn):
            if (
                not isinstance(node, ast.Compare)
                or len(node.ops) != 1
                or not isinstance(node.ops[0], ast.Eq)
            ):
                continue
            left, right = node.left, node.comparators[0]
            if not isinstance(right, ast.Constant) or right.value != expected:
                continue
            if (
                isinstance(left, ast.Subscript)
                and isinstance(left.slice, ast.Constant)
                and left.slice.value == "email"
            ):
                matched |= node in assertions and node.lineno == int(location[1])
            elif not isinstance(left, ast.Attribute) or left.attr != "email":
                continue
            old = ast.get_source_segment(file.content, node)
            if not old or old.count(expected) != 1 or file.content.count(old) != 1:
                return None
            edits.append(
                FileEdit(
                    path=path, old_text=old, new_text=old.replace(expected, actual)
                )
            )
        if matched and any(
            isinstance(node, ast.Constant) and node.value == actual
            for node in ast.walk(fn)
        ):
            return apply_repair(
                project, ProjectRepair(edits=edits), protected_paths=protected_paths
            )
    return None


def strengthen_developer_test(
    project: BuildProject,
    suite: VerificationSuite,
    baseline: BuildCheck,
    controls: list[VerificationExperiment],
    profile: BuildRuntimeProfile,
    protected_paths: frozenset[str],
) -> BuildProject | None:
    """Try one strict comparison in the developer test cited by the missed case."""
    ids = {key for item in controls for key in item.expected_test_ids}
    cited = verification_case_citations(suite, ids)
    if (
        not profile.acceptance_server
        or not baseline.passed
        or baseline.project_sha256 != files_hash(project.files)
        or baseline.verification_sha256 != files_hash(suite.files)
        or control_diagnosis(suite, controls) is None
    ):
        return None
    names = cited_developer_test_names(
        baseline.test_reports,
        profile.developer_reports,
        [body for _, body in cited.values()],
    )
    if len(names) != 1:
        return None
    [name] = names
    edits = []
    matched = False
    for file in project.files:
        if (
            file.path in protected_paths
            or not file.path.endswith(".py")
            or name not in file.content
            or not any(
                PurePosixPath(file.path).match(pattern)
                for pattern in profile.developer_test_globs
            )
        ):
            continue
        try:
            functions = ast.parse(file.content).body
        except SyntaxError:
            return None
        for test in functions:
            if (
                not isinstance(test, (ast.FunctionDef, ast.AsyncFunctionDef))
                or test.name != name
            ):
                continue
            if matched:
                return None
            matched = True
            for node in ast.walk(test):
                if not isinstance(node, ast.Assert) or not isinstance(
                    node.test, ast.Compare
                ):
                    continue
                ops = node.test.ops
                if len(ops) != 1 or not isinstance(ops[0], (ast.GtE, ast.LtE)):
                    continue
                operator = ">=" if isinstance(ops[0], ast.GtE) else "<="
                old = ast.get_source_segment(file.content, node.test)
                left_text = ast.get_source_segment(file.content, node.test.left)
                right_text = ast.get_source_segment(
                    file.content, node.test.comparators[0]
                )
                if not old or not left_text or not right_text:
                    continue
                between = old[len(left_text) : -len(right_text)]
                if between.strip() == operator and file.content.count(old) == 1:
                    new = (
                        left_text + between.replace(operator, operator[0]) + right_text
                    )
                    edits.append(FileEdit(path=file.path, old_text=old, new_text=new))
    if len(edits) == 1:
        return apply_repair(project, ProjectRepair(edits=edits))
    return None


def _saved_probe(
    root: Path,
    mutant: BuildProject,
    suite: VerificationSuite,
    runner: DockerBuildRunner,
) -> BuildCheck | None:
    """Reuse a measured trial only when its source, case selection and runner match."""
    source_sha = files_hash(mutant.files)
    suite_sha = files_hash(suite.files)
    executor = executor_identity()
    profile = getattr(runner, "profile", None)
    runtime_sha = profile_hash(profile) if profile else None
    case_ids = {case.test_id for case in suite.cases}
    for path in sorted(root.glob("trial-*.json")):
        try:
            check = BuildCheck.model_validate_json(path.read_bytes())
        except OSError, ValueError:
            continue
        if (
            _complete_probe(check, case_ids)
            and check.project_sha256 == source_sha
            and check.verification_sha256 == suite_sha
            and check.executor_sha256 == executor
            and check.image_id == getattr(runner, "image_id", None)
            and check.runtime_sha256 == runtime_sha
            and (check.exit_code == 0 or check.failed_test_names)
        ):
            return check
    return None


def _challenge_suite(suite: VerificationSuite) -> VerificationSuite:
    """Limit design prompts to relevant test partitions and shared helpers."""
    ids = {case.test_id for case in suite.cases}
    try:
        citations = verification_case_citations(suite, ids)
    except SyntaxError, ValueError:
        return suite
    if citations.keys() != ids:
        return suite
    partitions = {path.partition("/")[0] for path, _ in citations.values()}
    if not all(part.startswith("part-") and part[5:].isdigit() for part in partitions):
        return suite
    files = []
    for file in suite.files:
        part = file.path.partition("/")[0]
        if part in partitions or not (part.startswith("part-") and part[5:].isdigit()):
            files.append(file)
    return suite.model_copy(update={"files": files})


async def assess_verification(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    suite: VerificationSuite,
    runner: DockerBuildRunner,
    workspace: Path,
    count: int,
    *,
    previous: BuildBundle | None = None,
    replay_from: tuple[BuildProject, list[VerificationExperiment]] | None = None,
) -> list[VerificationExperiment]:
    """Require actual mapped assertion failures; crashes never establish sensitivity."""
    if not suite.cases:
        # Documentation and deployment tasks can have only deferred cases.
        # Their cumulative native checks still run before this assessment.
        return []
    request = replace(
        request,
        sources=tuple(
            source
            for source in request.sources
            if source.category in {"requirement_baseline", "test_case_baseline"}
        ),
    )
    retained = replay_from[1] if replay_from else surviving_controls(previous)
    original_project = (
        replay_from[0] if replay_from else previous.project if previous else None
    )
    approved_cases = {
        key: body
        for source in request.sources
        if source.category == "test_case_baseline"
        for key, body in case_sections(str(source.content)).items()
    }
    names = {case.test_id: case.test_name for case in suite.cases}
    if names.keys() <= approved_cases.keys():
        request = replace(
            request,
            sources=tuple(
                replace(
                    source,
                    content="\n".join(
                        body
                        for key, body in case_sections(str(source.content)).items()
                        if key in names
                    ),
                )
                if source.category == "test_case_baseline"
                else source
                for source in request.sources
            ),
        )
    challenge_json = _challenge_suite(suite).model_dump_json()
    name_counts = Counter(names.values())
    aliases = {name: key for key, name in names.items() if name_counts[name] == 1}
    source_json = project.model_copy(
        update={"files": [file for file in project.files if mutation_path(file.path)]}
    ).model_dump_json()
    names_json = json.dumps(names, ensure_ascii=False, separators=(",", ":"))
    mutation_source = AISource(
        uuid5(NAMESPACE_URL, "mutation-source:" + source_json),
        "mutation-source.json",
        "mutation_source",
        "application/json",
        source_json,
    )
    challenge_source = AISource(
        uuid5(NAMESPACE_URL, "challenge-suite:" + challenge_json),
        "challenge-suite.json",
        "challenge_suite",
        "application/json",
        challenge_json,
    )
    digest = hashlib.sha256(
        (
            files_hash(project.files)
            + files_hash(suite.files)
            + challenge_json
            + load_agent_prompt(AgentPromptName.BUILD_SENSITIVITY)
            + load_agent_prompt(AgentPromptName.BUILD_SENSITIVITY_REVIEW)
            + json.dumps(sorted(names.items()))
            + json.dumps(
                [(str(s.artifact_id), str(s.content)) for s in request.sources]
            )
            + "".join(
                item.check.project_sha256
                + item.check.verification_sha256
                + (
                    item.control_reviews[-1].model_dump_json()
                    if item.control_reviews
                    else ""
                )
                + json.dumps(item.expected_test_ids)
                for item in retained
            )
            + str(count)
            + (gemini_config.GEMINI_REVIEW_MODEL or request.model)
            + gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            + request.model
            + executor_identity()
            + str(getattr(runner, "image_id", ""))
            + (
                runner.profile.model_dump_json()
                if getattr(runner, "profile", None) is not None
                else ""
            )
        ).encode()
    ).hexdigest()
    folder = workspace / ("sensitivity-" + digest)
    folder.mkdir(parents=True, exist_ok=True)
    plan_path = folder / "plan.json"

    def validate(plan: VerificationChallenges, expected_count: int = count) -> None:
        """Constrain experiments to original cases and existing production code."""
        if len(plan.experiments) != expected_count:
            raise ValueError(f"Return exactly {expected_count} bounded experiments.")
        for experiment in plan.experiments:
            # Bind exact native-name aliases to existing immutable case identities.
            # Unknown or ambiguous names still fail; no case or result is invented.
            experiment.expected_test_ids = list(
                dict.fromkeys(
                    aliases.get(key, key) for key in experiment.expected_test_ids
                )
            )
            if not set(experiment.expected_test_ids) <= names.keys():
                raise ValueError(
                    "expected_test_ids must use TC identifiers, never function names "
                    "or REQ/SC identifiers. Exact allowed TC-to-test mapping: "
                    + str(names)
                )
            for edit in experiment.edits:
                if not mutation_path(edit.path):
                    raise ValueError("Mutate implementation code, not tests or assets.")
            mutant = apply_repair(project, ProjectRepair(edits=experiment.edits))
            for file in mutant.files:
                if file.path.endswith(".py"):
                    compile(file.content, file.path, "exec")

    additional = 0 if replay_from else max(0, count - len(retained))
    fresh = []
    if additional and plan_path.is_file():
        plan = VerificationChallenges.model_validate_json(plan_path.read_text())
        validate(plan, additional)
        fresh = plan.experiments
    elif additional:
        plan = await generate_checked(
            provider,
            replace(
                request,
                response_schema=VerificationChallenges,
                sources=(mutation_source, challenge_source, *request.sources),
                system_instruction=load_agent_prompt(AgentPromptName.BUILD_SENSITIVITY),
                model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
                thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                messages=(
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "build/verification_strength_messages",
                            "create_exactly",
                            count=f"{additional}",
                            str_names=names_json,
                            source_json="",
                            suite_model_dump_json="",
                        ),
                    ),
                ),
            ),
            lambda value: validate(value, additional),
        )
        save_snapshot(plan_path, plan)
        fresh = plan.experiments

    async def run_probe(
        index: int, experiment: VerificationChallenge | VerificationExperiment
    ) -> VerificationExperiment:
        """Isolate each experiment while chaining its own redesign and retry."""

        path = folder / f"result-{index}.json"
        if path.is_file():
            return VerificationExperiment.model_validate_json(path.read_bytes())
        attempt_root = folder / f"probe-{index}"
        attempt_root.mkdir(exist_ok=True)
        trials = []
        control_reviews = []
        for revision in range(2):
            replay = isinstance(experiment, VerificationExperiment)
            if replay:
                assert original_project is not None
                original = {f.path: f for f in original_project.files}
                current = {f.path: f for f in project.files}
                changed = [
                    f for f in experiment.mutant.files if f != original.get(f.path)
                ]
                if not changed or any(
                    not mutation_path(f.path)
                    or current.get(f.path) != original.get(f.path)
                    for f in changed
                ):
                    raise ConflictError(
                        "The saved negative control no longer matches its source."
                    )
                mutant = apply_repair(project, ProjectRepair(replace_files=changed))
                design = json.dumps(
                    {
                        "title": experiment.title,
                        "expected_test_ids": experiment.expected_test_ids,
                        "changes": {
                            f.path: list(
                                unified_diff(
                                    original[f.path].content.splitlines(),
                                    f.content.splitlines(),
                                    lineterm="",
                                )
                            )
                            for f in changed
                        },
                    },
                    ensure_ascii=False,
                )
            else:
                mutant = apply_repair(project, ProjectRepair(edits=experiment.edits))
                design = experiment.model_dump_json()
            selected_names = {names[key] for key in experiment.expected_test_ids}
            all_names = set(names.values())
            selected_files = [
                file
                for file in suite.files
                if any(name in file.content for name in selected_names)
                or not any(name in file.content for name in all_names)
            ]
            selected_suite = suite.model_copy(
                update={
                    "files": selected_files,
                    "cases": [
                        case
                        for case in suite.cases
                        if case.test_id in experiment.expected_test_ids
                    ],
                }
            )
            run_index = (
                max(
                    (
                        int(p.name.removeprefix("attempt-"))
                        for p in attempt_root.glob("attempt-*")
                        if p.name.removeprefix("attempt-").isdigit()
                    ),
                    default=-1,
                )
                + 1
            )
            # A pre-upgrade survivor needs contract adjudication. Its original
            # measurement suffices only when all checked bytes and runner inputs match.
            saved = _saved_probe(attempt_root, mutant, selected_suite, runner)
            check = saved or (
                experiment.check
                if replay
                and previous is not None
                and replay_from is None
                and previous.checks[-1].project_sha256 == files_hash(project.files)
                and experiment.check.verification_sha256 == files_hash(selected_files)
                and experiment.check.image_id == getattr(runner, "image_id", None)
                and experiment.check.executor_sha256 == executor_identity()
                and previous.runtime == getattr(runner, "profile", None)
                else await runner.check(
                    mutant,
                    selected_suite,
                    attempt_root,
                    run_index,
                    negative_control=True,
                )
            )
            trials.append(check)
            if saved is None and not replay:
                save_snapshot(attempt_root / f"design-{run_index}.json", experiment)
            if saved is None:
                save_snapshot(attempt_root / f"trial-{run_index}.json", check)
            complete = _complete_probe(check, set(experiment.expected_test_ids))
            if not complete:
                # Keep the trial for diagnosis. No AI redesign can supply missing
                # execution evidence, and a resumed run must repeat this probe.
                detected = False
                break
            detected = check.failures > 0 and bool(
                selected_names & set(check.failed_test_names)
            )
            inconclusive = check.failures > 0 and not detected
            if (
                replay
                and previous is not None
                and replay_from is None
                and not detected
                and not inconclusive
                and previous.project.files == project.files
                and set(experiment.control_reviews[-1].case_quotes)
                == set(experiment.expected_test_ids)
                and all(
                    quote and quote in approved_cases.get(key, "")
                    for key, quote in experiment.control_reviews[-1].case_quotes.items()
                )
            ):
                control_reviews.append(experiment.control_reviews[-1])
            elif not detected and not inconclusive and replay_from is None:
                baseline_files = {file.path: file.content for file in project.files}
                mutant_files = {file.path: file.content for file in mutant.files}
                mapped_cases = {
                    key: approved_cases[key]
                    for key in experiment.expected_test_ids
                    if key in approved_cases
                }

                def validate_review(
                    value: VerificationControlReview,
                    baseline_files: dict[str, str] = baseline_files,
                    mutant_files: dict[str, str] = mutant_files,
                ) -> None:
                    """Require source evidence for an equivalent controlled fault."""
                    if value.verdict == "equivalent" and not value.evidence:
                        raise ValueError(
                            "Equivalence requires exact surviving source guards."
                        )
                    for item in value.evidence:
                        if item.quote not in baseline_files.get(
                            item.path, ""
                        ) or item.quote not in mutant_files.get(item.path, ""):
                            raise ValueError(
                                "Quote guards present in both baseline and mutant."
                            )

                control_review = await generate_checked(
                    provider,
                    replace(
                        request,
                        response_schema=VerificationControlReview,
                        sources=(mutation_source, *request.sources),
                        system_instruction=load_agent_prompt(
                            AgentPromptName.BUILD_SENSITIVITY_REVIEW
                        ),
                        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
                        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                        messages=(
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "build/verification_strength_messages",
                                    "baseline_source",
                                    approved=json.dumps(
                                        mapped_cases,
                                        ensure_ascii=False,
                                        separators=(",", ":"),
                                    ),
                                    source_json="",
                                    experiment_model_dump_json=design,
                                    selected_suite_model_dump_json=selected_suite.model_dump_json(),
                                    check_model_dump_json=check_feedback(check),
                                ),
                            ),
                        ),
                    ),
                    validate_review,
                )
                if control_review.verdict == "coverage_gap":
                    if mapped_cases.keys() != set(experiment.expected_test_ids):
                        control_review = VerificationControlReview(
                            verdict="unknown",
                            explanation="Missing approved case evidence.",
                        )
                    else:
                        case_quotes = {
                            key: body.partition("\n- **Expected result:**")[2]
                            .strip()
                            .split("\n", 1)[0]
                            or body.strip()
                            for key, body in mapped_cases.items()
                        }
                        control_review = control_review.model_copy(
                            update={"case_quotes": case_quotes}
                        )
                control_reviews.append(control_review)
                save_snapshot(attempt_root / "control-review.json", control_review)
                inconclusive = control_review.verdict == "equivalent"
            if replay_from or detected or not inconclusive or revision == 1:
                break
            original_ids = set(experiment.expected_test_ids)

            def validate_redesign(
                value: VerificationChallenges,
                original_ids: set[str] = original_ids,
                ineffective: str | None = files_hash(mutant.files)
                if control_reviews and control_reviews[-1].verdict == "equivalent"
                else None,
            ) -> None:
                """Bind a redesigned fault to its original acceptance cases."""
                validate(value, 1)
                if (
                    ineffective is not None
                    and files_hash(
                        apply_repair(
                            project, ProjectRepair(edits=value.experiments[0].edits)
                        ).files
                    )
                    == ineffective
                ):
                    raise ValueError(
                        "The redesigned fault must change the equivalent mutation."
                    )
                if set(value.experiments[0].expected_test_ids) != original_ids:
                    raise ValueError(
                        "Redesign must preserve the same original test IDs."
                    )

            redesign_path = attempt_root / "redesigned.json"
            if redesign_path.is_file():
                revised = VerificationChallenges.model_validate_json(
                    redesign_path.read_bytes()
                )
                validate_redesign(revised)
            else:
                revised = await generate_checked(
                    provider,
                    replace(
                        request,
                        response_schema=VerificationChallenges,
                        sources=(mutation_source, challenge_source, *request.sources),
                        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
                        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                        system_instruction=render_prompt(
                            "build/verification_strength_messages",
                            "return_exactly_one_corrected_experiment_the_previous",
                            agentpromptname_build_sensitivity=load_agent_prompt(
                                AgentPromptName.BUILD_SENSITIVITY
                            ),
                        ),
                        messages=(
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "build/verification_strength_messages",
                                    "baseline_source_2",
                                    source_json="",
                                    suite_model_dump_json="",
                                    experiment_model_dump_json=design,
                                    check_model_dump_json=check_feedback(check),
                                    else_none=control_reviews[-1].model_dump_json()
                                    if control_reviews
                                    else "None",
                                ),
                            ),
                        ),
                    ),
                    validate_redesign,
                )
                save_snapshot(redesign_path, revised)
            experiment = revised.experiments[0]
        result = VerificationExperiment(
            title=experiment.title,
            expected_test_ids=experiment.expected_test_ids,
            mutant=mutant,
            check=check,
            detected=detected,
            verification_files=[file.path for file in selected_files],
            trials=[*experiment.trials, *trials] if replay_from and replay else trials,
            control_reviews=experiment.control_reviews
            if replay_from and replay
            else control_reviews,
        )
        if complete:
            save_snapshot(path, result)
        return result

    experiments = [*retained, *fresh]
    if len(experiments) == 1:
        return [await run_probe(0, experiments[0])]
    width = getattr(getattr(runner, "settings", None), "AIAE_BUILD_PARALLEL_PROBES", 3)
    return await run_independent(
        (
            partial(run_probe, index, experiment)
            for index, experiment in enumerate(experiments)
        ),
        limit=width,
    )
