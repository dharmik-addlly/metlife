"""Review build candidates and their independently generated verification.

Ground review requests in real check results, approved scope, and current source.
"""

import base64
import hashlib
import json
import re
from dataclasses import replace
from difflib import unified_diff
from itertools import islice
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from config.v1.metiq_config import gemini_config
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
from core.v1.services.build.outcome_review import (
    build_review_scope,
    inherited_outcomes,
    review_build_outcomes,
    validate_outcome_review,
)
from core.v1.services.build.prompt_context import (
    native_acceptance_instruction,
    runtime_instruction,
    verification_context,
)
from core.v1.services.build.runtime_seeds import host_preserved_file
from core.v1.services.build.runtime_selection import build_review_feedback
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildCheck,
    BuildProject,
    BuildReview,
    TaskBuildExecution,
    VerificationSuite,
)
from core.v1.services.build.source_evidence import SourceEvidence
from core.v1.services.build.structured_generation import BuildProvider as BuildProvider
from core.v1.services.build.structured_generation import (
    generate_checked as generate_checked,
)
from core.v1.services.build.task_scope import coding_verification
from core.v1.services.build.verification_integrity import (
    developer_report_sites,
    discarded_setup_calls,
    missing_browser_reloads,
    validate_case_links,
    verification_case_citations,
    verification_case_references,
)
from model.api.v1.build_runtime import BuildRuntimeProfile
from model.api.v1.code_change import CodeReviewAssessment


def check_feedback(result: BuildCheck) -> str:
    """Send real diagnostics once, without duplicate base64 copies of XML reports."""
    data = result.model_dump()
    data["log"] = "\n".join(
        line
        for line in result.log.splitlines()
        if not line.startswith("AIAE_NATIVE_REPORT=")
    )
    return json.dumps(data)


def review_feedback(result: BuildCheck, *, stable: bool = False) -> str:
    """Keep verified outcomes and hashes without repeating passing report bodies."""
    if not result.passed:
        return check_feedback(result)
    data = result.model_dump(exclude={"log", "test_reports"})
    records = []
    for line in result.log.splitlines():
        if line.startswith("AIAE_STEP_RESULT="):
            try:
                records.append(json.loads(line.partition("=")[2]))
            except ValueError:
                records.append({"unparsed_record": line[:500]})
    if stable:
        data.pop("attempt")
        data.pop("latency_ms")
        records = [
            {key: value for key, value in row.items() if key != "latency_ms"}
            for row in records
        ]
    else:
        data["log_sha256"] = hashlib.sha256(result.log.encode()).hexdigest()
    data["reported_command_records"] = records
    data["native_reports"] = {
        path: {
            **({} if stable else {"sha256": hashlib.sha256(raw.encode()).hexdigest()}),
            "executed_cases": [
                {"name": case.get("name"), "class": case.get("classname")}
                for case in fromstring(raw).iter("testcase")
            ],
        }
        for path, raw in result.test_reports.items()
    }
    data["evidence_note"] = (
        "These reports passed host native-evidence validation. Complete logs and "
        "original report bytes remain in the immutable BuildCheck and QA export."
    )
    return json.dumps(data, sort_keys=stable)


def repeated_failures(previous: BuildCheck, current: BuildCheck) -> bool:
    """Request diagnosis when the same executed cases fail after a code repair."""

    def failures(check: BuildCheck) -> set[tuple[str, str]]:
        """Read host-validated native reports without trusting model pass flags."""
        return {
            (path, case.get("name", ""))
            for path, raw in check.test_reports.items()
            for case in fromstring(raw).iter("testcase")
            if case.find("failure") is not None or case.find("error") is not None
        }

    try:
        return (
            not previous.passed
            and not current.passed
            and bool(failed := failures(current))
            and failed == failures(previous)
        )
    except ParseError, DefusedXmlException:
        return False


def visual_review_sources(path: Path, project_sha256: str) -> tuple[AISource, ...]:
    """Attach complete capture pairs belonging to the exact checked candidate."""
    try:
        with path.open("rb") as source:
            raw = source.read(400_001)
        if len(raw) > 400_000:
            return ()
        evidence = json.loads(raw)
        if evidence["project_sha256"] != project_sha256:
            return ()
        images = []
        for pair, (width, height) in zip(
            evidence["pairs"], ((1200, 800), (390, 844)), strict=True
        ):
            if (pair["width"], pair["height"]) != (width, height):
                return ()
            route = pair["application_path"]
            if (
                not isinstance(route, str)
                or not route.startswith("/")
                or len(route) > 512
            ):
                return ()
            for subject in ("prototype", "application"):
                content = base64.b64decode(pair[subject], validate=True)
                if not content.startswith(b"\xff\xd8\xff") or len(content) > 65_000:
                    return ()
                label = f"{subject} entry {width}x{height}"
                if subject == "application":
                    label += f" at {route}"
                digest = hashlib.sha256(content).hexdigest()
                images.append(
                    AISource(
                        artifact_id=uuid5(
                            NAMESPACE_URL, f"{project_sha256}/{label}/{digest}"
                        ),
                        display_name=label,
                        category=f"visual_review_{subject}",
                        media_type="image/jpeg",
                        content=content,
                    )
                )
        return tuple(images)
    except OSError, ValueError, KeyError, TypeError:
        return ()


async def review_candidate(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    result: BuildCheck,
    verification: VerificationSuite,
    profile: BuildRuntimeProfile | None = None,
    review_messages: tuple[AIMessage, ...] = (),
    *,
    visual_evidence: Path | None = None,
    cache_root: Path | None = None,
    prior_assessment: BuildReview | None = None,
    previous: BuildBundle | None = None,
) -> tuple[BuildReview, bool]:
    """Review the exact checked project and reject unsupported finding paths."""
    task_scope = next(
        (
            source.content
            for source in request.sources
            if source.category == "build_task_scope"
        ),
        None,
    )
    scope = TaskBuildExecution.model_validate_json(task_scope) if task_scope else None
    outcomes, task_cases, review_visuals = build_review_scope(request, project, scope)
    review_rules = load_agent_prompt(AgentPromptName.BUILD_REVIEW)
    runtime_rules = runtime_instruction(profile)
    model = gemini_config.GEMINI_REVIEW_MODEL or request.model
    thinking = gemini_config.GEMINI_REVIEW_THINKING_LEVEL
    images = (
        visual_review_sources(visual_evidence, result.project_sha256)
        if visual_evidence is not None
        else ()
    )
    visual_sha256 = (
        hashlib.sha256(
            json.dumps([str(source.artifact_id) for source in images]).encode()
        ).hexdigest()
        if images
        else None
    )
    evidence_sha256 = hashlib.sha256(
        json.dumps(
            [
                "cumulative-review-v1",
                request.prompt_version,
                model,
                thinking,
                review_rules,
                runtime_rules,
                verification.model_dump_json(),
                [
                    (
                        str(source.artifact_id),
                        source.category,
                        hashlib.sha256(
                            source.content.encode()
                            if isinstance(source.content, str)
                            else source.content
                        ).hexdigest()
                        if source.category != "implementation_plan"
                        else "scoped plan",
                    )
                    for source in request.sources
                    if source.category != "build_task_scope"
                ],
            ]
        ).encode()
    ).hexdigest()
    basis = {
        key: hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
        for key, value in outcomes.items()
    }
    inherited = (
        inherited_outcomes(
            previous, project, result, evidence_sha256, visual_sha256, outcomes, basis
        )
        if scope
        and scope.mode == "implementation"
        and not review_messages
        and not prior_assessment
        and not scope.revision_review
        else {}
    )
    requested_outcomes = {
        key: value for key, value in outcomes.items() if key not in inherited
    }
    # The fresh assessment must own at least one outcome and can still report a
    # material finding anywhere in the active application.
    if (
        not requested_outcomes
        or scope
        and any(key.startswith(scope.task_id + "-OUT-") for key in inherited)
    ):
        inherited = {}
        requested_outcomes = outcomes
    evidence = SourceEvidence(project)
    current_paths = (
        path
        for task in project.tasks
        if scope and task.task_id == scope.task_id
        for path in task.paths
    )
    old_files = {file.path: file for file in previous.project.files} if previous else {}
    if previous:
        new_files = {file.path: file for file in project.files}
        changed = [
            path
            for path in sorted(old_files.keys() | new_files.keys())
            if old_files.get(path) != new_files.get(path)
        ]
    else:
        new_files, changed = {}, []
    diff = []
    for path in changed:
        before, after = old_files.get(path), new_files.get(path)
        if host_preserved_file(before or after):
            continue
        lines = unified_diff(
            before.content.splitlines() if before else [],
            after.content.splitlines() if after else [],
            fromfile=path if before else "/dev/null",
            tofile=path if after else "/dev/null",
            n=2,
            lineterm="",
        )
        diff.extend(line[:500] for line in islice(lines, max(0, 75 - len(diff))))
    source_context = evidence.initial_context(
        (
            *changed,
            *current_paths,
            *(
                path
                for outcome in requested_outcomes.values()
                for path in outcome["paths"]
            ),
        ),
        diagnostics="\n".join(message.text for message in review_messages),
    )
    if changed:
        source_context += "\n" + render_prompt(
            "build/model_generation_messages",
            "review_changed_source",
            paths=json.dumps(changed[:200]),
            preview="\n".join(diff)[:6000],
        )
    if inherited:
        source_context += "\n" + render_prompt(
            "build/model_generation_messages",
            "review_inherited_outcomes",
            outcome_ids=json.dumps(sorted(inherited)),
        )
    active_cases = set(scope.active_test_ids) if scope else None
    retry_context = ()
    if prior_assessment and prior_assessment.assessment.verdict == "needs_attention":
        assessment = prior_assessment.assessment
        retry_context = (
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/model_generation_messages",
                    "unchanged_candidate_review",
                    open_review=json.dumps(
                        {
                            "summary": assessment.summary,
                            "findings": [
                                item.model_dump() for item in assessment.findings
                            ],
                            "unsupported_outcomes": [
                                item.model_dump()
                                for item in assessment.outcome_checks
                                if item.status != "supported"
                            ],
                            "open_corrections": [
                                item["criterion_id"]
                                for item in prior_assessment.correction_checks
                                if item.get("status") == "open"
                                and item.get("criterion_id")
                            ],
                        },
                        ensure_ascii=False,
                    ),
                ),
            ),
        )
    correction_messages = review_messages
    if scope and scope.mode == "implementation" and review_messages:
        # Case IDs accumulate across the build. Route a case-only note to its
        # owner; an explicit task assignment takes precedence over case mentions.
        targeted = []
        for message in review_messages:
            references = set(
                re.findall(r"\b(?:TASK|TC)-\d{3,}\b", message.text.upper())
            )
            tasks = {ref for ref in references if ref.startswith("TASK-")}
            if scope.task_id in tasks or (not tasks and task_cases & references):
                targeted.append(message)
        correction_messages = tuple(targeted)
    review_cases = task_cases if inherited and task_cases else active_cases
    include_visual = not inherited or review_visuals
    context = verification_context(
        request, review_cases, include_visual_reference=include_visual
    )
    review_request = replace(
        context,
        sources=(*context.sources, *images) if include_visual else context.sources,
        response_schema=CodeReviewAssessment,
        model=model,
        thinking_level=thinking,
        system_instruction=render_prompt(
            "build/model_generation_messages",
            "instruction",
            agentpromptname_build_review=review_rules,
            runtime_instruction_profile=runtime_rules,
            optional_detail=(
                render_prompt(
                    "build/model_generation_messages",
                    "optional_detail_when",
                    str_task_scope=str(task_scope),
                )
                if task_scope
                else ""
            ),
        ),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/model_generation_messages",
                    "real_checks",
                    prompt_project_project=source_context,
                    review_feedback_result=review_feedback(result, stable=True),
                    exclude_files=coding_verification(
                        verification, review_cases
                    ).model_dump_json(exclude={"files"}),
                ),
            ),
            *retry_context,
            *(
                ()
                if review_messages
                and build_review_feedback(review_messages) in context.sources
                else review_messages
            ),
            *(
                (
                    AIMessage(
                        role="user",
                        text=(
                            render_prompt(
                                "build/model_generation_messages",
                                "audit_every_correction_against_current_source_cite",
                            )
                        ),
                    ),
                )
                if correction_messages
                else ()
            ),
        ),
    )
    paths = {f.path for f in project.files}

    def check_paths(assessment: CodeReviewAssessment) -> None:
        """Reject findings about files outside the candidate project."""
        if any(f.path not in paths for f in assessment.findings):
            raise ValueError("Review findings must reference an existing project path.")

    correction_checks = []
    criteria = None
    allocation = None
    revision_guidance = ""
    if correction_messages:
        from core.v1.services.build.correction_review import (
            CorrectiveReview,
            correction_criteria,
            corrective_review_schema,
            reconcile_corrections,
            revision_catalog,
        )

        native_ids = {
            case.test_id
            for case in verification.cases
            if active_cases is None or case.test_id in active_cases
        }
        root = cache_root / "correction-criteria" if cache_root else None
        allocation = scope.revision_review if scope else None
        if allocation:
            criteria = await revision_catalog(
                provider, review_request, correction_messages, native_ids, root
            )
            if hashlib.sha256(
                criteria.model_dump_json().encode()
            ).hexdigest() != allocation.catalog_sha256 or {
                c.criterion_id for c in criteria.criteria
            } != set(allocation.owners):
                raise ValueError("The revision's assigned correction catalog changed.")
            pending = [
                c for c in criteria.criteria if allocation.pending(c.criterion_id)
            ]
            correction_checks = [
                {
                    "criterion_id": c.criterion_id,
                    "owner_task_id": allocation.owners[c.criterion_id],
                    "status": "pending",
                    "obligation": c.obligation,
                }
                for c in pending
            ]
            criteria = criteria.model_copy(
                update={"criteria": [c for c in criteria.criteria if c not in pending]}
            )
            if pending:
                revision_guidance = render_prompt(
                    "build/model_generation_messages",
                    "pending_revision_corrections",
                    pending=json.dumps(correction_checks, ensure_ascii=False),
                )
                review_request = replace(
                    review_request,
                    system_instruction=review_request.system_instruction
                    + "\n\n"
                    + revision_guidance,
                )
        else:
            criteria = await correction_criteria(
                provider,
                review_request,
                correction_messages,
                root=root,
                native_case_ids=native_ids,
            )
    if criteria and (
        fixture_items := [
            item for item in criteria.criteria if item.verification_case_id
        ]
    ):
        from core.v1.services.build.validation import files_hash
        from core.v1.services.build.verification_revision import (
            review_fixture_corrections,
        )

        if result.verification_sha256 != files_hash(verification.files):
            raise ValueError(
                "Fixture corrections require the exact executed native suite."
            )
        fixture_checks = await review_fixture_corrections(
            provider,
            request,
            verification,
            fixture_items,
            correction_messages,
            profile,
            root=cache_root,
        )
        correction_checks.extend(
            item
            | (
                {"owner_task_id": allocation.owners[item["criterion_id"]]}
                if allocation
                else {}
            )
            for item in fixture_checks
        )
        criteria = criteria.model_copy(
            update={
                "criteria": [
                    item for item in criteria.criteria if not item.verification_case_id
                ]
            }
        )
    if criteria is not None and (
        criteria.criteria
        or (
            not correction_checks
            and allocation is None
            and (not scope or scope.mode == "revision")
        )
    ):
        correction_request = replace(
            review_request,
            response_schema=corrective_review_schema(criteria),
            prompt_version=request.prompt_version + "-corrections-v4",
            system_instruction=load_agent_prompt(
                AgentPromptName.BUILD_CORRECTION_REVIEW
            )
            + "\n\n"
            + runtime_instruction(profile)
            + ("\n\n" + revision_guidance if revision_guidance else ""),
            sources=tuple(
                source
                for source in review_request.sources
                if source.category
                in {
                    "requirement_baseline",
                    "build_task_scope",
                    "html_prototype",
                    "visual_review_prototype",
                    "visual_review_application",
                }
            ),
            messages=(
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "build/model_generation_messages",
                        "current_source_and_task_mappings_seek_counterexamples",
                        prompt_project_project=source_context,
                    ),
                ),
                *correction_messages,
                *retry_context,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "build/model_generation_messages",
                        "independently_extracted_correction_catalog",
                        criteria_model_dump_json=criteria.model_dump_json(),
                    ),
                ),
            ),
        )

        def check_corrections(assessment: CorrectiveReview) -> None:
            """Reconcile corrective findings against the current source."""
            check_paths(assessment)
            reconciled = reconcile_corrections(assessment, criteria, project)
            assessment.verdict = reconciled.verdict
            assessment.findings = reconciled.findings

        correction = await evidence.generate(
            provider, correction_request, check_corrections
        )
        correction_checks.extend(
            item.model_dump()
            | (
                {"owner_task_id": allocation.owners[item.criterion_id]}
                if allocation
                else {}
            )
            for item in correction.correction_checks
        )
        if correction.verdict != "ready":
            return BuildReview(
                attempt=result.attempt,
                project_sha256=result.project_sha256,
                assessment=CodeReviewAssessment.model_validate(
                    correction.model_dump(exclude={"correction_checks"})
                ),
                correction_checks=correction_checks,
                revision_contract_sha256=allocation.receipt_identity(
                    result.verification_sha256
                )
                if allocation
                else None,
            ), False

    assessment = await review_build_outcomes(
        provider,
        review_request,
        requested_outcomes,
        evidence,
        check_paths,
        cache_root=cache_root
        if result.passed and not correction_messages and not retry_context
        else None,
    )
    ready = (
        result.passed
        and assessment.verdict == "ready"
        and not any(
            finding.severity in {"high", "medium"} for finding in assessment.findings
        )
    )
    if inherited and ready:
        evaluated = {row.outcome_id: row for row in assessment.outcome_checks}
        combined = inherited | evaluated
        assessment = assessment.model_copy(
            update={
                "outcome_checks": [combined[key] for key in outcomes],
            }
        )
        validate_outcome_review(assessment, outcomes, project)
    return BuildReview(
        attempt=result.attempt,
        project_sha256=result.project_sha256,
        assessment=assessment,
        correction_checks=correction_checks,
        revision_contract_sha256=allocation.receipt_identity(result.verification_sha256)
        if allocation
        else None,
        evidence_sha256=evidence_sha256,
        visual_sha256=visual_sha256,
        outcome_basis=basis if ready else {},
        reused_outcome_ids=list(inherited) if ready else [],
    ), ready


async def check_verification(
    provider: AIProvider,
    request: AIRequest,
    suite: VerificationSuite,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None = None,
    *,
    partitions_reviewed: bool = False,
    review_case_ids: set[str] | None = None,
) -> None:
    """Check semantics before freezing independently generated acceptance tests."""
    from core.v1.services.agents.runtime.quality_review import review_artifact
    from core.v1.services.build.validation import validate_suite

    validate_suite(suite, cases, requirements, profile)
    validate_case_links(suite, request.sources)
    if profile and profile.id in {"react-fastapi", "python-browser"}:
        issues = missing_browser_reloads(suite, request.sources)
        if issues:
            raise ValueError(
                "\n".join(
                    f"{path}: {' '.join(entries)}" for path, entries in issues.items()
                )
            )
    required_cases = (review_case_ids or set()) if partitions_reviewed else cases
    citations = verification_case_citations(suite, required_cases)
    report_sites = (
        developer_report_sites(suite, required_cases)
        if profile and profile.acceptance_server
        else {}
    )
    if (
        partitions_reviewed
        and review_case_ids
        and (
            report_sites
            or any(
                source.category == "build_review_feedback" for source in request.sources
            )
        )
    ):
        # A delegated assertion or human dispute requires individual case review.
        partitions_reviewed = False
        cases = required_cases
        request = verification_context(request, cases)
        parts = {path.partition("/")[0] for path, _ in citations.values()}
        suite = suite.model_copy(
            update={
                "cases": [case for case in suite.cases if case.test_id in cases],
                "platform_cases": [
                    case for case in suite.platform_cases if case.test_id in cases
                ],
                "files": [
                    file
                    for file in suite.files
                    if not file.path.startswith("part-")
                    or file.path.partition("/")[0] in parts
                ],
            }
        )
    focus = (
        render_prompt("build/verification_review_messages", "focus_when")
        if partitions_reviewed
        else render_prompt(
            "build/verification_review_messages",
            "focus_otherwise",
            sorted_cases=", ".join(sorted(cases)),
            agentpromptname_build_verification_review=load_agent_prompt(
                AgentPromptName.BUILD_VERIFICATION_REVIEW
            ),
        )
    )
    if partitions_reviewed and review_case_ids:
        focus += render_prompt(
            "build/verification_review_messages",
            "also_audit_complete_coverage_for_the_current",
            sorted_review_case_ids=", ".join(sorted(review_case_ids)),
        )
    if profile:
        focus += "\n\n" + native_acceptance_instruction(profile)
        if partitions_reviewed:
            focus += render_prompt(
                "build/verification_review_messages",
                "assembly_runner",
                acceptance_commands=json.dumps(
                    [
                        command.argv
                        for command in profile.commands
                        if command.stage == "acceptance"
                    ]
                ),
            )
    if profile and profile.acceptance_server:
        focus += render_prompt(
            "build/verification_review_messages",
            "the_isolated_http_verifier_can_call_the",
        )
    if suite.platform_cases:
        focus += render_prompt(
            "build/verification_review_messages",
            "for_each_platform_case_review_exactly_one",
        )
    references = verification_case_references(suite, required_cases)
    if citations:
        focus += render_prompt(
            "build/verification_review_messages",
            "quote_each_native_case",
            case_paths=json.dumps({key: path for key, (path, _) in citations.items()}),
        )
    if any(references.values()):
        focus += render_prompt(
            "build/verification_review_messages",
            "native_case_references",
            references=json.dumps(references, ensure_ascii=False),
        )
    if report_sites and profile:
        focus += render_prompt(
            "build/verification_review_messages",
            "delegated_report_counterexamples",
            sites=json.dumps(report_sites, ensure_ascii=False),
            unrelated=json.dumps(
                [
                    {"report": report, "name": "unrelated_test", "passed": True}
                    for report in profile.developer_reports
                ]
            ),
        )
    if discarded := discarded_setup_calls(suite, required_cases):
        focus += render_prompt(
            "build/verification_review_messages",
            "discarded_setup_results",
            locations=json.dumps(discarded, ensure_ascii=False),
        )
    await review_artifact(
        provider,
        request,
        suite,
        focus=focus,
        include_generation_contract=False,
        require_candidate_quotes=True,
        required_coverage_ids=required_cases,
        enforce_source_inventory=False,
        coverage_subjects={
            case.test_id: (f"platform_cases.{case.test_id}", case.capability)
            for case in suite.platform_cases
        },
        coverage_citations=citations,
        coverage_case_names={
            case.test_id: case.test_name
            for case in suite.cases
            if case.test_id in citations
        },
        coverage_references=references,
        retry_invalid_response=True,
    )
