"""Review build candidates and their independently generated verification.

Ground review requests in real check results, approved scope, and current source.
"""

import base64
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.build.prompt_context import (
    runtime_instruction,
    verification_context,
)
from core.v1.services.build.runtime_seeds import prompt_project
from core.v1.services.build.schemas import (
    BuildCheck,
    BuildProject,
    BuildReview,
    TaskBuildExecution,
    VerificationSuite,
)
from core.v1.services.build.structured_generation import BuildProvider as BuildProvider
from core.v1.services.build.structured_generation import (
    generate_checked as generate_checked,
)
from core.v1.services.build.task_scope import coding_verification
from core.v1.services.build.verification_integrity import validate_case_links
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


def review_feedback(result: BuildCheck) -> str:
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
    data["reported_command_records"] = records
    data["log_sha256"] = hashlib.sha256(result.log.encode()).hexdigest()
    data["native_reports"] = {
        path: {
            "sha256": hashlib.sha256(raw.encode()).hexdigest(),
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
    return json.dumps(data)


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
    active_cases = set(scope.active_test_ids) if scope else None
    audit_corrections = bool(review_messages) and (
        scope is None or scope.mode == "revision"
    )
    context = verification_context(request, active_cases, include_visual_reference=True)
    images = (
        visual_review_sources(visual_evidence, result.project_sha256)
        if visual_evidence is not None
        else ()
    )
    review_request = replace(
        context,
        sources=(*context.sources, *images),
        response_schema=CodeReviewAssessment,
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_REVIEW)
        + "\n\n"
        + runtime_instruction(profile)
        + (
            "\n\nController-authorized cumulative task scope:\n"
            + str(task_scope)
            + "\nReject new business features owned only by pending tasks, "
            "even when the model maps their files to the current task. Shared UI "
            "rendering or contracts needed by active cases do not authorize future "
            "business operations. Cite the actual unauthorized implementation path. "
            "An overall build comment or prototype may describe pending work. "
            "Its absence is expected at this task boundary. "
            "Do not infer scope from a passing test count or a task mapping alone."
            " A pinned repository_baseline may already contain other features. "
            "Preserving their existing behavior is allowed and regression checks "
            "remain mandatory; compare the baseline before alleging new scope."
            if task_scope
            else ""
        ),
        messages=(
            AIMessage(
                role="user",
                text=prompt_project(project)
                + "\nReal checks:\n"
                + review_feedback(result)
                + "\nVerification:\n"
                + coding_verification(verification, active_cases).model_dump_json(
                    exclude={"files"}
                ),
            ),
            *review_messages,
            *(
                (
                    AIMessage(
                        role="user",
                        text=(
                            "Audit every correction against current source. "
                            "Cite file paths and short source evidence in the "
                            "summary. Report unclosed corrections as findings. "
                            "Folder names, prior reviews, developer assertions "
                            "and finite passing test counts cannot prove closure."
                        ),
                    ),
                )
                if audit_corrections
                else ()
            ),
        ),
    )
    criteria = None
    if audit_corrections:
        from core.v1.services.build.correction_review import (
            CorrectiveReview,
            correction_criteria,
            reconcile_corrections,
        )

        criteria = await correction_criteria(provider, review_request, review_messages)
        review_request = replace(
            review_request,
            response_schema=CorrectiveReview,
            prompt_version=request.prompt_version + "-corrections-v2",
            system_instruction=load_agent_prompt(
                AgentPromptName.BUILD_CORRECTION_REVIEW
            )
            + "\n\n"
            + runtime_instruction(profile),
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
                    text="Current source and task mappings; seek counterexamples:\n"
                    + prompt_project(project),
                ),
                *review_messages,
                AIMessage(
                    role="user",
                    text="Independently extracted correction catalog:\n"
                    + criteria.model_dump_json(),
                ),
            ),
        )
    paths = {f.path for f in project.files}

    def check(assessment: CodeReviewAssessment) -> None:
        """Require actionable findings against files that actually exist."""
        if any(f.path not in paths for f in assessment.findings):
            raise ValueError("Review findings must reference an existing project path.")
        if criteria is not None:
            reconcile_corrections(assessment, criteria, project)

    raw_assessment = await generate_checked(provider, review_request, check)
    checks = (
        [item.model_dump() for item in raw_assessment.correction_checks]
        if criteria is not None
        else []
    )
    assessment = (
        reconcile_corrections(raw_assessment, criteria, project)
        if criteria is not None
        else raw_assessment
    )
    ready = assessment.verdict == "ready" and not any(
        finding.severity in {"high", "medium"} for finding in assessment.findings
    )
    return BuildReview(
        attempt=result.attempt,
        project_sha256=result.project_sha256,
        assessment=assessment,
        correction_checks=checks,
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
    focus = (
        "The native cases have passed independent review in their partitions. "
        "Review the assembled suite for cross-partition problems. Check the "
        "shared setup, routes, fixture contract, and test isolation for conflicts "
        "or missing prerequisites. Report material findings with the affected "
        "test ID and file path. Use a brief summary for passing checks. "
        "Report individual coverage only for cases explicitly requested below."
        if partitions_reviewed
        else "Review only these selected original cases: "
        + ", ".join(sorted(cases))
        + ". Other original cases belong to other partitions.\n\n"
        + load_agent_prompt(AgentPromptName.BUILD_VERIFICATION_REVIEW)
        + "\nEarlier findings are a checklist, not proof of current failure. "
        "Recheck every prior finding against the current test bodies; retain "
        "unfixed clauses even when a different clause has been repaired."
    )
    if partitions_reviewed and review_case_ids:
        focus += (
            "\nAlso audit complete coverage for the current task's original cases: "
            + ", ".join(sorted(review_case_ids))
            + ". Recheck every expected result in those cases against the tests."
        )
    if profile and profile.acceptance_server:
        focus += (
            "\nThe isolated HTTP verifier can call the app and read runner-produced "
            "developer results. The app's source, database, and log files are outside "
            "its filesystem. Flag any required step that reads those files directly "
            "or expects AIAE_DATA_DIR in the verifier. For a baseline that requires "
            "private storage or logging checks, require the app's developer tests to "
            "execute those assertions. The verifier must check their exact executed "
            "result entries and exercise the relevant public behavior. An endpoint "
            "status alone is insufficient evidence for a private assertion."
        )
    if suite.platform_cases:
        focus += (
            "\nFor each platform case, review exactly one deferred controller "
            "mapping against the original case. Evidence of execution comes "
            "from the controller later. Do not require or quote native test "
            "code for a valid deferred case. The host binds the capability "
            "to the review. Only native cases require executable quotations."
        )
    await review_artifact(
        provider,
        request,
        suite,
        focus=focus,
        require_candidate_quotes=True,
        required_coverage_ids=review_case_ids if partitions_reviewed else cases,
        enforce_source_inventory=False,
        candidate_quote_values=[file.content for file in suite.files],
        coverage_subjects={
            case.test_id: (f"platform_cases.{case.test_id}", case.capability)
            for case in suite.platform_cases
        },
    )
