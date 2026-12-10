"""Bind correction review to an explicit, source-backed obligation catalog.

The model identifies applicable obligations and judges their implementation. The host
preserves every catalog identity and validates exact source citations before acceptance.
"""

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Literal

from pydantic import Field

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.schemas import BuildModel, BuildProject
from core.v1.services.build.structured_generation import generate_checked
from model.api.v1.code_change import CodeReviewAssessment, CodeReviewFinding


class CorrectionCriterion(BuildModel):
    """Identify one source-supported corrective acceptance obligation."""

    criterion_id: str = Field(pattern=r"^COR-\d{3,}$")
    feedback_quote: str = Field(min_length=1, max_length=3000)
    obligation: str = Field(min_length=1, max_length=1500)


class CorrectionCriteria(BuildModel):
    """Keep applicable corrections distinct from pending task scope."""

    criteria: list[CorrectionCriterion] = Field(max_length=40)


class CorrectionEvidence(BuildModel):
    """Quote actual candidate source supporting a correction judgment."""

    path: str
    quote: str | None = Field(default=None, min_length=1, max_length=1000)
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)


class CorrectionCheck(BuildModel):
    """Record closure or an open defect for exactly one catalog item."""

    criterion_id: str
    status: Literal["resolved", "open"]
    rationale: str = Field(min_length=1, max_length=1200)
    evidence: list[CorrectionEvidence] = Field(min_length=1, max_length=4)


class CorrectiveReview(CodeReviewAssessment):
    """Require source evidence beyond a general ready summary."""

    correction_checks: list[CorrectionCheck] = Field(max_length=40)


async def correction_criteria(
    provider: AIProvider,
    request: AIRequest,
    feedback: tuple[AIMessage, ...],
    *,
    root: Path | None = None,
) -> CorrectionCriteria:
    """Extract once per exact feedback, task scope, instruction and model."""
    prompt = load_agent_prompt(AgentPromptName.BUILD_CORRECTION_CRITERIA)
    scope = tuple(s for s in request.sources if s.category == "build_task_scope")
    comments = "\n".join(message.text for message in feedback)
    identity = json.dumps(
        {
            "prompt": prompt,
            "model": request.model,
            "thinking": gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
            "feedback": comments,
            "scope": [str(s.content) for s in scope],
        },
        sort_keys=True,
    )
    path = (root or BuildConfig().AIAE_BUILD_ROOT / "correction-criteria") / (
        hashlib.sha256(identity.encode()).hexdigest() + ".json"
    )

    def validate(value: CorrectionCriteria) -> None:
        """Reject duplicated identities and unsupported correction quotations."""
        ids = [item.criterion_id for item in value.criteria]
        unsupported = []
        normalized = " ".join(comments.split())
        for item in value.criteria:
            if " ".join(item.feedback_quote.split()) in normalized:
                continue
            # Machine feedback may embed an exact quoted value inside JSON. Bind
            # its literal serialization back to the source; never fuzzy-match it.
            representations = [
                json.dumps(item.feedback_quote, ensure_ascii=ascii_only)[1:-1]
                for ascii_only in (True, False)
            ]
            literal = next(
                (
                    s
                    for s in representations
                    if len(s) <= 3000 and " ".join(s.split()) in normalized
                ),
                None,
            )
            if literal is None:
                unsupported.append(item.criterion_id)
            else:
                item.feedback_quote = literal
        if len(ids) != len(set(ids)) or unsupported:
            raise ValueError(
                "Use unique correction IDs and short literal feedback quotations. "
                "Recopy exact capitalization and JSON escape characters; do not "
                "decode or paraphrase. Unsupported quotation IDs: "
                + ", ".join(unsupported)
            )

    if path.is_file():
        value = CorrectionCriteria.model_validate_json(path.read_text())
        validate(value)
        return value
    value = await generate_checked(
        provider,
        replace(
            request,
            system_instruction=prompt,
            sources=scope,
            messages=feedback,
            response_schema=CorrectionCriteria,
            prompt_version="build-corrections-v2",
            max_output_tokens=request.max_output_tokens,
            thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
        ),
        validate,
    )
    save_snapshot(path, value)
    return value


def reconcile_corrections(
    value: CorrectiveReview,
    criteria: CorrectionCriteria,
    project: BuildProject,
) -> CodeReviewAssessment:
    """Require every catalog item and exact source evidence; open items block ready."""
    expected = {item.criterion_id for item in criteria.criteria}
    ids = [item.criterion_id for item in value.correction_checks]
    if len(ids) != len(set(ids)) or set(ids) != expected:
        raise ValueError("Assess every exact correction criterion once; omit none.")
    files = {file.path: file.content for file in project.files}
    invalid = []
    for check in value.correction_checks:
        for evidence in check.evidence:
            source = files.get(evidence.path, "")
            if evidence.line_start is not None:
                start = evidence.line_start
                end = evidence.line_end or start
                lines = source.splitlines(keepends=True)
                selection = (
                    "".join(lines[start - 1 : end]).strip()
                    if 1 <= start <= end <= len(lines) and end - start < 12
                    else ""
                )
                evidence.quote = selection if 0 < len(selection) <= 1000 else None
            elif evidence.quote and evidence.quote not in source:
                # Citations may omit display indentation. Anchor consecutive full
                # lines and retain the actual source bytes; edits stay byte-exact.
                quoted = evidence.quote.splitlines()
                lines = source.splitlines()
                if len(quoted) > 1:
                    for start in range(len(lines) - len(quoted) + 1):
                        actual = lines[start : start + len(quoted)]
                        if [s.strip() for s in actual] == [s.strip() for s in quoted]:
                            evidence.quote = "\n".join(actual)
                            break
            if (
                evidence.path not in files
                or not evidence.quote
                or evidence.quote not in source
            ):
                invalid.append(
                    check.criterion_id
                    + " in "
                    + evidence.path
                    + ": "
                    + repr((evidence.quote or "")[:180])
                )
    if invalid:
        raise ValueError(
            "Correction evidence must quote exact current source bytes. "
            "Use a valid printed line range of 1–12 lines or recopy a short "
            "exact current-source quote for each invalid citation; "
            "do not join lines or infer text: " + "; ".join(invalid)
        )
    assessment = CodeReviewAssessment.model_validate(
        value.model_dump(exclude={"correction_checks"})
    )
    for check in value.correction_checks:
        if check.status == "open":
            assessment.verdict = "needs_attention"
            if len(assessment.findings) < 12:
                assessment.findings.append(
                    CodeReviewFinding(
                        severity="medium",
                        path=check.evidence[0].path,
                        evidence=(
                            check.criterion_id + ": " + (check.evidence[0].quote or "")
                        )[:1200],
                        recommendation=check.rationale,
                    )
                )
    return assessment
