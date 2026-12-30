"""Bind a saved review batch to the exact baseline and verify every affected story.

The originating conversation may suggest one edit. The worker routes the original
answers independently, keeping one writer per story and one atomic publication.
"""

import json
import re
from collections import defaultdict
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass
from functools import partial
from time import perf_counter
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import Field

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.schemas import RequirementOutput, StructuredOutput
from core.v1.services.conversation.review_reply import (
    RESPONSE_SEPARATOR,
    REVIEW_HEADER,
    discussion_body,
    explicit_review_answer,
    review_items,
    review_revision_target,
)
from core.v1.services.lifecycle.deliverable import RenderedDeliverable, WorkItemDraft
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.requirements.story_generation import _combine, generate_chunk
from utils.v1.errors import ConflictError, ProviderUnavailableError


@dataclass(frozen=True)
class Answer:
    """Pair a stakeholder reply with the exact saved question and its stable ID."""

    id: str
    question: str
    answer: str


class AnswerTarget(StructuredOutput):
    """One saved response can affect multiple stories."""

    answer_id: str
    requirement_ids: list[str] = Field(min_length=1)


class AnswerPlan(StructuredOutput):
    """Map each submitted answer to the stories it affects."""

    targets: list[AnswerTarget] = Field(min_length=1)


class AnswerProof(StructuredOutput):
    """Record whether one revised story implements an assigned answer."""

    answer_id: str
    requirement_id: str
    verdict: Literal["verified", "failed"]
    evidence: str
    issue: str


class AnswerReview(StructuredOutput):
    """Collect evidence for every assigned answer and story pair."""

    checks: list[AnswerProof] = Field(min_length=1)


def _invalid(detail: str) -> None:
    """Reject invalid routing or review output with a specific correction."""
    error = ProviderUnavailableError("provider_invalid_response")
    error.detail = detail
    raise error


def submitted_answers(
    body: str, revision: int, artifact_id: UUID, markdown: str
) -> list[Answer]:
    """Use the exact saved question, not the changing display number or an FR label."""
    section = re.search(r"(?ms)^## Open questions\n\n(.+?)(?=^## |\Z)", markdown)
    if not section:
        raise ConflictError("Open the latest questions before applying these answers.")
    questions = section[1].splitlines()
    answers = []
    for item in review_items(body):
        header = REVIEW_HEADER.match(item)
        if (
            not header
            or header["item"] != "Question"
            or header["artifact"] not in {"Business requirements", "Requirements"}
            or review_revision_target(item) != str(revision)
            or explicit_review_answer(discussion_body(item)) != item
        ):
            raise ConflictError(
                "Review the answers against the current requirements version."
            )
        question, _, answer = item[header.end() :].partition(RESPONSE_SEPARATOR)
        if questions.count("- " + question) != 1:
            raise ConflictError("A saved question no longer matches this version.")
        key = str(uuid5(NAMESPACE_URL, f"aiae:question:{artifact_id}:{question}"))
        answers.append(Answer(key, question, answer))
    if not answers or len({a.id for a in answers}) != len(answers):
        raise ConflictError(
            "Each question must have one answer in the current version."
        )
    return answers


def _targets(
    plan: AnswerPlan, answers: list[Answer], stories: dict[str, str]
) -> dict[str, list[Answer]]:
    """Validate complete routing and group answers by existing story ID."""
    by_id = {a.id: a for a in answers}
    if (
        len(plan.targets) != len(by_id)
        or {r.answer_id for r in plan.targets} != by_id.keys()
    ):
        _invalid("Map every supplied answer ID exactly once.")
    assigned = defaultdict(list)
    for row in plan.targets:
        if (
            len(set(row.requirement_ids)) != len(row.requirement_ids)
            or not set(row.requirement_ids) <= stories.keys()
        ):
            _invalid("Use distinct existing story IDs only.")
        for key in row.requirement_ids:
            assigned[key].append(by_id[row.answer_id])
    return dict(assigned)


def _proofs(
    review: AnswerReview,
    assigned: dict[str, list[Answer]],
    stories: dict[str, RequirementOutput],
    inventory: dict[str, dict[str, str]] | None = None,
    answer_ids: Collection[str] = (),
) -> dict[str, list[str]]:
    """Require all assigned proofs and accept only evidenced missing owners."""
    review = AnswerReview.model_validate(review)
    required = {(a.id, key) for key, rows in assigned.items() for a in rows}
    ids = {(p.answer_id, p.requirement_id) for p in review.checks}
    if not required <= ids or len(review.checks) != len(ids):
        _invalid("Verify every assigned answer and story pair exactly once.")
    known = answer_ids or {a for a, _ in required}
    failures = defaultdict(list)
    for proof in review.checks:
        key = proof.requirement_id
        missing = (proof.answer_id, key) not in required
        fields = []
        if key in stories:
            story = stories[key]
            fields.extend(
                d.detail
                for d in story.implementation_details
                if missing or d.status == "specified"
            )
            fields.extend(
                field
                for scenario in story.acceptance_scenarios
                if missing or scenario.coverage_status == "specified"
                for field in (scenario.given, scenario.when, scenario.then)
            )
        elif inventory and key in inventory:
            fields.extend(
                value for name, value in inventory[key].items() if name != "title"
            )
        quoted = proof.evidence.strip() and any(
            proof.evidence in field for field in fields
        )
        if missing and not (
            inventory is not None
            and proof.answer_id in known
            and proof.verdict == "failed"
            and proof.issue.strip()
            and quoted
        ):
            _invalid("Use a failed check with a known answer, story, quote and issue.")
        if proof.verdict != "verified" or not quoted:
            failures[key].append(
                f"{proof.answer_id} {proof.issue or 'Missing verified evidence'}"
            )
    return dict(failures)


def _close_questions(markdown: str, answers: list[Answer]) -> str:
    """Remove only the answered questions from the baseline's open list."""
    section = re.search(r"(?ms)^## Open questions\n\n(.+?)(?=^## |\Z)", markdown)
    assert section is not None
    closed = {"- " + a.question for a in answers}
    remaining = [
        line for line in section[1].splitlines() if line and line not in closed
    ]
    return (
        markdown[: section.start(1)]
        + "\n".join(remaining or ["- None recorded"])
        + "\n\n"
        + markdown[section.end(1) :]
    )


type Replacement = tuple[str, WorkItemDraft, AIResult]


async def revise_answers(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    existing: str,
    drafts: tuple[WorkItemDraft, ...],
    answers: list[Answer],
    write: Callable[[str, str, str], Awaitable[Replacement]],
) -> tuple[RenderedDeliverable, AIResult]:
    """Plan once, patch in parallel, and recheck only rejected stories."""
    started = perf_counter()
    sections = {}
    for match in re.finditer(r"(?ms)^## (REQ-\d+) · [^\n]+\n.*?(?=^## |\Z)", existing):
        if match[1] in sections:
            raise ConflictError("The baseline has duplicate requirement IDs.")
        sections[match[1]] = match[0]
    if sections.keys() != {draft.item_key for draft in drafts}:
        raise ConflictError("The saved story inventory does not match the baseline.")

    def details(draft: WorkItemDraft) -> dict[str, str]:
        """Keep rules expressed only in scenarios visible to routing and review."""
        return {
            "title": draft.title,
            "description": draft.description,
            "acceptance_criteria": draft.acceptance_criteria,
        }

    catalog = {d.item_key: details(d) for d in drafts}
    records = {a.id: {"question": a.question, "answer": a.answer} for a in answers}

    def request(
        instruction: str, data: dict, schema: type[StructuredOutput]
    ) -> AIRequest:
        """Ground routing and verification requests in the same approved source."""
        return AIRequest(
            system_instruction=instruction,
            messages=(
                AIMessage(role="user", text=json.dumps(data, ensure_ascii=False)),
            ),
            sources=(evidence.source,),
            response_schema=schema,
            model=gemini_config.GEMINI_MODEL,
            prompt_version="requirement-answer-batch-v2",
            thinking_level=(
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL
                if schema is AnswerReview
                else gemini_config.GEMINI_ROUTING_THINKING_LEVEL
            ),
        )

    routed = await generate_chunk(
        provider,
        request(
            render_prompt("requirements/approved_revision_messages", "route_answers"),
            {"answers": records, "stories": catalog},
            AnswerPlan,
        ),
        validate=lambda output: _targets(
            AnswerPlan.model_validate(output), answers, sections
        ),
    )
    assigned = _targets(routed.output, answers, sections)
    by_id = {a.id: a for a in answers}
    results = [routed]
    updated = {}
    failures = {}
    pending = assigned

    async def patch(key: str, items: list[Answer], feedback: list[str]) -> Replacement:
        """Apply assigned answers and any remaining findings to the latest story."""
        changes = {a.id: records[a.id] for a in items}
        brief = json.dumps(changes, ensure_ascii=False)
        if feedback:
            brief += "\n" + "\n".join(feedback)
        return await write(
            key, updated[key][0] if key in updated else sections[key], brief
        )

    def verify(output: AnswerReview) -> None:
        """Carry all valid findings from this pass into the next repair."""
        nonlocal failures
        failures = _proofs(output, pending, stories, inventory, by_id.keys())

    for _ in range(2):
        written = await run_independent(
            partial(patch, key, items, failures.get(key, []))
            for key, items in pending.items()
        )
        updated.update(zip(pending, written, strict=True))
        results.extend(row[2] for row in written)
        stories = {key: updated[key][2].output for key in pending}
        inventory = {
            key: details(updated[key][1]) if key in updated else row
            for key, row in catalog.items()
            if key not in pending
        }

        review = await generate_chunk(
            provider,
            request(
                render_prompt(
                    "requirements/approved_revision_messages", "verify_answers"
                ),
                {
                    "answers": records,
                    "inventory": inventory,
                    "assignments": {
                        k: [a.id for a in items] for k, items in pending.items()
                    },
                    "updated": {k: v.model_dump() for k, v in stories.items()},
                },
                AnswerReview,
            ),
            validate=verify,
        )
        results.append(review)
        if not failures:
            break
        for proof in review.output.checks:
            owners = assigned.setdefault(proof.requirement_id, [])
            answer = by_id[proof.answer_id]
            if answer not in owners:
                owners.append(answer)
        pending = {key: assigned[key] for key in failures}
    else:
        _invalid("Unverified decisions remain. The existing baseline is preserved.")
    markdown = existing
    for key, (replacement, _, _) in updated.items():
        markdown = markdown.replace(sections[key], replacement, 1)
    markdown = _close_questions(markdown, answers)
    rendered = RenderedDeliverable(
        markdown=markdown,
        message_body="Updated " + ", ".join(sorted(updated)) + ".",
        work_items=tuple(
            updated[d.item_key][1] if d.item_key in updated else d for d in drafts
        ),
    )
    return rendered, _combine(results, review.output, started)
