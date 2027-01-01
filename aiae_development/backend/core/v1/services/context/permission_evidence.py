"""Adjudicate access claims against the selected evidence before publication.

Keep the wording of each proposed permission separate from its source quotation.
"""

import json
from contextlib import suppress
from dataclasses import dataclass, replace
from time import perf_counter
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import Field, ValidationError
from pydantic.json_schema import SkipJsonSchema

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
    AIResult,
    AISource,
    combine_results,
    request_digest,
)
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    CoverageCheck,
    ReviewFinding,
)
from core.v1.services.agents.runtime.schemas import (
    ClarificationQuestionOutput,
    ContextPackageOutput,
    ContextPackageStatementOutput,
    ContextPermission,
    StructuredOutput,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.context.context_evidence import GroundingRecord
from core.v1.services.context.prompt_budget import require_message_budget
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_inventory import source_passages
from core.v1.services.context.source_references import markdown_reference
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from model.database.v1 import Message
from utils.v1.enum import MessageSenderType, QuestionAnswerMode
from utils.v1.errors import DomainError


class PermissionClarificationRequired(Exception):
    """Carry only reviewed, evidence-backed policy gaps to Clarification."""

    def __init__(
        self,
        questions: list[ClarificationQuestionOutput],
        review: ArtifactQualityReview | None = None,
    ) -> None:
        """Preserve the unresolved permission questions for human review."""
        super().__init__("A permission claim needs clarification.")
        self.questions = questions
        self.review = review


class PermissionPassage(StructuredOutput):
    """An exact quote from a selected document, user note or answer body."""

    reference: str = Field(min_length=1)
    quote: str = Field(min_length=1)


class ProposedRestriction(StructuredOutput):
    """Keep long reviewer findings verbatim, separate from publishable grants."""

    role: str = Field(min_length=1, max_length=100, pattern=r"^[^·\r\n]+$")
    action: str = Field(min_length=1, max_length=512, pattern=r"^[^·\r\n]+$")
    scope: str = Field(min_length=1, max_length=2048, pattern=r"^[^·\r\n]+$")
    rule_id: str | None = Field(
        default=None, min_length=1, max_length=240, pattern=r"^[^·\r\n]+$"
    )


class PermissionDecision(StructuredOutput):
    """Independent judgment of the full grant, including exceptions and limits."""

    grant_id: str = Field(min_length=1)
    status: Literal["supported", "narrower", "denied", "unsupported", "unresolved"]
    # Only the ID list is advertised to the model. Cached decisions hold the
    # actual source and exact quote, which must be reverified on every read.
    evidence: list[str] | SkipJsonSchema[list[PermissionPassage]]
    # Keep the short grant contract on the wire. An overlong correction
    # can only become a blocking finding, never an approved permission.
    authority: ContextPermission | SkipJsonSchema[ProposedRestriction] | None = Field(
        default=None,
        description="Corrected permission for narrower only. Otherwise null.",
    )
    reason: str = Field(min_length=1)
    question: str | None = Field(default=None, min_length=1)


type Grants = dict[str, tuple[str, ContextPackageStatementOutput]]


class UnassignedAction(StructuredOutput):
    """A required action whose authority is undecided in the sources."""

    question: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    evidence: list[str] = Field(min_length=1)


class PermissionReview(StructuredOutput):
    """Check declared grants and independently identify missing authority."""

    decisions: list[PermissionDecision] = Field(min_length=1)
    unassigned_actions: list[UnassignedAction] = Field(default_factory=list)

    def bind(
        self,
        grants: Grants,
        passages: dict[str, PermissionPassage],
        sources: dict[str, str],
    ) -> PermissionReview:
        """Bind the reviewer's selections to this draft and its immutable evidence."""
        review = self.model_copy(deep=True)
        for decision in review.decisions:
            selected = decision.evidence
            if not selected:
                continue
            if isinstance(selected[0], PermissionPassage):
                # Never replace or relax a supplied quotation or grant.
                for passage in selected:
                    passage.reference = sources.get(
                        passage.reference, passage.reference
                    )
                continue
            if len(set(selected)) != len(selected) or any(
                key not in passages for key in selected
            ):
                # Leave unbound selections for _verify's targeted repair.
                continue
            decision.evidence = [passages[key] for key in selected]
            if (
                decision.status == "supported"
                and decision.authority is None
                and decision.grant_id in grants
            ):
                decision.authority = grants[decision.grant_id][1].permission
        return review


class PermissionRevisionReview(PermissionReview):
    """Explicitly confirm the reviewed grant set and return only changed verdicts."""

    checked_grants: list[str] = Field(min_length=1)
    decisions: list[PermissionDecision]


@dataclass(frozen=True)
class PermissionEvidence:
    """Authorized inputs against which to validate a review, including a resume."""

    sources: SourceContext
    answers: tuple[Message, ...]
    records: tuple[GroundingRecord, ...]
    clarify: bool = False

    def passages(self) -> dict[str, tuple[str, tuple[str, ...]]]:
        """Exclude question text, generated summaries and assistant messages."""
        index = {
            str(source.artifact_id): (source.display_name, source_passages(source))
            for source in self.sources.sources
        }
        for note in self.records:
            if (
                note.sender_type == MessageSenderType.USER
                and not note.answered_question
            ):
                index[str(note.id)] = ("Conversation note", (note.body,))
        for answer in self.answers:
            index[str(answer.id)] = ("Conversation answer", (answer.body,))
        return index


@dataclass
class GrantRetry:
    """Carry verified citation checks or one proposed restriction to the next draft."""

    request: AIRequest | None = None
    evidence: PermissionEvidence | None = None
    expected: ContextPackageOutput | None = None
    retained: tuple[PermissionDecision, ...] = ()
    proposal: tuple[ContextPackageOutput, ReviewFinding, PermissionDecision] | None = (
        None
    )

    def restricted_draft(
        self, package: ContextPackageOutput, review: ArtifactQualityReview
    ) -> ContextPackageOutput | None:
        """Copy a single source-bound scope edit for a new review, never a verdict."""
        proposal, self.proposal = self.proposal, None
        if not proposal:
            return None
        original, finding, decision = proposal
        authority = decision.authority
        if (
            original is not package
            or review.findings != [finding]
            or not isinstance(authority, ContextPermission)
        ):
            return None
        # The path comes from the checked grant index, not model text.
        _, _, i, _, j, _ = finding.location.split("/")
        row = package.sections[int(i)].statements[int(j)]
        grant = row.permission
        refs = list(dict.fromkeys(p.reference for p in decision.evidence))
        if (
            not grant
            or grant.role != authority.role
            or grant.action != authority.action
            or grant.rule_id != authority.rule_id
            or not set(row.source_references) <= set(refs)
        ):
            return None
        draft = package.model_copy(deep=True)
        draft.sections[int(i)].statements[int(j)] = ContextPackageStatementOutput(
            text="Permission",
            permission=authority,
            classification="supported",
            source_references=refs,
        )
        return draft

    def remember(
        self,
        request: AIRequest,
        evidence: PermissionEvidence,
        package: ContextPackageOutput,
        output: PermissionReview,
    ) -> None:
        """Recognize only removal of extraneous references on rejected grants."""
        self.expected = None
        rows = [d for d in output.decisions if d.status == "supported"]
        if not rows or len(rows) == len(output.decisions):
            return
        expected = package.model_copy(deep=True)
        grants = [
            row
            for section in expected.sections
            for row in section.statements
            if row.permission
        ]
        for decision in output.decisions:
            if decision.status == "supported":
                continue
            if decision.status != "unsupported":
                return
            # _verify already bound every decision to an exact grant and
            # checked each selected passage against the original source.
            row = grants[int(decision.grant_id.removeprefix("GRANT")) - 1]
            selected = {p.reference for p in decision.evidence}
            if not selected or not selected < set(row.source_references):
                return
            row.source_references = [
                ref for ref in row.source_references if ref in selected
            ]
        self.request, self.evidence = request, evidence
        self.expected = expected
        self.retained = tuple(rows)

    def take(
        self,
        request: AIRequest,
        evidence: PermissionEvidence,
        package: ContextPackageOutput,
    ) -> list[PermissionDecision]:
        """Never reuse a verdict across a policy, answer, source or scope change."""
        expected, self.expected = self.expected, None
        if (
            self.request is request
            and self.evidence is evidence
            and expected == package
        ):
            return list(self.retained)
        return []


def _index_passages(
    sources: tuple[AISource, ...],
    aliases: dict[str, str],
    evidence: PermissionEvidence,
) -> tuple[
    tuple[AISource, ...],
    dict[str, PermissionPassage],
    dict[str, list[dict[str, int | str]]],
]:
    """Give each original passage an ID, preserving all competing source rows."""
    indexed = []
    passages = {}
    evidence_index = {}
    for source in sources:
        ref = str(source.artifact_id)
        alias = aliases.setdefault(ref, f"S{len(aliases) + 1}")
        if not isinstance(source.content, str):
            indexed.append(source)
            continue
        rows = []
        first = len(passages) + 1
        # A large-document digest can contain generated commentary. Only its
        # verified original passages may become evidence for an access claim.
        for original in source_passages(source):
            for line in original.splitlines():
                if not line.strip():
                    continue
                key = f"P{len(passages) + 1}"
                passages[key] = PermissionPassage(reference=ref, quote=line)
                rows.append(f"{key}\t{line}")
        if rows:
            # A range formatted like a citation can be mistaken for a grant's
            # proof. Only individual passage IDs can bind document evidence.
            evidence_index.setdefault(alias, []).append(
                {"first_passage": first, "last_passage": len(passages)}
            )
        indexed.append(replace(source, content="\n".join(rows)))
    # Formal answers keep their paired question in the request for interpretation.
    # A citation binds only the answer body. User notes work the same way.
    for item in (*evidence.answers, *evidence.records):
        if isinstance(item, GroundingRecord) and (
            item.sender_type != MessageSenderType.USER or item.answered_question
        ):
            continue
        ref = str(item.id)
        key = aliases.setdefault(ref, f"S{len(aliases) + 1}")
        if item.body.strip():
            passages.setdefault(key, PermissionPassage(reference=ref, quote=item.body))
            evidence_index[key] = [{"cite": key}]
    return tuple(indexed), passages, evidence_index


class _InvalidGrants(InvalidReviewResponseError):
    """Keep grant-specific feedback private to the bounded correction loop."""

    def __init__(self, issues: dict[str, str]) -> None:
        """Retain each failed permission check and its diagnostic category."""
        self.issues = issues
        super().__init__(diagnostics={"category": next(iter(issues.values()))})


def _field_issue(
    decision: PermissionDecision,
    row: ContextPackageStatementOutput,
    refs: set[str],
    uncertain: set[str],
) -> str | None:
    """Check the response contract without deciding what the evidence grants."""
    status = decision.status
    if not refs and status != "unsupported":
        return "missing_evidence"
    if (decision.question is not None) != (status == "unresolved"):
        return "question"
    if status == "supported":
        if (
            not isinstance(decision.authority, ContextPermission)
            or decision.authority != row.permission
        ):
            return "authority"
        if refs != set(row.source_references):
            return "supported_references"
        if refs & uncertain:
            return "uncertain_answer"
    elif status == "narrower":
        if decision.authority is None or decision.authority.model_dump(
            exclude_none=True
        ) == row.permission.model_dump(exclude_none=True):
            return "narrower_authority"
    elif decision.authority is not None:
        return "authority"
    if status == "unresolved" and refs.isdisjoint(row.source_references):
        return "unresolved_references"
    return None


def _permission_question(
    question: str,
    reason: str,
    refs: dict[str, None],
    passages: dict[str, tuple[str, tuple[str, ...]]],
) -> ClarificationQuestionOutput:
    """Use the host's source names and IDs for both kinds of policy gaps."""
    return ClarificationQuestionOutput(
        topic="Permission scope",
        question=question,
        reason=reason,
        required=True,
        answer_mode=QuestionAnswerMode.FREE_TEXT,
        source_references=[
            markdown_reference(f"{passages[ref][0]} | {ref}") for ref in refs
        ],
    )


def _unassigned_actions(
    review: PermissionReview,
    evidence: PermissionEvidence,
    passages: dict[str, tuple[str, tuple[str, ...]]],
    indexed: dict[str, PermissionPassage],
) -> tuple[list[ClarificationQuestionOutput], list[ReviewFinding]]:
    """Bind missing authority to original passages, never to a fabricated grant."""
    questions = []
    findings = []
    seen = {row.question for row in review.decisions if row.question}
    for gap in review.unassigned_actions:
        if (
            gap.question in seen
            or len(gap.evidence) != len(set(gap.evidence))
            or not set(gap.evidence) <= indexed.keys()
        ):
            raise InvalidReviewResponseError(
                diagnostics={"category": "action_evidence"}
            )
        seen.add(gap.question)
        selected = [indexed[key] for key in gap.evidence]
        if any(
            passage.reference not in passages
            or not any(passage.quote in text for text in passages[passage.reference][1])
            for passage in selected
        ):
            raise InvalidReviewResponseError(
                diagnostics={"category": "action_evidence"}
            )
        refs = dict.fromkeys(p.reference for p in selected)
        if evidence.clarify:
            questions.append(
                _permission_question(gap.question, gap.reason, refs, passages)
            )
        else:
            findings.append(
                ReviewFinding(
                    location="/sections",
                    issue=gap.reason,
                    evidence=json.dumps(
                        [p.model_dump() for p in selected], ensure_ascii=False
                    ),
                    correction=json.dumps(
                        {"status": "unresolved", "question": gap.question},
                        ensure_ascii=False,
                    ),
                    severity="material",
                    confidence="high",
                )
            )
    return questions, findings


def _verify(
    review: PermissionReview,
    grants: Grants,
    evidence: PermissionEvidence,
    indexed: dict[str, PermissionPassage] | None = None,
) -> tuple[ArtifactQualityReview, list[ClarificationQuestionOutput]]:
    """Bind each verdict to its candidate, original evidence and exact citation."""
    decisions = {d.grant_id: d for d in review.decisions}
    if len(review.decisions) != len(grants) or decisions.keys() != grants.keys():
        raise InvalidReviewResponseError(diagnostics={"category": "grant_ids"})

    passages = evidence.passages()
    uncertain = {
        str(answer.id)
        for answer in evidence.answers
        if getattr(answer, "answer_not_sure", False)
    }
    coverage = []
    questions, findings = _unassigned_actions(review, evidence, passages, indexed or {})
    issues = {}
    for grant_id, (path, row) in grants.items():
        decision = decisions[grant_id]
        if any(isinstance(value, str) for value in decision.evidence):
            issues[decision.grant_id] = "passage_ids"
            continue
        refs = dict.fromkeys(p.reference for p in decision.evidence)
        if any(
            passage.reference not in passages
            or not any(passage.quote in text for text in passages[passage.reference][1])
            for passage in decision.evidence
        ):
            issues[decision.grant_id] = "source_quote"
            continue

        if issue := _field_issue(decision, row, set(refs), uncertain):
            issues[decision.grant_id] = issue
            continue

        status = decision.status
        supported = status == "supported"
        proof = (
            decision.grant_id
            + " "
            + json.dumps(
                [p.model_dump() for p in decision.evidence], ensure_ascii=False
            )
        )
        coverage.append(
            CoverageCheck(
                evidence=proof,
                candidate_location=path,
                candidate_quote=row.text,
                status="covered"
                if supported
                else ("unsupported" if status == "unsupported" else "conflict"),
                explanation=decision.reason,
            )
        )
        if supported:
            continue
        if status == "unresolved" and evidence.clarify:
            questions.append(
                _permission_question(decision.question, decision.reason, refs, passages)
            )
        findings.append(
            ReviewFinding(
                location=path,
                issue=decision.reason,
                evidence=proof,
                correction=decision.model_dump_json(
                    exclude={"reason", "evidence", "grant_id"}, exclude_none=True
                ),
                severity="material",
                confidence="high",
            )
        )
    if issues:
        raise _InvalidGrants(issues)
    return ArtifactQualityReview(
        coverage=coverage, findings=findings, decision_checks=[]
    ), questions


def _correction(
    access: AIRequest,
    grants: Grants,
    retained: list[PermissionDecision],
    feedback: str,
    *,
    owner_revision: bool = False,
) -> AIRequest:
    """Keep the original IDs and competing evidence throughout recovery."""
    done = {d.grant_id for d in retained}
    sources = access.sources
    candidate = json.loads(sources[-1].content)
    if done and candidate["scope"] == "grants_and_uncertainties":
        # The concurrent reviewer owns prose coverage. Keep the role, action,
        # scope and rule as context, without inviting a second verdict.
        for section in candidate["sections"]:
            for row in section["statements"]:
                if row.get("grant_id") in done:
                    if owner_revision:
                        row["previous_grant_id"] = row.pop("grant_id")
                    else:
                        row.pop("grant_id")
                    row.pop("classification")
        content = json.dumps(candidate, ensure_ascii=False, separators=(",", ":"))
        sources = (
            *sources[:-1],
            replace(
                sources[-1], artifact_id=uuid5(NAMESPACE_URL, content), content=content
            ),
        )
    # Keep the original system instruction and immutable document prefix
    # eligible for provider caching. Never append a previous attempt's feedback.
    if owner_revision and done == grants.keys():
        challenge = render_prompt(
            "context/context_package_service_messages",
            "access_revision_challenge",
            targets=", ".join(grants),
        )
        messages = (*access.messages, AIMessage("user", challenge))
        require_message_budget(messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
        return replace(
            access,
            sources=sources,
            recovery=True,
            messages=messages,
            response_schema=PermissionRevisionReview,
        )
    correction = AIMessage(
        "user",
        render_prompt(
            "context/context_package_service_messages",
            "access_review_retry",
            issue=feedback,
            targets=", ".join(key for key in grants if key not in done),
        )
        + (
            "\n"
            + render_prompt(
                "context/context_package_service_messages", "access_revision_retry"
            )
            if owner_revision
            else ""
        ),
    )
    messages = (*access.messages, correction)
    require_message_budget(messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
    return replace(access, sources=sources, recovery=True, messages=messages)


def _citation_feedback(
    issues: dict[str, str],
    review: PermissionReview,
    grants: Grants,
    aliases: dict[str, str],
) -> str:
    """Explain citation mismatches using only application-assigned aliases."""
    feedback = issues.copy()
    for decision in review.decisions:
        key = decision.grant_id
        if issues.get(key) != "supported_references":
            continue
        expected = set(grants[key][1].source_references)
        actual = {p.reference for p in decision.evidence}
        for label, refs in (
            ("missing", expected - actual),
            ("extra", actual - expected),
        ):
            if refs:
                feedback[key] += f" {label} " + ", ".join(
                    sorted(aliases[ref] for ref in refs if ref in aliases)
                )
    return json.dumps(feedback)


def _exhausted(category: str, count: int) -> InvalidReviewResponseError:
    """Expose only a trusted category and count to the worker timeline."""
    error = InvalidReviewResponseError(diagnostics={"category": category})
    error.validation_locations = ["Permission review"]
    reason = {
        "grant_ids": "missing, duplicate or unknown grant IDs",
        "schema": "invalid response format",
        "supported_references": "citations did not match the listed sources",
        "unresolved_references": "no listed source cited for the policy question",
        "passage_ids": "unknown or repeated passage IDs",
        "source_quote": "unverified source quotations",
        "uncertain_answer": "uncertain answers cited as approval",
        "missing_evidence": "missing evidence",
        "action_evidence": "unverified evidence for an unassigned action",
    }.get(category, "invalid decision fields")
    noun = "grant" if count == 1 else "grants"
    error.message = f"Permission review could not verify {count} {noun} ({reason})."
    error.args = (error.message,)
    return error


async def _resume_decisions(
    storage: ArtifactStorage,
    key: str,
    grants: Grants,
    evidence: PermissionEvidence,
    indexed: dict[str, PermissionPassage],
) -> PermissionReview | None:
    """A checkpoint may supply a strict subset, never a completed review."""
    with suppress(DomainError, OSError, ValidationError):
        if saved := await read_json(storage, key, 5_000_000):
            partial = PermissionReview.model_validate(saved)
            ids = {d.grant_id for d in partial.decisions}
            if ids < grants.keys():
                _verify(partial, {gid: grants[gid] for gid in ids}, evidence, indexed)
                return partial
    return None


def _verified_subset(
    error: StructuredResponseError,
    remaining: Grants,
    evidence: PermissionEvidence,
    passages: dict[str, PermissionPassage],
    aliases: dict[str, str],
) -> list[PermissionDecision]:
    """Recover only independently verifiable approvals from a schema failure."""
    if (
        not error.raw_response
        or error.diagnostics.get("category") != "schema"
        or error.diagnostics.get("schema") != "PermissionReview"
    ):
        return []
    # The shared parser rejects duplicate keys and invalid JSON before
    # raising a schema error. Never accept an unbound or repeated grant ID.
    with suppress(ValueError, RecursionError):
        data = json.loads(error.raw_response)
        if (
            not isinstance(data, dict)
            or not data.keys() <= {"decisions", "unassigned_actions"}
            or "decisions" not in data
            or data.get("unassigned_actions", []) != []
        ):
            return []
        rows = data["decisions"]
        if not isinstance(rows, list) or len(rows) != len(remaining):
            return []
        if any(
            not isinstance(r, dict) or not isinstance(r.get("grant_id"), str)
            for r in rows
        ):
            return []
        if {r["grant_id"] for r in rows} != remaining.keys():
            return []
        checked = []
        for row in rows:
            key = row["grant_id"]
            if row.get("status") != "supported":
                continue
            with suppress(ValidationError, InvalidReviewResponseError):
                grant = {key: remaining[key]}
                result = PermissionReview(decisions=[row]).bind(
                    grant, passages, aliases
                )
                _verify(result, grant, evidence)
                checked.extend(result.decisions)
        if len(checked) < len(rows):
            return checked
    return []


def _prior_grants(
    grants: Grants,
    evidence: PermissionEvidence,
    prior: ArtifactQualityReview,
    retained_ids: set[str],
    unchanged_grants: set[str],
) -> list[PermissionDecision]:
    """Rebind only unchanged grants with independently verified, exact citations."""
    verified = []
    for key, (path, row) in grants.items():
        if not row.permission or (
            path not in unchanged_grants and row.permission.rule_id not in retained_ids
        ):
            continue
        proofs = [
            proof
            for proof in prior.coverage
            if proof.candidate_location == path
            and proof.status == "covered"
            and proof.candidate_quote == row.text
            and proof.evidence.startswith(key + " [")
        ]
        if len(proofs) != 1:
            continue
        proof = proofs[0]
        with suppress(InvalidReviewResponseError, ValidationError, ValueError):
            decision = PermissionDecision(
                grant_id=key,
                status="supported",
                authority=row.permission,
                evidence=json.loads(proof.evidence.partition(" ")[2]),
                reason=proof.explanation,
            )
            _verify(
                PermissionReview(decisions=[decision]), {key: grants[key]}, evidence
            )
            verified.append(decision)
    return verified


async def review_permissions(
    provider: AIProvider,
    request: AIRequest,
    package: ContextPackageOutput,
    *,
    evidence: PermissionEvidence,
    storage: ArtifactStorage | None = None,
    cached_only: bool = False,
    full_coverage: bool = False,
    retry: GrantRetry | None = None,
    prior_review: ArtifactQualityReview | None = None,
    retained_ids: set[str] | None = None,
    unchanged_grants: set[str] | None = None,
) -> AIResult:
    """Check every grant against all sources and rebind proof to its current path.

    Only a concurrent review of the whole package can own prose contradictions.
    Partial reviews and standalone calls still need all candidate statements.
    """
    grants = {}
    aliases = {}
    sections = []
    for i, section in enumerate(package.sections):
        statements = []
        for j, row in enumerate(section.statements):
            if (
                full_coverage
                and not row.permission
                and row.classification == "supported"
            ):
                continue
            wire = row.model_dump()
            wire["source_references"] = [
                aliases.setdefault(ref, f"S{len(aliases) + 1}")
                for ref in row.source_references
            ]
            if row.permission:
                key = f"GRANT{len(grants) + 1}"
                grants[key] = (f"/sections/{i}/statements/{j}/text", row)
                wire.pop("text")
                wire["grant_id"] = key
            elif row.classification == "supported":
                wire.pop("classification")
                wire.pop("source_references")
            statements.append(wire)
        if statements:
            sections.append({"heading": section.heading, "statements": statements})
    indexed, passages, evidence_index = _index_passages(
        request.sources, aliases, evidence
    )
    source_ids = {key: ref for ref, key in aliases.items()}
    candidate = json.dumps(
        {
            "scope": "grants_and_uncertainties" if full_coverage else "whole_package",
            "sections": sections,
            "source_ids": source_ids,
            "evidence_index": evidence_index,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    access = replace(
        request,
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        response_schema=PermissionReview,
        system_instruction=load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        + "\n\n"
        + render_prompt("context/context_package_service_messages", "access_review"),
        sources=(
            *indexed,
            AISource(
                artifact_id=uuid5(NAMESPACE_URL, candidate),
                display_name="candidate-for-review.json",
                category="candidate_for_review",
                media_type="application/json",
                content=candidate,
            ),
        ),
    )
    require_message_budget(access.messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
    started = perf_counter()
    usage = []
    cached = None
    if storage is not None:
        digest = request_digest(access, provider)
        key = f"review-cache/{digest}.json"
        partial_key = f"review-cache/permission-partial/{digest}.json"
        with suppress(DomainError, OSError):
            cached = await read_json(storage, key, 5_000_000)

    if cached is not None:
        try:
            output = PermissionReview.model_validate(cached)
            review, questions = _verify(output, grants, evidence, passages)
        except ValidationError, InvalidReviewResponseError:
            cached = None
        else:
            usage.append(AIResult(output, "reviewed-cache", access.model, 0, 0, 0, ""))
    if cached is None:
        if cached_only:
            raise InvalidReviewResponseError()
        partial = (
            await _resume_decisions(storage, partial_key, grants, evidence, passages)
            if storage is not None
            else None
        )
        retained = partial.decisions if partial else []
        pending = partial.unassigned_actions if partial else []
        feedback = "Remaining decisions require verification"
        # A complete review gets one retry. A final call is allowed only
        # for an identified subset after checking every ID and retained row.
        first_attempt = 1 if retained else 0
        if not retained and retry is not None and full_coverage:
            retained = retry.take(request, evidence, package)
        if (
            not retained
            and full_coverage
            and prior_review
            and (retained_ids or unchanged_grants)
        ):
            retained = _prior_grants(
                grants,
                evidence,
                prior_review,
                retained_ids or set(),
                unchanged_grants or set(),
            )
            if retained:
                feedback = (
                    "The other grants have verified citations. Recheck their scope "
                    "against the new note and all changes. If a prior grant is "
                    "affected, report it too, using its original grant ID."
                )
        for attempt in range(first_attempt, 3):
            call = (
                _correction(
                    access,
                    grants,
                    retained,
                    feedback,
                    owner_revision=prior_review is not None,
                )
                if attempt or retained
                else access
            )
            output = None
            try:
                result = await provider.generate(call)
                usage.append(result)
                if not isinstance(result.output, PermissionReview):
                    raise InvalidReviewResponseError()
                if call.response_schema is PermissionRevisionReview and (
                    not isinstance(result.output, PermissionRevisionReview)
                    or len(result.output.checked_grants) != len(grants)
                    or set(result.output.checked_grants) != grants.keys()
                ):
                    raise InvalidReviewResponseError(
                        diagnostics={"category": "grant_ids"}
                    )
                output = result.output.bind(grants, passages, source_ids)
                if retained or pending:
                    # A new authority verdict supersedes the earlier proof.
                    replaced = {d.grant_id for d in output.decisions}
                    retained = [d for d in retained if d.grant_id not in replaced]
                    # Correcting a grant citation cannot erase an independent
                    # authority gap already tied to this exact source snapshot.
                    submitted = {gap.question for gap in output.unassigned_actions}
                    output = output.model_copy(
                        update={
                            "decisions": [*retained, *output.decisions],
                            "unassigned_actions": [
                                *output.unassigned_actions,
                                *(
                                    gap
                                    for gap in pending
                                    if gap.question not in submitted
                                ),
                            ],
                        }
                    )
                review, questions = _verify(output, grants, evidence, passages)
                break
            except (StructuredResponseError, InvalidReviewResponseError) as error:
                if call.response_schema is PermissionRevisionReview:
                    # An incomplete challenge cannot establish the retained set.
                    # Reopen every grant on the ordinary correction path.
                    retained = []
                    category = "grant_ids"
                    feedback = "Recheck all grants and their original citations."
                    scoped = False
                elif isinstance(error, _InvalidGrants) and output is not None:
                    issues = error.issues
                    pending = output.unassigned_actions
                    retained = [d for d in output.decisions if d.grant_id not in issues]
                    category = error.diagnostics["category"]
                    feedback = _citation_feedback(issues, output, grants, aliases)
                    scoped = bool(retained)
                elif isinstance(error, StructuredResponseError):
                    done = {d.grant_id for d in retained}
                    recovered = _verified_subset(
                        error,
                        {k: v for k, v in grants.items() if k not in done},
                        evidence,
                        passages,
                        source_ids,
                    )
                    retained = [*retained, *recovered]
                    category = "schema"
                    feedback = json.dumps(error.diagnostics["issues"][:4])
                    scoped = bool(recovered)
                else:
                    category = error.diagnostics.get("category", "schema")
                    feedback = category
                    scoped = False
                if attempt == 2 or (attempt == 1 and not scoped):
                    if retained and storage is not None:
                        partial = PermissionReview(
                            decisions=retained, unassigned_actions=pending
                        )
                        with suppress(DomainError, OSError):
                            await save_json(
                                storage, partial_key, partial.model_dump(mode="json")
                            )
                    raise _exhausted(category, len(grants) - len(retained)) from error
        if storage is not None:
            with suppress(DomainError, OSError):
                await save_json(
                    storage,
                    key,
                    output.model_dump(mode="json", exclude={"checked_grants"}),
                )
                if first_attempt:
                    await storage.delete(partial_key)

    if questions:
        raise PermissionClarificationRequired(questions, review)
    if review.findings:
        if retry is not None and full_coverage and not output.unassigned_actions:
            retry.remember(request, evidence, package, output)
            disputed = [row for row in output.decisions if row.status != "supported"]
            if (
                len(disputed) == 1
                and disputed[0].status == "narrower"
                and not any(
                    getattr(answer, "answer_not_sure", False)
                    for answer in evidence.answers
                )
            ):
                retry.proposal = (package, review.findings[0], disputed[0])
        error = QualityReviewError(review)
        error.usage = tuple(usage)
        raise error
    return combine_results(usage, review, started)
