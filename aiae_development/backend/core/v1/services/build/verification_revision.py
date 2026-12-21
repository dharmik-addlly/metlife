"""Repair independently diagnosed verification fixtures.

Preserve case identity, implementation isolation and explicit review evidence.
"""

import ast
import json
from dataclasses import replace
from pathlib import Path, PurePosixPath
from uuid import NAMESPACE_URL, uuid5

from config.v1.artifact_storage_config import ArtifactStorageConfig
from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    CoverageCheck,
)
from core.v1.services.build.correction_review import CorrectionCriterion
from core.v1.services.build.model_generation import (
    check_feedback,
    check_verification,
    generate_checked,
)
from core.v1.services.build.native_contract import cited_developer_test_names
from core.v1.services.build.prompt_context import native_acceptance_instruction
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildDiagnosis,
    ProjectFile,
    VerificationFileRepair,
    VerificationRevision,
    VerificationSuite,
)
from core.v1.services.build.source_evidence import SourceEvidence
from core.v1.services.build.validation import files_hash, validate_suite
from core.v1.services.build.verification_generation import (
    verification_checkpoint,
    verification_context,
)
from core.v1.services.build.verification_integrity import (
    fixed_due_date_fixtures,
    missing_browser_reloads,
    reject_duplicate_keys,
    reject_fixed_due_date_fixtures,
    reject_swallowed_http_setup,
    validate_case_links,
    verification_case_citations,
    verification_case_references,
)
from core.v1.storage.local_artifact_storage import LocalArtifactStorage
from model.api.v1.build_runtime import BuildRuntimeProfile


class FixtureCorrectionRequired(Exception):
    """Carry an independently rejected fixture to the protected verification writer."""

    def __init__(self, diagnosis: BuildDiagnosis) -> None:
        """Retain the verified native locations for the existing repair route."""
        super().__init__(diagnosis.explanation)
        self.diagnosis = diagnosis


def reject_unsupported_control_paths(file: ProjectFile) -> None:
    """Check literal URLs derived from the isolated QA control address."""
    if PurePosixPath(file.path).suffix != ".py":
        return
    tree = ast.parse(file.content, filename=file.path)
    aliases = {
        target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(part, ast.Constant)
            and part.value == "AIAE_ACCEPTANCE_CONTROL_URL"
            for part in ast.walk(node.value)
        )
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    control_paths = {
        "/restart",
        "/reset",
        "/clock/advance",
        "/storage",
        "/storage/lock",
        "/storage/unlock",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr) and len(node.values) >= 2:
            base, suffix = node.values[:2]
            if isinstance(base, ast.FormattedValue):
                base = base.value
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            base, suffix = node.left, node.right
        else:
            continue
        if (
            isinstance(base, ast.Name)
            and base.id in aliases
            and isinstance(suffix, ast.Constant)
            and isinstance(suffix.value, str)
            and suffix.value.startswith("/")
        ):
            path = suffix.value.partition("?")[0]
            if path not in control_paths:
                raise ValueError(
                    f"{file.path}:{node.lineno} uses unsupported QA control path "
                    f"{path}. Arrange data through approved application operations or "
                    "a source-bound developer test. The QA controller cannot run SQL "
                    "or insert fixture records."
                )


async def review_fixture_corrections(
    provider: AIProvider,
    request: AIRequest,
    suite: VerificationSuite,
    obligations: list[CorrectionCriterion],
    feedback: tuple[AIMessage, ...],
    profile: BuildRuntimeProfile | None,
    *,
    root: Path | None = None,
) -> list[dict]:
    """Audit explicit fixture changes against their named native test bodies."""
    selected = {
        item.verification_case_id for item in obligations if item.verification_case_id
    }
    by_case = verification_case_citations(suite, selected)
    if selected != by_case.keys():
        raise ValueError("A fixture correction must identify an approved native case.")
    case_names = {case.test_id: case.test_name for case in suite.cases}
    citations = {
        item.criterion_id: by_case[item.verification_case_id]
        for item in obligations
        if item.verification_case_id is not None
    }
    paths = {path for path, _ in citations.values()}
    partitions = {path.split("/")[0] for path in paths if path.startswith("part-")}
    candidate = suite.model_copy(
        update={
            "cases": [case for case in suite.cases if case.test_id in selected],
            "platform_cases": [],
            "files": [
                file
                for file in suite.files
                if file.path in paths
                or file.path.partition("/")[0] in partitions
                or not file.path.startswith("part-")
            ],
        }
    )
    scope = verification_context(request, selected)
    quotes = [" ".join(item.feedback_quote.split()) for item in obligations]
    scope = replace(
        scope,
        sources=tuple(
            s
            for s in scope.sources
            if s.category
            not in {
                "build_review_feedback",
                "repository_baseline",
                "original_verification_and_diagnosis",
            }
        ),
        messages=tuple(
            m
            for m in feedback
            if any(quote in " ".join(m.text.split()) for quote in quotes)
        ),
    )
    focus = render_prompt(
        "build/verification_revision_messages",
        "requested_fixture_corrections",
        suite_sha256=files_hash(suite.files),
        obligations=json.dumps(
            [
                dict(**item.model_dump(), file=citations[item.criterion_id][0])
                for item in obligations
            ],
            ensure_ascii=False,
        ),
    )
    case_references = verification_case_references(candidate, selected)
    unindexed_cases = {
        case_id: {"path": path, "case_body": body}
        for case_id, (path, body) in by_case.items()
        if not case_references.get(case_id)
    }
    if unindexed_cases:
        scope = replace(
            scope,
            messages=(
                *scope.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "build/verification_revision_messages",
                        "unindexed_case_citations",
                        cases=json.dumps(unindexed_cases, ensure_ascii=False),
                    ),
                ),
            ),
        )
    references = {
        item.criterion_id: case_references[item.verification_case_id]
        for item in obligations
        if case_references.get(item.verification_case_id)
    }
    if references:
        focus += render_prompt(
            "build/verification_review_messages",
            "native_case_references",
            references=json.dumps(references, ensure_ascii=False),
        )
    if profile:
        focus += "\n\n" + native_acceptance_instruction(profile)
    storage = LocalArtifactStorage(
        ArtifactStorageConfig(
            ARTIFACT_STORAGE_ROOT=(root or BuildConfig().AIAE_BUILD_ROOT)
            / "fixture-corrections"
        )
    )
    try:
        result = await review_artifact(
            provider,
            scope,
            candidate,
            focus=focus,
            include_generation_contract=False,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
            required_coverage_ids=set(citations),
            coverage_citations=citations,
            coverage_references=references or None,
            coverage_case_names={
                item.criterion_id: case_names[item.verification_case_id]
                for item in obligations
                if item.verification_case_id is not None
            },
            storage=storage,
        )
    except QualityReviewError as error:
        diagnosis = inherited_test_diagnosis(candidate, error)
        if diagnosis is None or not set(diagnosis.affected_paths) <= {
            "verification/" + path for path in paths
        }:
            raise
        raise FixtureCorrectionRequired(diagnosis) from error
    checks = []
    for entry in result.output.coverage:
        match = COVERAGE_ID.match(entry.evidence)
        if match and match[1] in citations:
            checks.append(
                {
                    "criterion_id": match[1],
                    "status": "resolved",
                    "rationale": entry.explanation,
                    "evidence": [
                        {
                            "path": "verification/" + citations[match[1]][0],
                            "quote": entry.candidate_quote,
                        }
                    ],
                }
            )
    return checks


def check_inherited_fixtures(
    suite: VerificationSuite, request: AIRequest, profile: BuildRuntimeProfile
) -> None:
    """Send saved timing and browser coverage defects through scoped repair."""
    issues = (
        {
            path: ["Use clock-relative dates at " + ", ".join(locations)]
            for path, locations in fixed_due_date_fixtures(
                suite.files, request.sources
            ).items()
        }
        if profile.id == "react-fastapi"
        else {}
    )
    for path, entries in missing_browser_reloads(suite, request.sources).items():
        issues.setdefault(path, []).extend(entries)
    if issues:
        raise QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    CoverageCheck(
                        evidence="The approved case needs executable setup and checks.",
                        candidate_location=path,
                        status="conflict",
                        explanation=" ".join(entries),
                    )
                    for path, entries in issues.items()
                ],
                decision_checks=[],
                findings=[],
            )
        )


def inherited_test_diagnosis(
    suite: VerificationSuite, error: QualityReviewError
) -> BuildDiagnosis | None:
    """Authorize a file repair only when every rejected assertion has a known path."""
    review = ArtifactQualityReview.model_validate_json(error.detail)
    problems = (
        [
            (entry.candidate_location, entry.explanation)
            for entry in review.coverage
            if entry.status != "covered"
        ]
        + [
            (entry.candidate_location, entry.explanation)
            for entry in review.decision_checks
            if entry.status != "consistent"
        ]
        + [
            (finding.location, f"{finding.issue} {finding.correction}")
            for finding in review.findings
            if finding.severity != "minor"
        ]
    )
    paths = {file.path for file in suite.files}
    affected = set()
    for location, _ in problems:
        path = location.removeprefix("verification/").partition(":")[0]
        if path not in paths:
            return None
        affected.add(path)
    if not 0 < len(affected) <= 8:
        return None
    return BuildDiagnosis(
        category="verification",
        explanation="Correct the independently reviewed gaps in the inherited tests.",
        evidence="\n".join(
            dict.fromkeys(f"{path}: {issue}" for path, issue in problems)
        )[:3000],
        affected_paths=[f"verification/{path}" for path in sorted(affected)],
    )


def _mapping_loops(
    tree: ast.Module, tests: set[str]
) -> dict[tuple[str, str, str, str], ast.For | None]:
    """Index unambiguous key/value loops on the same named mapping."""
    loops: dict[tuple[str, str, str, str], ast.For | None] = {}
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if function.name not in tests:
            continue
        for loop in ast.walk(function):
            match loop:
                case ast.For(
                    target=ast.Tuple(elts=[ast.Name(id=key), ast.Name(id=value)]),
                    iter=ast.Call(
                        func=ast.Attribute(value=ast.Name(id=mapping), attr="items"),
                        args=[],
                        keywords=[],
                    ),
                ):
                    identity = (function.name, mapping, key, value)
                    loops[identity] = loop if identity not in loops else None
    return loops


def reject_dropped_mapping_assertions(
    previous: str, revised: str, path: str, tests: set[str]
) -> None:
    """Reject a retained mapping value that an earlier assertion actually compared."""
    if not path.endswith(".py"):
        return
    try:
        before = _mapping_loops(ast.parse(previous, path), tests)
    except SyntaxError:
        # A syntactically broken original fixture can itself require repair.
        return
    if not before:
        return
    for identity, loop in _mapping_loops(ast.parse(revised, path), tests).items():
        original = before.get(identity)
        if original is None or loop is None:
            continue
        test, mapping, _, value = identity
        # If the name was rebound or a nested definition introduced another
        # scope, its original comparison need not refer to the mapping value.
        if any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            or (
                isinstance(node, ast.Name)
                and node.id == value
                and not isinstance(node.ctx, ast.Load)
            )
            for statement in [*original.body, *original.orelse]
            for node in ast.walk(statement)
        ):
            continue
        # Direct lookups and helper calls using the same mapping can still
        # check the expectation without reading the unpacked value itself.
        if any(
            isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Load)
            and node.id in {mapping, value}
            for statement in [*loop.body, *loop.orelse]
            for node in ast.walk(statement)
        ):
            continue
        for assertion in ast.walk(original):
            if not isinstance(assertion, ast.Assert):
                continue
            for comparison in ast.walk(assertion.test):
                match comparison:
                    case ast.Compare(left=left, ops=[ast.Eq()], comparators=[right]):
                        if any(
                            isinstance(operand, ast.Name)
                            and operand.id == value
                            and not isinstance(other, ast.Constant)
                            for operand, other in ((left, right), (right, left))
                        ):
                            raise ValueError(
                                f"{path}:{loop.lineno}: {test} previously compared "
                                f"each mapped value {value!r} with an observed result. "
                                "The revised loop no longer reads that expectation. "
                                "Check the observed outcome for each row."
                            )


async def revise_verification(
    provider: AIProvider,
    request: AIRequest,
    previous: BuildBundle,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
    cache_root: Path | None = None,
    *,
    require_all_paths: bool = False,
) -> tuple[VerificationSuite, VerificationRevision]:
    """Authorize exact diagnosed files; only independent review can accept new bytes."""
    suite = previous.verification
    diagnosis = previous.diagnoses[-1]
    allowed = {path.removeprefix("verification/") for path in diagnosis.affected_paths}
    original = {file.path: file for file in suite.files}
    if (
        diagnosis.category != "verification"
        or not allowed
        or not allowed <= original.keys()
    ):
        raise ValueError("QA revision requires exact diagnosed verification files.")
    target_ids = {
        case.test_id
        for case in suite.cases
        if any(case.test_name in original[path].content for path in allowed)
    }
    shared = any(
        path.rsplit("/", 1)[-1] == "conftest.py"
        or not any(case.test_name in original[path].content for case in suite.cases)
        for path in allowed
    )
    scoped = verification_context(request, None if shared else target_ids)
    checked_developer_tests = []
    if (
        profile
        and profile.acceptance_server
        and (files_hash(previous.project.files) == previous.checks[-1].project_sha256)
    ):
        # These are candidate evidence, not authority. The reviewer must also
        # verify the exact named result in the source-bound native report.
        names = {
            name
            for case in suite.cases
            if shared or case.test_id in target_ids
            for name in (
                case.test_name,
                "test_" + case.test_id.lower().replace("-", "_") + "_",
            )
        }
        declared = verification_case_citations(
            suite, {case.test_id for case in suite.cases} if shared else target_ids
        )
        names.update(
            cited_developer_test_names(
                previous.checks[-1].test_reports,
                profile.developer_reports,
                [body for _, body in declared.values()],
            )
        )
        checked_developer_tests = [
            file.model_dump()
            for file in previous.project.files
            if any(
                PurePosixPath(file.path).match(pattern)
                for pattern in profile.developer_test_globs
            )
            and any(name in file.content for name in names)
        ]
    setup_diagnostics = diagnosis.explanation + "\n" + diagnosis.evidence
    setup_paths = [
        file.path for file in previous.project.files if file.path in setup_diagnostics
    ]
    target_names = {
        case.test_name for case in suite.cases if shared or case.test_id in target_ids
    }
    evidence = json.dumps(
        {
            "diagnosis": diagnosis.model_dump(mode="json"),
            "original_files": [original[path].model_dump() for path in sorted(allowed)],
            **({"required_paths": sorted(allowed)} if require_all_paths else {}),
            "original_cases": [
                case.model_dump()
                for case in suite.cases
                if shared or case.test_id in target_ids
            ],
            "unchanged_contract": suite.contract,
            "original_suite_sha256": files_hash(suite.files),
            "actual_execution": check_feedback(previous.checks[-1]),
            "checked_developer_test_files": checked_developer_tests,
            "candidate_setup_evidence": json.loads(
                SourceEvidence(previous.project).initial_context(
                    setup_paths, diagnostics=setup_diagnostics
                )
            )["excerpts"]
            if setup_paths
            else [],
            "previous_fixture_revisions": [
                revision.model_dump(include={"changed_paths", "explanation"})
                for revision in previous.verification_revisions[-8:]
                if allowed.intersection(
                    path.removeprefix("verification/")
                    for path in revision.changed_paths
                )
            ],
            "recent_case_failures": [
                {"check_run": check.attempt + 1, "test_names": sorted(failed)}
                for check in previous.checks[-8:]
                if (failed := target_names.intersection(check.failed_test_names))
            ],
        }
    )
    instruction = load_agent_prompt(AgentPromptName.BUILD_VERIFICATION_REPAIR)
    if profile:
        instruction += "\n\n" + native_acceptance_instruction(profile)
    current = replace(
        scoped,
        system_instruction=instruction,
        response_schema=VerificationFileRepair,
        messages=(
            *scoped.messages[1:],
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/verification_revision_messages",
                    "correct_only_the_diagnosed_files_in_original",
                ),
            ),
        ),
        sources=(
            *scoped.sources,
            AISource(
                artifact_id=uuid5(NAMESPACE_URL, evidence),
                display_name="diagnosed-qa-revision.json",
                category="original_verification_and_diagnosis",
                media_type="application/json",
                content=evidence,
            ),
        ),
    )

    def assemble(value: VerificationFileRepair) -> VerificationSuite:
        """Replace only diagnosed fixtures while retaining untouched suite bytes."""
        reject_duplicate_keys(value.files)
        changed = {file.path: file for file in value.files}
        if len(changed) != len(value.files) or not changed.keys() <= allowed:
            raise ValueError("Correct only exact diagnosed test files; no new paths.")
        if require_all_paths and changed.keys() != allowed:
            missing = ", ".join(sorted(allowed - changed.keys()))
            raise ValueError(
                f"Correct every independently rejected file. Missing: {missing}"
            )
        if any(original[path] == file for path, file in changed.items()):
            raise ValueError("QA corrections must change the diagnosed file bytes.")
        reject_swallowed_http_setup(value.files)
        test_names = {case.test_name for case in suite.cases}
        for path, file in changed.items():
            if profile and profile.id == "react-fastapi":
                reject_unsupported_control_paths(file)
            reject_dropped_mapping_assertions(
                original[path].content, file.content, path, test_names
            )
        return suite.model_copy(
            update={"files": [changed.get(file.path, file) for file in suite.files]}
        )

    async def validate(value: VerificationFileRepair) -> None:
        """Validate revised test identities and independently review affected cases."""
        revised = assemble(value)
        validate_suite(revised, cases, requirements, profile)
        validate_case_links(revised, request.sources)
        # Unchanged files retain their reviewed bytes. Review every case affected by
        # these edits, without authorizing unrelated changes to the frozen suite.
        edited = {file.path for file in value.files}
        cases_by_file = {
            path: {
                case.test_id
                for case in suite.cases
                if case.test_name in original[path].content
            }
            for path in edited
        }
        shared_fixture = not all(cases_by_file.values()) or any(
            path.rsplit("/", 1)[-1] == "conftest.py" for path in edited
        )
        affected = (
            {case.test_id for case in suite.cases}
            if shared_fixture
            else set().union(*cases_by_file.values())
        )
        scoped_request = verification_context(current, affected)
        if profile and profile.id == "react-fastapi":
            reject_fixed_due_date_fixtures(value.files, scoped_request.sources)
        await check_verification(
            provider,
            scoped_request,
            revised.model_copy(
                update={
                    "files": [
                        file
                        for file in revised.files
                        if shared_fixture or file.path in edited
                    ],
                    "cases": [
                        case for case in revised.cases if case.test_id in affected
                    ],
                    "platform_cases": [],
                }
            ),
            affected,
            requirements,
            profile,
        )

    path = (
        verification_checkpoint(
            current, profile, cache_root, previous.checks[-1].image_id
        )
        if cache_root
        else None
    )
    repair = None
    if path and path.is_file():
        try:
            cached = VerificationFileRepair.model_validate_json(path.read_text())
            assemble(cached)
            repair = cached
        except SyntaxError, ValueError:
            pass  # A previously reviewed correction may fail a newer integrity check.
    if repair is None:
        repair = await generate_checked(provider, current, validate)
        if path:
            from core.v1.services.build.checkpoint import save_snapshot

            save_snapshot(path, repair)
    revised = assemble(repair)
    revision = VerificationRevision(
        previous_sha256=files_hash(suite.files),
        revised_sha256=files_hash(revised.files),
        changed_paths=[file.path for file in repair.files],
        explanation=repair.explanation,
    )
    return revised, revision
