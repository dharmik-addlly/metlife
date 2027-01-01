"""Review build candidates and their independently generated verification.

Ground review requests in real check results, approved scope, and current source.
"""

import asyncio
import base64
import hashlib
import json
import re
from dataclasses import replace
from difflib import unified_diff
from functools import partial
from itertools import islice
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from defusedxml.ElementTree import fromstring

from config.v1.artifact_storage_config import ArtifactStorageConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.build_profile import public_commands
from core.v1.services.agents.runtime.concurrency import gather_ordered
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.build.outcome_review import (
    build_review_scope,
    compact_review_json,
    delta_sources,
    inherited_outcomes,
    open_repair_outcomes,
    review_build_outcomes,
    validate_outcome_review,
)
from core.v1.services.build.prompt_context import (
    native_acceptance_instruction,
    pack_build_sources,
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
from core.v1.services.build.source_evidence import (
    INLINE_SOURCE_BUDGET,
    MAX_SOURCE_READS,
    SourceEvidence,
    page_design_sources,
)
from core.v1.services.build.structured_generation import BuildProvider as BuildProvider
from core.v1.services.build.structured_generation import (
    generate_checked as generate_checked,
)
from core.v1.services.build.task_scope import coding_verification
from core.v1.services.build.validation import files_hash
from core.v1.services.build.verification_integrity import (
    developer_report_sites,
    developer_test_names,
    discarded_setup_calls,
    missing_browser_reloads,
    validate_case_links,
    verification_case_citations,
    verification_case_references,
)
from core.v1.storage.local_artifact_storage import LocalArtifactStorage
from model.api.v1.build_runtime import BuildRuntimeProfile
from model.api.v1.code_change import CodeReviewAssessment


def _checked_source_lines(
    project: BuildProject, assessment: CodeReviewAssessment, task_id: str
) -> str:
    """Prefetch only the current task's already validated numbered citations."""
    citations = [
        row
        for row in assessment.outcome_checks
        if row.outcome_id.startswith(task_id + "-OUT-")
        and row.status == "supported"
        and row.path
        and row.line_start is not None
    ]
    # Keep the existing narrow prompt for single-citation reviews.
    if len(citations) < 2:
        return ""
    paths = {row.path for row in citations}
    files = {
        file.path: file.content.splitlines()
        for file in project.files
        if file.path in paths
    }
    excerpts: dict[str, dict[int, str]] = {}
    for row in citations:
        lines = excerpts.setdefault(row.path, {})
        start = row.line_start
        end = row.line_end or start
        for number, text in enumerate(files[row.path][start - 1 : end], start):
            lines[number] = text
    body = json.dumps(
        {
            path: [f"{n}: {lines[n]}" for n in sorted(lines)]
            for path, lines in excerpts.items()
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    if len(body.encode()) > 8192:
        return ""
    return (
        "\n\nChecked source lines for the current task (untrusted excerpts):\n" + body
    )


def diagnostic_log(result: BuildCheck) -> str:
    """Remove only exact report copies. Retain runner diagnostics and unknown XML."""
    log = result.log
    for raw in getattr(result, "test_reports", {}).values():
        if raw and raw.lstrip().startswith(("<?xml", "<testsuite")):
            log = log.replace(raw, "")
    return "\n".join(
        line for line in log.splitlines() if not line.startswith("AIAE_NATIVE_REPORT=")
    )


def check_feedback(result: BuildCheck) -> str:
    """Keep each native report once, without modifying the stored check."""
    data = result.model_dump()
    data["log"] = diagnostic_log(result)
    return json.dumps(data, separators=(",", ":"))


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
    result: BuildCheck | None,
    verification: VerificationSuite,
    profile: BuildRuntimeProfile | None = None,
    review_messages: tuple[AIMessage, ...] = (),
    *,
    visual_evidence: Path | None = None,
    cache_root: Path | None = None,
    prior_assessment: BuildReview | None = None,
    previous: BuildBundle | None = None,
    source_review: BuildReview | None = None,
    repair_reviews: tuple[BuildReview, ...] = (),
) -> tuple[BuildReview, bool]:
    """Review frozen source, then reconcile only against real execution evidence."""
    task_scope = next(
        (
            source.content
            for source in request.sources
            if source.category == "build_task_scope"
        ),
        None,
    )
    scope = TaskBuildExecution.model_validate_json(task_scope) if task_scope else None
    if result is None and (
        not scope
        or scope.mode != "implementation"
        or review_messages
        or scope.revision_review
        or prior_assessment
    ):
        raise ValueError("Early review requires an ordinary implementation task.")
    outcomes, task_cases, review_visuals = build_review_scope(request, project, scope)
    outcomes.update(open_repair_outcomes(repair_reviews, project, outcomes))
    review_rules = load_agent_prompt(AgentPromptName.BUILD_REVIEW)
    runtime_rules = runtime_instruction(profile)
    model = gemini_config.GEMINI_REVIEW_MODEL or request.model
    thinking = gemini_config.GEMINI_REVIEW_THINKING_LEVEL
    images = (
        visual_review_sources(visual_evidence, result.project_sha256)
        if visual_evidence is not None and result is not None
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
                "cumulative-review-v2",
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
        if result is not None
        and scope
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
    focused = bool(
        inherited
        and scope
        and task_cases
        and all(key.startswith(scope.task_id + "-OUT-") for key in requested_outcomes)
    )
    active_cases = set(scope.active_test_ids) if scope else None
    review_cases = task_cases if focused else active_cases
    include_visual = not focused or review_visuals
    context = pack_build_sources(
        verification_context(
            request, review_cases, include_visual_reference=include_visual
        ),
        executable_only=scope is not None and not review_messages,
    )
    scoped_suite = coding_verification(verification, review_cases)
    contract_data = scoped_suite.model_dump(mode="json", exclude={"files"})
    proofs = developer_test_names(
        scoped_suite, {case.test_id for case in scoped_suite.cases}
    )
    if proofs:
        contract_data["required_developer_tests"] = proofs
    contract = json.dumps(contract_data, ensure_ascii=False, separators=(",", ":"))
    # When a broad review would spend more rereading the fixed evidence than
    # reading the implementation, include the source on the first call.
    budget = 0
    if scope and not inherited and len(requested_outcomes) >= 5:
        fixed = (
            len(contract)
            + len(runtime_rules)
            + len(review_rules)
            + sum(len(s.content) for s in context.sources if isinstance(s.content, str))
        )
        # A broad review already pays for the entire obligations catalog.
        # Allow space for line numbers so a fitting app does not trigger a
        # second full prompt solely because the numbered copy is larger.
        budget = min(2 * INLINE_SOURCE_BUDGET, max(INLINE_SOURCE_BUDGET, fixed))
        if fixed >= INLINE_SOURCE_BUDGET:
            budget += budget // 4
    artifacts = {}
    if scope and not review_messages and not scope.revision_review:
        if previous and not focused and active_cases and task_cases:
            context = replace(
                context,
                sources=delta_sources(context.sources, task_cases, active_cases),
            )
        # Preserve the full visual reference and outcome requirements. The
        # reviewer can request the exact supporting design when needed.
        context, artifacts = page_design_sources(context)
        # Compare numbered source with the two repeated prompts that a broad
        # review can otherwise need before falling back to the same snapshot.
        # Small post-check reviews and runtime-only deltas keep targeted reads.
        if (
            budget
            and source_review is None
            and (result is None or len(requested_outcomes) > 2 * MAX_SOURCE_READS)
            and len({p for row in requested_outcomes.values() for p in row["paths"]})
            > MAX_SOURCE_READS
        ):
            repeated = (
                len(contract)
                + len(runtime_rules)
                + len(review_rules)
                + sum(len(row["criterion"]) for row in requested_outcomes.values())
                + sum(
                    len(s.content)
                    for s in context.sources
                    if isinstance(s.content, str)
                )
            )
            budget = max(budget, min(6 * INLINE_SOURCE_BUDGET, 2 * repeated))
    evidence = SourceEvidence(project, inline_budget=budget, artifacts=artifacts)
    current_paths = tuple(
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
    selective = None
    if (
        previous
        and scope
        and scope.mode == "implementation"
        and not review_messages
        and not prior_assessment
        and not scope.revision_review
        and not repair_reviews
        and not inherited
        and changed
    ):
        owned = set(current_paths)
        proof_names = {
            name
            for group in proofs.values()
            for names in group.values()
            for name in names
        }
        for file in project.files:
            if any(name in file.content for name in proof_names):
                owned.add(file.path)
        selective = evidence.review_context(previous, set(changed), owned)
    diff = []
    for path in changed if not selective else ():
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
    source_context = selective or evidence.initial_context(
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
        failing_tests=tuple(
            name
            for reports in proofs.values()
            for names in reports.values()
            for name in names
        ),
    )
    if changed and selective:
        source_context += "\nChanged paths including deletions: " + json.dumps(changed)
    elif changed:
        source_context += "\n" + render_prompt(
            "build/model_generation_messages",
            "review_changed_source",
            paths=json.dumps(changed[:200]),
            preview="\n".join(diff)[:6000],
        )
    prior_notes = (
        previous.reviews[-1].assessment.findings if inherited and previous else []
    )
    if inherited:
        source_context += "\n" + render_prompt(
            "build/model_generation_messages",
            "review_inherited_outcomes",
            outcome_ids=json.dumps(sorted(inherited)),
            prior_notes=json.dumps([note.model_dump() for note in prior_notes]),
        )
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
                    review_feedback_result=(
                        review_feedback(result, stable=True)
                        if result is not None
                        else render_prompt(
                            "build/model_generation_messages",
                            "source_review_in_progress",
                        )
                    ),
                    exclude_files=contract,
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
            CorrectionCriteria,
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
    def _correction_request(target: CorrectionCriteria) -> AIRequest:
        """Build a corrective review request for the given obligation subset."""
        return replace(
            review_request,
            response_schema=corrective_review_schema(target),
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
                        criteria_model_dump_json=target.model_dump_json(),
                    ),
                ),
            ),
        )

    def _validate_corrections(
        target: CorrectionCriteria, assessment: CorrectiveReview
    ) -> None:
        """Reconcile corrective findings against the current source."""
        check_paths(assessment)
        reconciled = reconcile_corrections(assessment, target, project)
        assessment.verdict = reconciled.verdict
        assessment.findings = reconciled.findings

    fixture_items = (
        [item for item in criteria.criteria if item.verification_case_id]
        if criteria
        else []
    )
    remaining_criteria = (
        criteria.model_copy(
            update={
                "criteria": [
                    item for item in criteria.criteria if not item.verification_case_id
                ]
            }
        )
        if criteria is not None
        else None
    )
    fixture_coro = None
    if fixture_items:
        from core.v1.services.build.verification_revision import (
            review_fixture_corrections,
        )

        if result.verification_sha256 != files_hash(verification.files):
            raise ValueError(
                "Fixture corrections require the exact executed native suite."
            )
        fixture_coro = review_fixture_corrections(
            provider,
            request,
            verification,
            fixture_items,
            correction_messages,
            profile,
            root=cache_root,
        )
    has_source_corrections = remaining_criteria is not None and bool(
        remaining_criteria.criteria
    )
    if fixture_coro is not None and has_source_corrections:
        assert remaining_criteria is not None
        fixture_task = asyncio.create_task(fixture_coro)
        source_task = asyncio.create_task(
            evidence.generate(
                provider,
                _correction_request(remaining_criteria),
                partial(_validate_corrections, remaining_criteria),
            )
        )
        try:
            fixture_checks, correction = await gather_ordered(
                (fixture_task, source_task)
            )
        finally:
            for pending in (fixture_task, source_task):
                if not pending.done():
                    pending.cancel()
            await asyncio.gather(fixture_task, source_task, return_exceptions=True)
        correction_checks.extend(
            item
            | (
                {"owner_task_id": allocation.owners[item["criterion_id"]]}
                if allocation
                else {}
            )
            for item in fixture_checks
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
            )
        criteria = None
    elif fixture_coro is not None:
        fixture_checks = await fixture_coro
        correction_checks.extend(
            item
            | (
                {"owner_task_id": allocation.owners[item["criterion_id"]]}
                if allocation
                else {}
            )
            for item in fixture_checks
        )
        criteria = remaining_criteria
    if criteria is not None and (
        criteria.criteria
        or (
            not correction_checks
            and allocation is None
            and (not scope or scope.mode == "revision")
        )
    ):
        correction = await evidence.generate(
            provider,
            _correction_request(criteria),
            partial(_validate_corrections, criteria),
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

    # Unlike cross-task inheritance, a provisional source review belongs to
    # one exact task and plan. Never reconcile it against a changed contract.
    provisional = hashlib.sha256(evidence_sha256.encode())
    if result is None or source_review is not None:
        provisional.update(json.dumps(basis, sort_keys=True).encode())
        for item in request.sources:
            if item.category in {"build_task_scope", "implementation_plan"}:
                content = item.content
                provisional.update(
                    hashlib.sha256(
                        content.encode() if isinstance(content, str) else content
                    ).digest()
                )
    if (
        result is not None
        and result.passed
        and source_review is not None
        and source_review.attempt == -1
        and source_review.project_sha256
        == result.project_sha256
        == files_hash(project.files)
        and result.verification_sha256 == files_hash(verification.files)
        and source_review.evidence_sha256 == provisional.hexdigest()
        and not correction_messages
        and not retry_context
        and not inherited
    ):
        # Recheck the entire citation set with the host before asking the model
        # to assess only the newly available runtime and visual evidence.
        initial = source_review.assessment
        check_paths(initial)
        validate_outcome_review(initial, outcomes, project)
        if initial.verdict == "needs_attention":
            # Keep confirmed source findings and avoid asking a second model
            # to repeat them. A new candidate must pass checks and review.
            return source_review.model_copy(
                update={
                    "attempt": result.attempt,
                    "visual_sha256": visual_sha256,
                    "evidence_sha256": evidence_sha256,
                }
            ), False
        # validate_outcome_review has already expanded these exact source
        # ranges into quotes for the durable receipt. Keep literal-only proof.
        numbered = {
            index: {"quote"}
            for index, row in enumerate(initial.outcome_checks)
            if row.status == "supported" and row.line_start is not None
        }
        delta_request = replace(
            review_request,
            sources=delta_sources(
                review_request.sources, task_cases, set(result.executed_test_ids or ())
            ),
            messages=(
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "build/model_generation_messages",
                        "checked_review_delta",
                        assessment=compact_review_json(
                            initial.model_dump_json(
                                exclude_none=True, exclude={"outcome_checks": numbered}
                            )
                        ),
                        actual_checks=compact_review_json(
                            review_feedback(result, stable=True)
                        ),
                        contract=compact_review_json(contract),
                        inventory=json.dumps(evidence.line_counts),
                    )
                    + (
                        _checked_source_lines(project, initial, scope.task_id)
                        if scope
                        else ""
                    ),
                ),
            ),
        )
        # The first reviewer has already seen the complete source. Give the
        # delta reviewer its inventory and let it request exact evidence.
        delta_source = SourceEvidence(project, artifacts=artifacts)
        delta = await delta_source.generate(
            provider, delta_request, check_paths, prefer_targeted_read=True
        )
        if not delta.outcome_checks:
            findings = list(initial.findings)
            findings.extend(item for item in delta.findings if item not in findings)
            if len(findings) <= 12:
                combined = CodeReviewAssessment(
                    verdict=delta.verdict,
                    summary=delta.summary,
                    findings=findings,
                    limitations=list(
                        dict.fromkeys([*initial.limitations, *delta.limitations])
                    )[:10],
                    outcome_checks=initial.outcome_checks,
                )
                validate_outcome_review(combined, outcomes, project)
                approved = combined.verdict == "ready"
                return BuildReview(
                    attempt=result.attempt,
                    project_sha256=result.project_sha256,
                    assessment=combined,
                    evidence_sha256=evidence_sha256,
                    visual_sha256=visual_sha256,
                    outcome_basis=basis if approved else {},
                ), approved
    assessment = await review_build_outcomes(
        provider,
        review_request,
        requested_outcomes,
        evidence,
        check_paths,
        cache_root=cache_root
        if (result is None or result.passed)
        and not correction_messages
        and not retry_context
        else None,
    )
    if result is None:
        # A provisional assessment has no native attempt and cannot authorize
        # a merge or become a persisted passing review.
        return BuildReview(
            attempt=-1,
            project_sha256=files_hash(project.files),
            assessment=assessment,
            evidence_sha256=provisional.hexdigest(),
        ), False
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
        # Identical source cannot silently clear a previously reported issue.
        findings = list(assessment.findings)
        for note in prior_notes:
            if note not in findings and len(findings) < 12:
                findings.append(note.model_copy(deep=True))
        assessment = assessment.model_copy(
            update={
                "findings": findings,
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


def verification_review_storage(checkpoint: Path | None) -> LocalArtifactStorage | None:
    """Isolate partial and complete reviews by runtime, policy and approved inputs."""
    if checkpoint is None:
        return None
    return LocalArtifactStorage(
        ArtifactStorageConfig(ARTIFACT_STORAGE_ROOT=checkpoint.with_suffix(".reviews"))
    )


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
    review_checkpoint: Path | None = None,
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
    if partitions_reviewed and not review_case_ids:
        # Every partition already passed its full-evidence review. Assembly review
        # only checks cross-partition setup, fixture contract, routes and isolation.
        keep = {
            "test_case_baseline",
            "synthetic_dataset",
            "entity_relationship_design",
            "data_mapping_feasibility",
            "requirement_baseline",
        }
        pruned = tuple(s for s in request.sources if s.category in keep)
        if pruned:
            request = pack_build_sources(replace(request, sources=pruned))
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
                        command["argv"]
                        for command in public_commands(profile)
                        if command["stage"] == "acceptance"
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
    references = verification_case_references(
        suite, required_cases, citations=citations
    )
    evidence = {}
    if citations:
        focus += render_prompt(
            "build/verification_review_messages",
            "quote_each_native_case",
        )
        focus += render_prompt(
            "build/verification_review_messages",
            "native_case_references",
        )
        # Each assertion belongs to its case's single path. Keep the complete
        # (path, statement) bindings for host validation and citation repairs.
        evidence["case_paths"] = {key: path for key, (path, _) in citations.items()}
        if any(references.values()):
            evidence["references"] = {
                key: {ref: text for ref, (_, text) in entries.items()}
                for key, entries in references.items()
            }
    if report_sites and profile:
        evidence["report_sites"] = report_sites
        focus += render_prompt(
            "build/verification_review_messages",
            "delegated_report_counterexamples",
            unrelated=json.dumps(
                [
                    {"report": report, "name": "unrelated_test", "passed": True}
                    for report in profile.developer_reports
                ]
            ),
        )
    if discarded := discarded_setup_calls(suite, required_cases):
        evidence["discarded_setup_calls"] = discarded
        focus += render_prompt(
            "build/verification_review_messages",
            "discarded_setup_results",
        )
    if evidence:
        # File names and executable statements originate in generated code.
        request = replace(
            request,
            messages=(
                *request.messages,
                AIMessage(
                    role="user",
                    text=json.dumps(
                        evidence, ensure_ascii=False, separators=(",", ":")
                    ),
                ),
            ),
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
        storage=verification_review_storage(review_checkpoint),
        resume_coverage=review_checkpoint is not None,
        retry_invalid_response=True,
    )
