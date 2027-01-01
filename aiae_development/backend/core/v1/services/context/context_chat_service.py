"""Grounded answers and exact-version changes in an open project conversation.

The service builds grounding from exact-version artifacts, formal answers and generated
Context documents. It records cited answers and routes explicit changes through
the existing lifecycle and review rules.
"""

import asyncio
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from functools import partial
from hashlib import sha256
from time import perf_counter
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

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
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.evidence_scope import source_context_selection
from core.v1.services.agents.runtime.memory import CATEGORIES, summarize, terms
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.agents.runtime.schemas import (
    GroundedChatOutput,
    ReviewSuggestion,
    SavedAnswerAssessment,
    StageChangeOutput,
)
from core.v1.services.context.artifact_comparison import (
    ARTIFACTS,
    compare_saved,
    comparison_request,
    locate_plan_task,
    task_lookup,
)
from core.v1.services.context.chat_changes import (
    bind_proposal_selection,
    context_request_text,
    er_field_rename,
    may_request_change,
    previous_proposal,
    queue_chat_change,
    record_related_changes,
    requirement_rename,
    standalone_rename,
)
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.prompt_budget import require_message_budget
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
)
from core.v1.services.context.source_extractors import label_untrusted_text
from core.v1.services.context.source_references import markdown_reference
from core.v1.services.conversation.review_questions import (
    REVIEW_TITLES,
    ReviewQuestion,
    has_recorded_answer,
    saved_questions,
)
from core.v1.services.conversation.review_reply import (
    DISCUSSION_SEPARATOR,
    RESPONSE_SEPARATOR,
    REVIEW_BATCH,
    REVIEW_HEADER,
    allows_review_revision,
    confirmed_answer,
    discussion_body,
    explicit_replies,
    is_attached_review_turn,
    review_revision_target,
)
from core.v1.services.conversation.scope_service import (
    ConversationScope,
    ConversationScopeService,
)
from core.v1.services.data_design.display_labels import (
    FlowLabelEdit,
    caption_names,
    caption_request,
    flow_for_display,
    rename_flow_label,
)
from core.v1.services.lifecycle.evidence_queries import (
    deliverable_stage,
    display_titles,
    latest_artifact_object,
    latest_artifact_objects,
    required_roles,
)
from core.v1.services.lifecycle.evidence_query import SavedQuerySource, indexed_query
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.execution_service import (
    ExecutionService,
)
from core.v1.services.lifecycle.review_answers import list_review_answers
from core.v1.services.lifecycle.summary import (
    REVIEWED_KINDS,
    latest_clarification_batch,
    load_lifecycle_summary,
    load_revision_impact,
)
from core.v1.services.requirements.title_edits import rename_requirement
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import ContextResponseGenerateRequest
from model.api.v1.conversation import (
    MessageResponse,
    RequirementChangeProposal,
    StageChangeProposal,
)
from model.database.v1 import (
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Message,
    SystemVersion,
    WorkItem,
)
from utils.v1.constant import (
    EVENT_CONVERSATION_MESSAGE_CREATED,
    MAX_MESSAGE_BODY_LENGTH,
)
from utils.v1.enum import (
    ArtifactScanStatus,
    ArtifactStorageStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
)
from utils.v1.errors import ConflictError, DomainError, ProviderUnavailableError
from utils.v1.section_access import (
    is_project_conversation,
    is_project_wide_conversation,
    project_conversation_section,
    require_section_editor,
)

_RUN_TYPE = "context_chat"
_AGENT_KEY = "clarification_agent"
_STEP_KEY = "context.chat"
_MISSING_EVIDENCE_MESSAGE = (
    "I couldn’t verify that from the project’s saved information. "
    "If you have a relevant document, attach it here and I can check."
)
_OFF_TOPIC_MESSAGE = (
    "I can help with this project and how to use AIAE. "
    "Ask me about your requirements, decisions, or progress."
)


@dataclass(frozen=True, slots=True)
class _GroundingRecord:
    """Store one ordered conversation record used to ground chat."""

    id: UUID
    sequence_no: int
    body: str
    sender_type: MessageSenderType
    sender_id: UUID | None = None
    reply_to_message_id: UUID | None = None
    review_answer_saved: bool = False
    change_followup: bool = False


@dataclass(frozen=True, slots=True)
class _ChatGrounding:
    """Group conversation history and authoritative Context records."""

    latest_message: Message | None
    history: tuple[_GroundingRecord, ...]
    formal_answers: tuple[_GroundingRecord, ...]
    current_understanding: _GroundingRecord | None
    clarification_record: _GroundingRecord | None = None
    project_record: _GroundingRecord | None = None
    deliverables: tuple[tuple[str, UUID], ...] = ()
    approved_revisions: dict[UUID, int] = field(default_factory=dict)
    requirement_titles: dict[str, str] = field(default_factory=dict)
    recall: tuple[_GroundingRecord, ...] = ()

    @property
    def records(self) -> tuple[_GroundingRecord, ...]:
        """Return all grounding records in conversation order."""
        combined = [*self.recall, *self.history, *self.formal_answers]
        if self.clarification_record is not None:
            combined.append(self.clarification_record)
        if self.project_record is not None:
            combined.append(self.project_record)
        if self.current_understanding is not None:
            combined.append(self.current_understanding)
        return tuple(
            sorted(
                combined,
                key=lambda item: (item.sequence_no, str(item.id)),
            )
        )

    def provider_records(self, max_bytes: int) -> tuple[_GroundingRecord, ...]:
        """Keep the newest turn and formal evidence intact as history grows."""
        prior = {r.id for r in self.recall}
        records = tuple(
            r
            for r in self.records
            if r is not self.project_record and r.id not in prior
        )
        remaining = max_bytes - sum(len(r.body.encode()) for r in records)
        fits = remaining >= 0
        if (fits and not prior) or not self.history:
            return records
        # Reserve a small part of the budget for older user decisions. Formal
        # evidence and the current question always win over a summary.
        reserve = min(max_bytes // 5, 16384, 4096 + 384 * len(prior))
        omitted = set()
        for turn in self.history[:-1]:
            if remaining >= reserve and turn.sender_type != MessageSenderType.AGENT:
                break
            omitted.add(turn.id)
            remaining += len(turn.body.encode())
        kept = tuple(r for r in records if r.id not in omitted)
        candidates = [
            r
            for r in (*self.recall, *self.history)
            if (r.id in prior or r.id in omitted)
            and r.sender_type == MessageSenderType.USER
        ]
        summary = summarize(
            ((r.sequence_no, r.body) for r in candidates),
            self.history[-1].body,
            min(remaining, reserve),
        )
        if not summary:
            # A keyword match may be an unrelated question. Preserve all
            # recent messages when no useful excerpt would replace them.
            return records if fits else kept
        return (replace(candidates[0], body=summary), *kept)

    @property
    def has_formal_records(self) -> bool:
        """Return whether formal answers or an Understanding are available."""
        return bool(
            self.formal_answers or self.current_understanding or self.project_record
        )


def _review_request(
    provider_request: AIRequest,
    prompt_version: str,
    review_intent: Literal["answer", "suggest"] | None,
    explicit_save: bool,
    assess_answer: bool,
    replies: list[str],
    candidates: dict[int, ReviewQuestion],
) -> AIRequest:
    """Choose one response contract for the current question or answer."""
    if review_intent == "suggest":
        provider_request = replace(
            provider_request,
            prompt_version=prompt_version,
            response_schema=ReviewSuggestion,
            system_instruction=render_prompt(
                "context/context_chat_service_messages",
                "suggest_review_answer",
            ),
        )
    elif explicit_save:
        directive = render_prompt(
            "context/context_chat_service_messages",
            "assess_saved_answer" if assess_answer else "save_review_answer",
        )
        if len(replies) > 1:
            directive += "\n" + render_prompt(
                "context/context_chat_service_messages", "review_batch"
            )
        provider_request = replace(
            provider_request,
            prompt_version=prompt_version,
            response_schema=SavedAnswerAssessment
            if assess_answer
            else provider_request.response_schema,
            system_instruction=provider_request.system_instruction + "\n\n" + directive,
        )
    elif candidates:
        choices = [
            {"question_ref": ref, "question": question.text}
            for ref, question in candidates.items()
        ]
        provider_request = replace(
            provider_request,
            system_instruction=provider_request.system_instruction
            + "\n\n"
            + render_prompt(
                "context/context_chat_service_messages",
                "open_review_questions",
            ),
            messages=(
                AIMessage(
                    role="user",
                    text=json.dumps(choices, ensure_ascii=False),
                ),
                *provider_request.messages,
            ),
        )
    return provider_request


async def _display_rename(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    storage: ArtifactStorage,
    text: str,
    titles: dict[str, str],
    flow_id: UUID | None,
) -> tuple[tuple[str, str, str] | None, FlowLabelEdit | None]:
    """Resolve a standalone caption edit against the authorized artifacts."""
    caption_edit = None
    rename = requirement_rename(text, titles)
    if (
        not rename
        and flow_id
        and (caption := caption_request(text) or standalone_rename(text))
    ):
        graph = await flow_for_display(session, principal, system_id, flow_id, storage)
        matches = [
            (key, name)
            for key, name in caption_names(graph).items()
            if caption[0].casefold() in (key.casefold(), name.casefold())
        ]
        if len(matches) == 1 and len(caption[1]) <= 160 and caption[1].isprintable():
            key, expected = matches[0]
            caption_edit = FlowLabelEdit(key=key, expected=expected, label=caption[1])
    return rename, caption_edit


async def _apply_display_edit(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    storage: ArtifactStorage,
    correlation_id: UUID,
    locked_scope: ConversationScope,
    deliverables: dict[str, UUID],
    rename: tuple[str, str, str] | None,
    flow_id: UUID | None,
    caption_edit: FlowLabelEdit | None,
) -> tuple[str, UUID | None]:
    """Apply a display change under the edit lock and return its chat response."""
    response_body = ""
    changed_caption = None
    if caption_edit:
        try:
            async with session.begin_nested():
                await rename_flow_label(
                    session,
                    principal,
                    system_id,
                    flow_id,
                    caption_edit,
                    correlation_id,
                    storage,
                    commit=False,
                )
            changed_caption = flow_id
            response_body = f"Renamed the diagram label to “{caption_edit.label}”."
        except DomainError as error:
            response_body = error.message
    if rename:
        key, old_title, new_title = rename
        try:
            async with session.begin_nested():
                require_section_editor(locked_scope, principal, "requirement_baseline")
                artifact = await session.get(
                    Artifact, deliverables["requirement_baseline"]
                )
                if not await rename_requirement(
                    session,
                    principal,
                    artifact,
                    key,
                    old_title,
                    new_title,
                    correlation_id,
                ):
                    raise ConflictError(
                        "Resolve the review in Business requirements first."
                    )
            response_body = (
                f"Renamed {key} to “{new_title}”. No downstream updates needed."
            )
        except DomainError as error:
            response_body = f"I couldn’t rename {key}. {error.message}"
    return response_body, changed_caption


async def _resolve_chat_edit_targets(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    storage: ArtifactStorage,
    body: str,
    can_confirm: bool,
    can_intend_change: bool,
    review_section_kind: str | None,
    review_artifact_id: UUID | None,
    review_intent: str | None,
    change_selection: object,
    artifact_ids: Sequence[UUID],
    discussion_stage: str,
    deliverables: dict[str, UUID],
    requirement_titles: dict[str, str],
) -> tuple[object, object, object, UUID | None]:
    """Validate optional ER-field, diagram, or requirement rename targets."""
    rename = None
    caption_edit = None
    field_edit = (
        er_field_rename(body, review_section_kind)
        if can_confirm and can_intend_change
        else None
    )
    if (
        field_edit
        and review_artifact_id
        and review_artifact_id != deliverables.get("entity_relationship_design")
    ):
        raise ConflictError("Open the latest ER diagram before renaming a field.")
    flow_id = deliverables.get("data_flow_design")
    if (
        can_intend_change
        and not field_edit
        and not review_intent
        and not change_selection
        and not artifact_ids
        and discussion_stage != "context"
    ):
        rename, caption_edit = await _display_rename(
            session,
            principal,
            system_id,
            storage,
            body,
            {} if review_section_kind == "data_flow_design" else requirement_titles,
            flow_id,
        )
    return field_edit, rename, caption_edit, flow_id


async def _local_chat_output(
    session: AsyncSession,
    storage: ArtifactStorage,
    system_id: UUID,
    system_version_id: UUID,
    compare: tuple[str, str] | None,
    human_turn_body: str,
    task_id: str | None,
    plan_id: UUID | None,
    field_edit: object,
    rename: object,
    caption_edit: object,
    local_model: str | None,
) -> GroundedChatOutput | None:
    """Resolve deterministic chat turns locally without calling the model provider."""
    if compare is not None:
        response_body = await compare_saved(
            session,
            storage,
            system_id,
            system_version_id,
            *compare,
            explain="why" in human_turn_body.casefold().split(),
        )
        return GroundedChatOutput(answer=response_body, evidence_basis="conversation")
    if task_id and plan_id:
        response_body = await locate_plan_task(
            session, storage, system_id, system_version_id, plan_id, task_id
        )
        return GroundedChatOutput(answer=response_body, evidence_basis="conversation")
    if field_edit:
        return GroundedChatOutput(
            answer="Rename an ER field.", evidence_basis="formal_records"
        )
    if rename or caption_edit:
        return GroundedChatOutput(
            answer="Rename diagram label." if caption_edit else "Rename requirement.",
            evidence_basis="formal_records",
        )
    if local_model == "local-review-answer":
        return GroundedChatOutput(answer="Answer saved.", evidence_basis="conversation")
    return None


def _select_local_chat_model(
    field_edit: object,
    caption_edit: object,
    rename: object,
    compare: object,
    task_id: str | None,
    explicit_save: bool,
    assess_answer: bool,
    review_body: str,
) -> str | None:
    """Return the local deterministic handler model name when no LLM call is needed."""
    if field_edit:
        return "local-er-field-rename"
    if caption_edit:
        return "local-diagram-rename"
    if rename:
        return "local-requirement-rename"
    if compare is not None:
        return "local-artifact-comparison"
    if task_id:
        return "local-plan-task"
    if explicit_save and not assess_answer and not review_revision_target(review_body):
        return "local-review-answer"
    return None


def _prior_review_body(
    history: Sequence[Message],
    human_turn: Message,
    review_turn: bool,
    project_wide: bool,
    review_section_kind: str | None,
    review_body: str,
) -> tuple[str, str, str, bool]:
    """Carry forward the prior review context when the user continues that turn."""
    prior_user, prior_reply = "", ""
    if len(history) < 3:
        return prior_user, prior_reply, review_body, False
    origin, previous = history[-3:-1]
    if not (
        origin.sender_type == MessageSenderType.USER
        and previous.sender_type == MessageSenderType.AGENT
        and previous.reply_to_message_id == origin.id
        and origin.sender_id == human_turn.sender_id
    ):
        return prior_user, prior_reply, review_body, False
    prior_user, prior_reply = origin.body, previous.body
    if (
        review_turn
        or previous.change_followup
        or not is_attached_review_turn(prior_user)
    ):
        return prior_user, prior_reply, review_body, bool(previous.change_followup)
    context, sep, _ = discussion_body(prior_user).partition(DISCUSSION_SEPARATOR)
    header = REVIEW_HEADER.match(context)
    same_section = (
        not project_wide
        or not review_section_kind
        or (
            header is not None
            and header["artifact"]
            in {
                REVIEW_TITLES.get(review_section_kind),
                "Requirements"
                if review_section_kind == "requirement_baseline"
                else None,
            }
        )
    )
    if sep and same_section and not origin.review_answer_saved:
        review_body = context + sep + human_turn.body
    return prior_user, prior_reply, review_body, bool(previous.change_followup)


class ContextChatService:
    """Generate advisory chat responses grounded in current Context evidence."""

    @staticmethod
    async def respond(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request_message_id: UUID,
        request: ContextResponseGenerateRequest,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        progress: ProgressReporter | None = None,
        stream_answer: Callable[[str], None] | None = None,
        review_intent: Literal["answer", "suggest"] | None = None,
        review_artifact_id: UUID | None = None,
        review_section_kind: str | None = None,
    ) -> MessageResponse:
        """Generate and save a response to the latest unanswered human comment."""
        scope = await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            conversation_id=conversation_id,
        )
        conversation = scope.conversation
        assert conversation is not None
        ContextChatService._require_open_context(
            scope.system.current_stage,
            scope.system.working_version_id,
            conversation,
        )
        project_wide = is_project_wide_conversation(conversation.view_key)
        discussion_stage = (
            deliverable_stage(review_section_kind)
            if review_section_kind and project_wide
            else conversation.stage_key
        )
        grounding = await ContextChatService._load_grounding(
            session,
            conversation,
            scope.system.current_stage,
            discussion_stage,
        )
        human_turn = ContextChatService._latest_unanswered_human_comment(
            grounding.latest_message
        )
        if human_turn.id != request_message_id:
            raise ConflictError(
                "Context chat inputs changed before generation. Please try again."
            )
        change_selection = human_turn.revision_scope
        if change_selection and str(
            dict(grounding.deliverables).get(review_section_kind)
        ) != change_selection.get("artifact_id"):
            raise ConflictError(
                "Open the current version before requesting this change."
            )
        (
            review_turn,
            review_body,
            replies,
            review_evidence,
            bound_kind,
        ) = await _bound_chat_review(
            session,
            storage,
            system_id,
            conversation,
            human_turn,
            grounding,
            review_intent,
            review_section_kind,
            review_artifact_id,
        )
        explicit_save = review_intent == "answer"
        assess_answer = bool(
            explicit_save
            and bound_kind
            and all(allows_review_revision(discussion_body(item)) for item in replies)
        )
        prior_user, prior_reply, review_body, previous_change_followup = (
            _prior_review_body(
                grounding.history,
                human_turn,
                review_turn,
                project_wide,
                review_section_kind,
                review_body,
            )
        )
        compare = (
            comparison_request(
                human_turn.body,
                discussion_stage,
                section=project_conversation_section(conversation.view_key)
                or review_section_kind,
            )
            if is_project_conversation(conversation.view_key) and not review_turn
            else None
        )
        plan_id = dict(grounding.deliverables).get("implementation_plan")
        task_id = (
            task_lookup(human_turn.body)
            if plan_id
            and not (
                review_turn or review_intent or change_selection or request.artifact_ids
            )
            and compare is None
            and (review_section_kind or discussion_stage)
            in {"implementation_plan", "planning"}
            else None
        )
        if task_id and review_artifact_id and review_artifact_id != plan_id:
            raise ConflictError(
                "Open the latest Implementation plan to check this task."
            )
        question_scope = (
            review_artifact_id
            if review_artifact_id
            and is_project_conversation(conversation.view_key)
            and not review_intent
            and not review_turn
            and compare is None
            and dict(grounding.deliverables).get(
                project_conversation_section(conversation.view_key)
                or review_section_kind
            )
            == review_artifact_id
            else None
        )
        candidates: dict[int, ReviewQuestion] = {}
        can_intend_change = (
            compare is None and not review_turn and may_request_change(human_turn.body)
        )
        can_confirm = (
            is_project_conversation(conversation.view_key)
            and not review_body
            and not review_intent
            and not change_selection
            and not request.artifact_ids
            and compare is None
        )
        field_edit, rename, caption_edit, flow_id = await _resolve_chat_edit_targets(
            session,
            principal,
            system_id,
            storage,
            human_turn.body,
            can_confirm,
            can_intend_change,
            review_section_kind,
            review_artifact_id,
            review_intent,
            change_selection,
            request.artifact_ids,
            discussion_stage,
            dict(grounding.deliverables),
            grounding.requirement_titles,
        )
        local_model = _select_local_chat_model(
            field_edit,
            caption_edit,
            rename,
            compare,
            task_id,
            explicit_save,
            assess_answer,
            review_body or "",
        )
        started = perf_counter()
        prepared_sources = None
        source_builder = SourceContextBuilder()
        source_context = await source_builder.build(
            session,
            principal,
            system_id,
            conversation.system_version_id,
            storage,
            request.artifact_ids,
            large_corpus=True,
            defer_content=True,
            progress=progress,
            progress_stage="context_chat",
        )

        # An exact field edit depends on the signed data design, not the changing
        # project status summary used to answer open-ended questions.
        def inputs(chat: _ChatGrounding) -> tuple[_GroundingRecord, ...]:
            """Exclude mutable project status when hashing an exact field rename."""
            if not field_edit:
                return chat.records
            return replace(chat, project_record=None).records

        input_hash = InputFingerprint.build(source_context, inputs(grounding))
        prompt_version = gemini_config.GEMINI_CONTEXT_CHAT_PROMPT_VERSION
        if assess_answer:
            prompt_version += "-decision-v3"
        elif review_intent == "suggest":
            prompt_version += "-suggest-v3"
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=conversation.system_version_id,
            run_type=_RUN_TYPE,
            agent_key=_AGENT_KEY,
            step_key=f"{_STEP_KEY}.decision.{bound_kind}"
            if assess_answer
            else _STEP_KEY,
            input_hash=input_hash,
            source_selection_text=ExecutionService.encode_source_selection(
                request.artifact_ids
            ),
            thread_id=str(conversation_id),
            model_name=local_model or gemini_config.GEMINI_MODEL,
            prompt_version=f"{local_model}-v1" if local_model else prompt_version,
            correlation_id=correlation_id,
        )
        try:
            local_output = await _local_chat_output(
                session,
                storage,
                system_id,
                conversation.system_version_id,
                compare,
                human_turn.body,
                task_id,
                plan_id,
                field_edit,
                rename,
                caption_edit,
                local_model,
            )
            if local_output is not None:
                output = local_output
                response_body = output.answer
            else:
                indexed_chat = await _indexed_chat_enabled(
                    session, system_id, conversation.system_version_id
                )
                prepared_sources = await LargeSourceEvidence.prepare(
                    source_context,
                    provider,
                    storage,
                    purpose="context_chat",
                    focus=human_turn.body,
                    narrow_api=indexed_chat,
                    progress=progress,
                    progress_stage="context_chat",
                    session=session,
                )
                if review_evidence:
                    prepared_sources = replace(
                        prepared_sources,
                        sources=tuple(
                            review_evidence.focus(source)
                            for source in prepared_sources.sources
                        ),
                    )
                if grounding.deliverables:
                    query = review_body or human_turn.body
                    limit = gemini_config.GEMINI_MAX_PREPARED_SOURCE_BYTES
                    deliverables, questions = await _lifecycle_sources(
                        session,
                        storage,
                        system_id,
                        conversation.system_version_id,
                        grounding.deliverables,
                        query=query,
                        budget=limit,
                        uploads=prepared_sources.sources,
                        section=project_conversation_section(conversation.view_key)
                        or review_section_kind,
                        review_artifact_id=question_scope,
                        review_evidence=review_evidence,
                        requirement_titles=grounding.requirement_titles,
                        indexed_chat=indexed_chat,
                    )
                    if questions and question_scope:
                        saved = await list_review_answers(
                            session, principal, system_id, question_scope
                        )
                        remaining = 12_000
                        for ref, question in enumerate(questions, 1):
                            size = len(question.text.encode("utf-8")) + 60
                            if size <= remaining and not has_recorded_answer(
                                question, saved
                            ):
                                candidates[ref] = question
                                remaining -= size
                    prepared_sources = replace(
                        prepared_sources,
                        sources=_fit_chat_sources(
                            prepared_sources.sources, deliverables, query, limit
                        ),
                    )
                provider_request = ContextChatService._provider_request(
                    prepared_sources, grounding
                )
                provider_request = _review_request(
                    provider_request,
                    prompt_version,
                    review_intent,
                    explicit_save,
                    assess_answer,
                    replies,
                    candidates,
                )
                generate_stream = getattr(provider, "generate_stream", None)
                if (
                    stream_answer is not None
                    and generate_stream is not None
                    and not can_intend_change
                    and not (can_confirm and prior_reply and previous_change_followup)
                    and not review_body
                    and not candidates
                ):
                    result = await generate_stream(provider_request, stream_answer)
                else:
                    try:
                        result = await provider.generate(provider_request)
                    except ProviderUnavailableError:
                        if not assess_answer:
                            raise
                        local_model = "local-review-answer"
                if local_model == "local-review-answer":
                    output = GroundedChatOutput(
                        answer=_MISSING_EVIDENCE_MESSAGE, evidence_basis="none"
                    )
                    response_body = output.answer
                else:
                    output = ContextChatService._chat_output(
                        result, replies[0] if review_intent == "suggest" else None
                    )
                    response_body = ContextChatService._response_body(
                        output,
                        prepared_sources,
                        grounding,
                    )
                if len(response_body) > MAX_MESSAGE_BODY_LENGTH:
                    raise ProviderUnavailableError("provider_invalid_response")
        except BaseException as exc:
            error_code = (
                exc.error_code
                if isinstance(exc, ProviderUnavailableError)
                else "provider_unavailable"
            )
            await ExecutionService.fail(
                session,
                handle,
                error_code=error_code,
                result_summary="Context chat response failed.",
            )
            if isinstance(exc, asyncio.CancelledError):
                raise
            if isinstance(exc, ProviderUnavailableError):
                raise
            if isinstance(exc, Exception):
                raise ProviderUnavailableError("provider_unavailable") from None
            raise

        try:
            await SystemVersionLockService.lock_exact(
                session,
                system_id,
                conversation.system_version_id,
            )
            locked_scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                conversation_id=conversation_id,
                for_update=True,
            )
            locked_conversation = locked_scope.conversation
            assert locked_conversation is not None
            ContextChatService._require_open_context(
                locked_scope.system.current_stage,
                locked_scope.system.working_version_id,
                locked_conversation,
            )
            current_source_state = await source_builder.load_fingerprint_state(
                session,
                system_id,
                conversation.system_version_id,
                request.artifact_ids,
            )
            current_grounding = await ContextChatService._load_grounding(
                session,
                locked_conversation,
                locked_scope.system.current_stage,
                discussion_stage,
            )
            current_hash = InputFingerprint.build_from_state(
                conversation.system_version_id,
                current_source_state.state_hash,
                current_source_state.selected_artifact_ids,
                inputs(current_grounding),
            )
            if current_hash != input_hash:
                raise ConflictError(
                    "Context chat inputs changed during generation. Please try again."
                )
            current_human_turn = ContextChatService._latest_unanswered_human_comment(
                current_grounding.latest_message
            )
            if current_human_turn.id != human_turn.id:
                raise ConflictError(
                    "Context chat inputs changed during generation. Please try again."
                )

            proposal = None
            deliverables = dict(current_grounding.deliverables)
            if field_edit:
                before = dict(grounding.deliverables)
                if any(
                    before.get(kind) != deliverables.get(kind)
                    for kind in (
                        "context_package",
                        "requirement_baseline",
                        "data_source_catalog",
                        "data_mapping_feasibility",
                        "data_flow_design",
                        "entity_relationship_design",
                    )
                ):
                    raise ConflictError(
                        "Data Design changed. Open the latest ER diagram."
                    )
            if (
                change_selection
                and str(deliverables.get(review_section_kind))
                != change_selection["artifact_id"]
            ):
                raise ConflictError(
                    "Open the current version before requesting this change."
                )
            if bound_kind and deliverables.get(bound_kind) != review_artifact_id:
                raise ConflictError("Open the latest version of this review question.")
            answer_saved = False
            saved_notice = "Answers saved." if len(replies) > 1 else "Answer saved."
            grounded_answer = response_body not in (
                _MISSING_EVIDENCE_MESSAGE,
                _OFF_TOPIC_MESSAGE,
            )
            if not review_turn and question_scope and output.review_answer:
                ref = output.review_answer.question_ref
                if ref is not None:
                    review_turn = True
                    review_body = None
                question = candidates.get(ref) if ref is not None else None
                if question and not human_turn.body.strip().endswith("?"):
                    saved = await list_review_answers(
                        session, principal, system_id, question_scope
                    )
                    if not has_recorded_answer(question, saved):
                        review_body = question.bind(current_human_turn.body)
                    else:
                        response_body = (
                            "That review question already has a saved answer."
                        )
            if explicit_save:
                current_human_turn.review_answer_body = (
                    replies[0]
                    if len(replies) == 1
                    else REVIEW_BATCH + json.dumps(replies, ensure_ascii=False)
                )
                answer_saved = True
                response_body = saved_notice
                if not grounded_answer:
                    response_body += (
                        " I couldn’t verify whether an artifact needs updating."
                    )

            elif (
                not review_intent
                and review_body
                and grounded_answer
                and output.review_answer
            ):
                review_turn = True
                answer = confirmed_answer(
                    review_body, output.review_answer, prior_user, prior_reply
                )
                if answer:
                    answer_saved = True
                    current_human_turn.review_answer_body = answer
                    response_body = "Answer saved."
                    if output.review_answer.source == "recommendation":
                        recorded = answer.partition(RESPONSE_SEPARATOR)[2]
                        response_body = f"Answer saved. {recorded}"
                else:
                    response_body = (
                        "Which answer should I record for the selected question?"
                    )
            if assess_answer and grounded_answer:
                output, response_body = _answer_effect(
                    output, bound_kind, replies, saved_notice
                )
            attached_revision = (
                review_revision_target(
                    discussion_body(replies[0]) if replies else review_body
                )
                if answer_saved and review_body and (len(replies) <= 1 or assess_answer)
                else None
            )
            sync_requested = bool(
                (attached_revision is not None or assess_answer)
                and output.change_intent == "apply"
                and output.requirement_change
                and output.requirement_change.requirement_id != "NEW"
            )
            if (
                output.requirement_change
                and grounded_answer
                and (not review_turn or sync_requested)
            ):
                proposal = await _requirement_proposal(
                    session, output, current_grounding
                )
                if (
                    sync_requested
                    and attached_revision is not None
                    and (
                        proposal is None or str(proposal.revision) != attached_revision
                    )
                ):
                    proposal = None
                    response_body = (
                        f"{saved_notice} No revision started because the requirement "
                        "could not be matched to that version. "
                        "To update it, open the latest Business requirements."
                    )

            change_run_id = None
            stage_change = _stage_proposal(
                output,
                deliverables,
                grounded_answer,
                review_turn,
                assess_answer,
                bound_kind,
            )
            context_change = (
                discussion_stage == "context"
                and is_project_conversation(locked_conversation.view_key)
                and not review_turn
            )
            if context_change and proposal is not None:
                # Context changes must go through Context approval before requirements.
                target = deliverables.get("context_package")
                stage_change = (
                    StageChangeProposal(
                        artifact_id=target,
                        kind="context_package",
                        change=proposal.change,
                    )
                    if target is not None and stage_change is None
                    else stage_change
                )
                proposal = None
            if output.change_blocked:
                proposal = None
                stage_change = None
            if (
                context_change
                and can_intend_change
                and output.change_intent == "apply"
                and stage_change
                and stage_change.kind == "context_package"
                and (requested := context_request_text(current_human_turn.body))
            ):
                stage_change = stage_change.model_copy(update={"change": requested})
            proposal = bind_proposal_selection(proposal, change_selection)
            stage_change = bind_proposal_selection(stage_change, change_selection)
            should_apply = (
                grounded_answer
                and (
                    (can_intend_change and not review_turn)
                    or sync_requested
                    or (assess_answer and stage_change is not None)
                )
                and output.change_intent == "apply"
                and not context_change
            )
            retry_run = None
            if output.change_intent == "confirm_previous":
                proposal = stage_change = None
                if (
                    not can_confirm
                    or review_turn
                    or not grounded_answer
                    or output.change_blocked
                    or output.review_answer
                    or output.requirement_change
                    or output.stage_change
                ):
                    previous, status_reply = None, None
                else:
                    previous, retry_run, status_reply = await previous_proposal(
                        session, current_human_turn, principal
                    )
                if status_reply:
                    response_body = status_reply
                elif previous:
                    if previous.requirement_change and not context_change:
                        proposal = RequirementChangeProposal.model_validate(
                            previous.requirement_change
                        )
                    if previous.stage_change:
                        stage_change = StageChangeProposal.model_validate(
                            previous.stage_change
                        )
                should_apply = bool(proposal or stage_change)
                if not should_apply and not status_reply:
                    response_body = "Which change should I make? Name the item to edit."
            # The conversation section supplies context. The proposed artifact
            # owns the review, including when a user confirms an earlier proposal.
            if (
                stage_change
                and should_apply
                and not assess_answer
                and stage_change.kind == "entity_relationship_design"
                and stage_change.pk_rename_target
                and field_edit is None
                and can_confirm
                and can_intend_change
            ):
                field_edit = ("__bulk_pk__", stage_change.pk_rename_target)
                stage_change = None
                should_apply = False
            if (
                stage_change
                and not assess_answer
                and stage_change.kind
                in {
                    "data_flow_design",
                    "entity_relationship_design",
                    "architecture_design",
                }
                and stage_change.artifact_id in current_grounding.approved_revisions
            ):
                title = REVIEW_TITLES[stage_change.kind]
                revision = current_grounding.approved_revisions[
                    stage_change.artifact_id
                ]
                reopen_in_place = (
                    should_apply
                    and is_project_conversation(locked_conversation.view_key)
                    and review_section_kind == stage_change.kind
                )
                if reopen_in_place and stage_change.kind in {
                    "entity_relationship_design",
                    "data_flow_design",
                }:
                    from core.v1.services.agents.jobs.service import AgentRunService
                    from core.v1.services.lifecycle.reopening import (
                        reopen_artifact_for_qa,
                    )
                    from model.api.v1.data_design import (
                        DataDesignStep,
                        ReviseDataDesignAction,
                    )

                    target_step = (
                        DataDesignStep.FLOW
                        if stage_change.kind == "data_flow_design"
                        else DataDesignStep.MAPPING
                        if stage_change.requires_mapping_refresh
                        else DataDesignStep.MODEL
                    )
                    try:
                        change_correlation = uuid4()
                        async with session.begin_nested():
                            reopened = await reopen_artifact_for_qa(
                                session,
                                principal,
                                system_id,
                                stage_change.artifact_id,
                                stage_change.change,
                                change_correlation,
                                artifact_kind=stage_change.kind,
                                step_override=(
                                    "mapping"
                                    if target_step is DataDesignStep.MAPPING
                                    else None
                                ),
                                commit=False,
                            )
                            await session.flush()
                            run = await AgentRunService.submit(
                                session,
                                principal,
                                system_id,
                                ReviseDataDesignAction(
                                    action="revise_data_design",
                                    step=target_step,
                                    conversation_id=UUID(reopened["conversation_id"]),
                                ),
                                change_correlation,
                                idempotency_key=f"chat-change-{current_human_turn.id}",
                                commit=False,
                            )
                        change_run_id = run.id
                        step_label = (
                            "a revised Field mapping (followed by Data flow and ER)"
                            if target_step is DataDesignStep.MAPPING
                            else "a revised Data flow diagram"
                            if target_step is DataDesignStep.FLOW
                            else "a revised ER diagram"
                        )
                        response_body = (
                            f"I reopened {title} Version {revision} and started "
                            f"preparing {step_label} for your review."
                        )
                    except DomainError as error:
                        response_body = error.message
                elif reopen_in_place and stage_change.kind == "architecture_design":
                    from core.v1.services.lifecycle.reopening import (
                        reopen_artifact_for_qa,
                    )

                    try:
                        change_correlation = uuid4()
                        async with session.begin_nested():
                            await reopen_artifact_for_qa(
                                session,
                                principal,
                                system_id,
                                stage_change.artifact_id,
                                stage_change.change,
                                change_correlation,
                                artifact_kind="architecture_design",
                                commit=False,
                            )
                        response_body = (
                            f"I reopened {title} Version {revision} for your changes. "
                            "Submit the revision from Architecture review."
                        )
                    except DomainError as error:
                        response_body = error.message
                else:
                    response_body = (
                        f"{title} Version {revision} is already approved. "
                        "I left the diagram unchanged."
                    )
                stage_change = None
                should_apply = False
            elif not explicit_save and not should_apply and (proposal or stage_change):
                proposed = proposal or stage_change
                reply_text = (
                    f"Proposed Context revision: {proposed.change}"
                    "\nReply “apply” or “do it” to draft this version for review."
                    if context_change and stage_change is not None
                    else f"Proposed change: {proposed.change}"
                )
                response_body = ContextChatService._response_body(
                    output.model_copy(update={"answer": reply_text}),
                    prepared_sources,
                    grounding,
                )
            changed_caption = None
            if field_edit:
                from core.v1.services.data_design.field_rename import (
                    queue_bulk_pk_rename,
                    queue_field_rename,
                )

                model_id = deliverables.get("entity_relationship_design")
                if not model_id:
                    response_body = "Create an ER diagram before renaming a field."
                else:
                    try:
                        async with session.begin_nested():
                            if field_edit[0] == "__bulk_pk__":
                                result = await queue_bulk_pk_rename(
                                    session,
                                    principal,
                                    locked_scope,
                                    storage,
                                    current_human_turn,
                                    model_id,
                                    field_edit[1],
                                )
                                if result is None:
                                    reopened_pk = None
                                else:
                                    change_run_id, description = result
                                    reopened_pk = True
                            else:
                                change_run_id, description = await queue_field_rename(
                                    session,
                                    principal,
                                    locked_scope,
                                    storage,
                                    current_human_turn,
                                    model_id,
                                    field_edit,
                                )
                                reopened_pk = True
                        if reopened_pk:
                            response_body = (
                                f"{description} I’ll draft a new Field mapping. "
                                "Approve Field mapping and then Data flow to generate "
                                "the revised ER diagram."
                            )
                        else:
                            from core.v1.services.agents.jobs.service import (
                                AgentRunService,
                            )
                            from core.v1.services.lifecycle.reopening import (
                                reopen_artifact_for_qa,
                            )
                            from model.api.v1.data_design import (
                                DataDesignStep,
                                ReviseDataDesignAction,
                            )

                            change_correlation = uuid4()
                            async with session.begin_nested():
                                reopened = await reopen_artifact_for_qa(
                                    session,
                                    principal,
                                    system_id,
                                    model_id,
                                    current_human_turn.body,
                                    change_correlation,
                                    artifact_kind="entity_relationship_design",
                                    commit=False,
                                )
                                await session.flush()
                                run = await AgentRunService.submit(
                                    session,
                                    principal,
                                    system_id,
                                    ReviseDataDesignAction(
                                        action="revise_data_design",
                                        step=DataDesignStep.MODEL,
                                        conversation_id=UUID(
                                            reopened["conversation_id"]
                                        ),
                                    ),
                                    change_correlation,
                                    idempotency_key=(
                                        f"chat-change-{current_human_turn.id}"
                                    ),
                                    commit=False,
                                )
                            change_run_id = run.id
                            revision = current_grounding.approved_revisions.get(
                                model_id, 1
                            )
                            response_body = (
                                f"I reopened ER diagram Version {revision} and "
                                "started preparing a revised ER diagram for your "
                                "review."
                            )
                    except DomainError as error:
                        response_body = error.message
            if rename or caption_edit:
                response_body, changed_caption = await _apply_display_edit(
                    session,
                    principal,
                    system_id,
                    storage,
                    correlation_id,
                    locked_scope,
                    deliverables,
                    rename,
                    flow_id,
                    caption_edit,
                )
            if (
                is_project_conversation(locked_conversation.view_key)
                and should_apply
                and (proposal is not None or stage_change is not None)
                and not (proposal is not None and stage_change is not None)
            ):
                try:
                    async with session.begin_nested():
                        change_run_id = await queue_chat_change(
                            session,
                            principal,
                            system_id,
                            locked_scope,
                            current_human_turn,
                            deliverables,
                            proposal,
                            stage_change,
                            correlation_id,
                            retry_run=retry_run,
                            record_approved_followup=assess_answer
                            or bool(stage_change and stage_change.target_id),
                        )
                    response_body = _change_notice(
                        proposal, stage_change, change_run_id
                    )
                    if assess_answer:
                        response_body += await record_related_changes(
                            session,
                            principal,
                            system_id,
                            conversation.system_version_id,
                            current_human_turn,
                            deliverables,
                            prepared_sources.sources,
                            proposal or stage_change,
                            output,
                            correlation_id,
                        )
                    if (
                        change_run_id is None
                        and stage_change
                        and stage_change.target_id
                    ):
                        # A saved follow-up is complete. A later confirmation
                        # must never save another copy of the same change.
                        stage_change = None
                except DomainError as error:
                    response_body = f"I couldn’t start the change. {error.message}"
                    proposal = stage_change = None
                if answer_saved:
                    response_body = f"{saved_notice} {response_body}"

            message = Message(
                id=uuid4(),
                conversation_id=conversation_id,
                sender_id=None,
                reply_to_message_id=human_turn.id,
                generated_by_execution_id=handle.id,
                sender_type=MessageSenderType.AGENT,
                sequence_no=human_turn.sequence_no + 1,
                body=response_body,
                message_kind=MessageKind.AGENT_RESPONSE,
                change_run_id=change_run_id,
                requirement_change=proposal.model_dump(mode="json")
                if proposal
                else None,
                stage_change=stage_change.model_dump(mode="json")
                if stage_change
                else None,
            )
            session.add(message)
            if local_model:
                result = AIResult(
                    output=output,
                    provider="aiae",
                    model=local_model,
                    input_token_count=0,
                    output_token_count=0,
                    latency_ms=int((perf_counter() - started) * 1000),
                    response_hash=sha256(response_body.encode()).hexdigest(),
                )
            await ExecutionService.complete(
                session,
                handle,
                result,
                checkpoint_id=message.id,
                result_summary=(
                    f"Context chat response created; "
                    f"{len(source_context.sources_used)} sources used; "
                    f"{len(source_context.sources_skipped)} sources skipped."
                ),
            )
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=EVENT_CONVERSATION_MESSAGE_CREATED,
                    subject_type="message",
                    subject_id=message.id,
                    correlation_id=correlation_id,
                )
            )
            await session.flush()
            response = MessageResponse.model_validate(message).model_copy(
                update={
                    "artifact_ids": [],
                    "updated_display_artifact_id": changed_caption,
                }
            )
            await ExecutionService.commit_result(session, handle, message.id)
            return response
        except ConflictError:
            await ExecutionService.fail(
                session,
                handle,
                error_code="stale_input",
                result_summary=(
                    "Context chat response rejected because inputs changed."
                ),
            )
            raise
        except BaseException:
            await ExecutionService.fail(
                session,
                handle,
                error_code="persistence_failed",
                result_summary="Context chat response could not be saved.",
            )
            raise

    @staticmethod
    async def _load_grounding(
        session: AsyncSession,
        conversation: Conversation,
        current_stage: str,
        discussion_stage: str,
    ) -> _ChatGrounding:
        """Load the conversation and the project status available to advisory chat."""
        conversation_id = conversation.id
        project_record = None
        clarification_record = None
        deliverables = ()
        approved_revisions = {}
        requirement_titles = {}
        if is_project_conversation(conversation.view_key):
            summary = await load_lifecycle_summary(
                session,
                conversation.system_id,
                conversation.system_version_id,
                current_stage,
            )
            clarification_record = await _project_clarifications(
                session, conversation.system_id, conversation.system_version_id
            )
            deliverables = tuple(
                (kind, artifact["artifact_id"])
                for kind, artifact in summary["artifacts"].items()
            )
            approved_revisions = {
                artifact["artifact_id"]: artifact["revision"]
                for artifact in summary["artifacts"].values()
                if artifact["approvals"]
                and all(item["status"] == "approved" for item in artifact["approvals"])
                and not artifact.get("review_incomplete")
                and not artifact.get("review_findings")
            }
            requirement_titles = (
                summary["artifacts"]
                .get("requirement_baseline", {})
                .get("requirement_titles", {})
            )
            project_record = _GroundingRecord(
                id=conversation.system_id,
                sequence_no=0,
                body=(
                    f"Stage being discussed: {discussion_stage}\n"
                    f"{_project_facts(summary)}"
                ),
                sender_type=MessageSenderType.SYSTEM,
            )
        latest_message = await session.scalar(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sequence_no.desc(), Message.id.desc())
            .limit(1)
        )
        history_messages = list(
            (
                await session.scalars(
                    select(Message)
                    .where(
                        Message.conversation_id == conversation_id,
                        Message.message_kind.not_in(
                            (
                                MessageKind.CLARIFICATION_ANSWER,
                                MessageKind.UNDERSTANDING,
                            )
                        ),
                    )
                    .order_by(Message.sequence_no.desc(), Message.id.desc())
                    .limit(gemini_config.GEMINI_HISTORY_MESSAGE_LIMIT)
                )
            ).all()
        )
        history_messages.reverse()
        recall = ()
        if len(history_messages) == gemini_config.GEMINI_HISTORY_MESSAGE_LIMIT:
            # Restrict historical recall to human comments in this exact thread.
            # No superseded clarification answers or assistant claims are eligible.
            patterns = [
                pattern.replace(r"\b", r"\y") for pattern in CATEGORIES.values()
            ]
            topics = [re.escape(t) for t in terms(history_messages[-1].body)]
            patterns.extend(topics)
            ordering = [Message.sequence_no.desc()]
            if topics:
                ordering.insert(0, Message.body.bool_op("~*")("|".join(topics)).desc())
            older = await session.scalars(
                select(Message)
                .where(
                    Message.conversation_id == conversation_id,
                    Message.sequence_no < history_messages[0].sequence_no,
                    Message.message_kind == MessageKind.COMMENT,
                    Message.sender_type == MessageSenderType.USER,
                    Message.body.op("~*")("|".join(patterns)),
                )
                .order_by(*ordering)
                .limit(32)
            )
            recall = tuple(ContextChatService._history_record(m) for m in older)

        ranked_answers = (
            select(
                Message.id.label("answer_id"),
                func.row_number()
                .over(
                    partition_by=Message.reply_to_message_id,
                    order_by=(Message.sequence_no.desc(), Message.id.desc()),
                )
                .label("answer_rank"),
            )
            .where(
                Message.conversation_id == conversation_id,
                Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                Message.reply_to_message_id.is_not(None),
            )
            .subquery()
        )
        question = aliased(Message)
        answer_rows = (
            await session.execute(
                select(Message, question.body)
                .join(ranked_answers, ranked_answers.c.answer_id == Message.id)
                .join(question, question.id == Message.reply_to_message_id)
                .where(
                    ranked_answers.c.answer_rank == 1,
                    question.conversation_id == conversation_id,
                    question.message_kind == MessageKind.CLARIFICATION_QUESTION,
                )
                .order_by(Message.sequence_no, Message.id)
            )
        ).all()
        understanding = await session.scalar(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.message_kind == MessageKind.UNDERSTANDING,
            )
            .order_by(Message.sequence_no.desc(), Message.id.desc())
            .limit(1)
        )
        return _ChatGrounding(
            latest_message=latest_message,
            recall=recall,
            project_record=project_record,
            clarification_record=clarification_record,
            deliverables=deliverables,
            approved_revisions=approved_revisions,
            requirement_titles=requirement_titles,
            history=tuple(
                ContextChatService._history_record(message)
                for message in history_messages
            ),
            formal_answers=tuple(
                ContextChatService._formal_answer_record(answer, question_body)
                for answer, question_body in answer_rows
            ),
            current_understanding=(
                ContextChatService._understanding_record(understanding)
                if understanding is not None
                else None
            ),
        )

    @staticmethod
    def _latest_unanswered_human_comment(message: Message | None) -> Message:
        """Require the latest message to be an unanswered human comment."""
        if message is None:
            raise ConflictError("AIAE needs a new human comment before responding.")
        if (
            MessageSenderType(message.sender_type) is not MessageSenderType.USER
            or MessageKind(message.message_kind) is not MessageKind.COMMENT
        ):
            raise ConflictError("AIAE needs a new human comment before responding.")
        return message

    @staticmethod
    def _provider_request(
        source_context: SourceContext,
        grounding: _ChatGrounding,
    ) -> AIRequest:
        """Build a bounded provider request from sources and grounding records."""
        messages = tuple(
            AIMessage(
                role=(
                    "assistant"
                    if MessageSenderType(message.sender_type) is MessageSenderType.AGENT
                    else "user"
                ),
                text=message.body,
            )
            for message in grounding.provider_records(
                gemini_config.GEMINI_MAX_GROUNDING_BYTES
            )
        )
        require_message_budget(messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
        instruction = load_agent_prompt(AgentPromptName.CONTEXT_CHAT)
        if grounding.project_record is not None:
            instruction += "\n\n" + render_prompt(
                "context/context_chat_service_messages",
                "answer_project_questions_at_any_lifecycle_stage",
            )
            messages = (
                AIMessage(role="user", text=grounding.project_record.body),
                *messages,
            )
        request = AIRequest(
            system_instruction=instruction,
            messages=messages,
            sources=source_context.sources,
            response_schema=GroundedChatOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CONTEXT_CHAT_PROMPT_VERSION,
            thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
        )

        return source_context_selection(request, source_context)

    @staticmethod
    def _chat_output(
        result: AIResult, attachment: str | None = None
    ) -> GroundedChatOutput:
        """Return valid structured chat output within the message size limit."""
        if attachment and isinstance(result.output, ReviewSuggestion):
            # Use the verified attachment, never a model-generated question label.
            context = attachment.partition(RESPONSE_SEPARATOR)[0]
            question = " ".join(REVIEW_HEADER.sub("", context).split())
            suggestion = result.output
            answer = " ".join(suggestion.proposed_answer.splitlines())
            reason = " ".join(suggestion.reason.splitlines())
            return GroundedChatOutput(
                evidence_basis=suggestion.evidence_basis,
                source_references=suggestion.source_references,
                answer=(
                    f"Question: {question}\nSuggested answer: {answer}\n\n"
                    f"Reason: {reason}"
                ),
            )
        if not isinstance(result.output, GroundedChatOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        if len(result.output.answer) > MAX_MESSAGE_BODY_LENGTH:
            raise ProviderUnavailableError("provider_invalid_response")
        return result.output

    @staticmethod
    def _response_body(
        output: GroundedChatOutput,
        source_context: SourceContext,
        grounding: _ChatGrounding,
    ) -> str:
        """Render conversational replies and require evidence for project claims."""
        body = output.answer.strip()
        if output.evidence_basis == "out_of_scope":
            return _OFF_TOPIC_MESSAGE
        if output.evidence_basis == "conversation":
            return (
                body
                if body and not output.source_references
                else _MISSING_EVIDENCE_MESSAGE
            )
        if output.evidence_basis == "none":
            return _MISSING_EVIDENCE_MESSAGE
        if output.evidence_basis == "formal_records" and not (
            grounding.has_formal_records
        ):
            return _MISSING_EVIDENCE_MESSAGE
        if output.evidence_basis == "documents" and not source_context.sources:
            return _MISSING_EVIDENCE_MESSAGE
        if output.evidence_basis == "mixed" and not (
            source_context.sources and grounding.has_formal_records
        ):
            return _MISSING_EVIDENCE_MESSAGE

        citations = ContextChatService._canonical_citations(
            output.source_references,
            source_context,
        )
        if output.evidence_basis in {"documents", "mixed"} and not citations:
            return _MISSING_EVIDENCE_MESSAGE
        missing_citations = [citation for citation in citations if citation not in body]
        if missing_citations:
            body = f"{body}\n\nSources: {' '.join(missing_citations)}"
        return body

    @staticmethod
    def _canonical_citations(
        references: list[str],
        source_context: SourceContext,
    ) -> list[str]:
        """Match provider references to selected sources and format citations."""
        matched: list[str] = []
        seen: set[UUID] = set()
        for reference in references:
            normalized = reference.strip().strip("[]").casefold()
            for source in source_context.sources:
                if isinstance(source, SavedQuerySource) and not source.locations:
                    continue
                canonical = f"{source.display_name} | {source.artifact_id}"
                accepted = {
                    source.display_name.casefold(),
                    str(source.artifact_id).casefold(),
                    canonical.casefold(),
                }
                if normalized in accepted and source.artifact_id not in seen:
                    matched.append(markdown_reference(canonical))
                    seen.add(source.artifact_id)
                    break
        return matched

    @staticmethod
    def _history_record(message: Message) -> _GroundingRecord:
        """Convert a conversation message into a grounding record."""
        return _GroundingRecord(
            id=message.id,
            sequence_no=message.sequence_no,
            body=message.body,
            sender_type=MessageSenderType(message.sender_type),
            sender_id=message.sender_id,
            reply_to_message_id=message.reply_to_message_id,
            review_answer_saved=bool(message.review_answer_body),
            change_followup=bool(
                message.requirement_change
                or message.stage_change
                or message.change_run_id
            ),
        )

    @staticmethod
    def _formal_answer_record(
        answer: Message,
        question_body: str,
    ) -> _GroundingRecord:
        """Combine a clarification question and answer into one grounding record."""
        return _GroundingRecord(
            id=answer.id,
            sequence_no=answer.sequence_no,
            body=(
                "Formal clarification answer\n"
                f"Question: {question_body}\n"
                f"Answer: {answer.body}"
            ),
            sender_type=MessageSenderType.USER,
        )

    @staticmethod
    def _understanding_record(message: Message) -> _GroundingRecord:
        """Label the latest Understanding as an assistant grounding record."""
        return _GroundingRecord(
            id=message.id,
            sequence_no=message.sequence_no,
            body=f"Current Understanding\n{message.body}",
            sender_type=MessageSenderType.AGENT,
        )

    @staticmethod
    def _require_open_context(
        current_stage: str,
        working_version_id: UUID | None,
        conversation: Conversation,
    ) -> None:
        """Keep project chat within the live version and formal chat within Context."""
        if is_project_conversation(conversation.view_key):
            if conversation.system_version_id != working_version_id:
                raise ConflictError(
                    "Start a conversation for the current project version."
                )
        elif (
            LifecycleStage(current_stage) is not LifecycleStage.CONTEXT
            or LifecycleStage(conversation.stage_key) is not LifecycleStage.CONTEXT
        ):
            raise ConflictError("Side chat is available only in Context.")
        if ConversationStatus(conversation.status) is not ConversationStatus.OPEN:
            raise ConflictError("Side chat requires an open conversation.")


def _answer_effect(
    output: GroundedChatOutput, kind: str, replies: list[str], notice: str
) -> tuple[GroundedChatOutput, str]:
    """Keep a verified decision and its owning edit in the same transaction."""
    if not isinstance(output, SavedAnswerAssessment):
        return output, notice
    if output.change_blocked or output.effect != "update":
        reason = {
            "already_reflected": "The saved work already covers this decision.",
            "deferred": "This decision is deferred. No revision started.",
        }.get(
            output.effect,
            "A scope conflict needs review before this change can be applied.",
        )
        return output.model_copy(update={"change_blocked": True}), f"{notice} {reason}"
    target = "data_mapping_feasibility" if kind == "data_source_catalog" else kind
    change = output.stage_change
    if output.requirement_change:
        if change or output.requirement_change.requirement_id == "NEW":
            return output.model_copy(
                update={"change_blocked": True}
            ), f"{notice} The affected requirement needs review."
    elif target == "requirement_baseline" or (change and change.kind != target):
        return output.model_copy(
            update={"change_blocked": True}
        ), f"{notice} The affected section needs review."
    elif not change:
        # A verified form submission is enough to request a narrow edit.
        # The full decisions travel separately in the version's evidence.
        text = "Apply the saved decisions and close the resolved questions."
        details = "\n".join(replies)
        if len(text) + len(details) < 1500:
            text += "\n" + details
        change = StageChangeOutput(kind=target, change=text)
    return output.model_copy(
        update={"change_intent": "apply", "stage_change": change}
    ), notice


def _stage_proposal(
    output: GroundedChatOutput,
    deliverables: dict[str, UUID],
    grounded: bool,
    review_turn: bool,
    assess_answer: bool,
    bound_kind: str | None,
) -> StageChangeProposal | None:
    """Bind a review amendment only to its verified artifact."""
    change = output.stage_change
    if not grounded or not change or change.kind not in deliverables:
        return None
    target = (
        "data_mapping_feasibility"
        if bound_kind == "data_source_catalog"
        else bound_kind
    )
    if review_turn and (not assess_answer or change.kind != target):
        return None
    return StageChangeProposal(
        artifact_id=deliverables[change.kind], **change.model_dump()
    )


def _change_notice(
    proposal: RequirementChangeProposal | None,
    stage_change: StageChangeProposal | None,
    run_id: UUID | None,
) -> str:
    """Describe the actual action taken for a saved decision."""
    if proposal:
        return (
            "I’ll add this requirement."
            if proposal.requirement_id == "NEW"
            else f"I’ll update {proposal.requirement_id}."
        )
    if run_id is None:
        return "I recorded the change request for the approved version."
    if stage_change.kind == "context_package":
        return "I’ll prepare the revised Context package."
    return "I’ll prepare the revised version."


async def _requirement_proposal(
    session: AsyncSession,
    output: GroundedChatOutput,
    grounding: _ChatGrounding,
) -> RequirementChangeProposal | None:
    """Bind a proposed addition or edit to the exact discussed baseline."""
    change = output.requirement_change
    artifact_id = dict(grounding.deliverables).get("requirement_baseline")
    if change is None or artifact_id is None or not change.change.strip():
        return None
    artifact = await session.get(Artifact, artifact_id)
    if artifact is None:
        return None
    title = "New requirement"
    if change.requirement_id != "NEW":
        title = await session.scalar(
            select(WorkItem.title).where(
                WorkItem.system_version_id == artifact.introduced_in_version_id,
                WorkItem.item_revision == artifact.artifact_revision,
                WorkItem.item_type == "requirement",
                WorkItem.item_key == change.requirement_id,
            )
        )
        if title is None:
            return None
    impact = await load_revision_impact(
        session, artifact.system_id, artifact.introduced_in_version_id, artifact_id
    )
    return RequirementChangeProposal(
        artifact_id=artifact.id,
        revision=artifact.artifact_revision,
        requirement_id=change.requirement_id,
        title=title,
        change=change.change.strip(),
        affected_kinds=[item["kind"] for item in impact],
    )


async def _project_clarifications(
    session: AsyncSession, system_id: UUID, version_id: UUID
) -> _GroundingRecord | None:
    """Read current questions, candidate answers and latest human answers together."""
    batch = latest_clarification_batch(system_id, version_id).subquery()
    answer = aliased(Message)
    latest_answer = (
        select(answer.body)
        .where(
            answer.conversation_id == Message.conversation_id,
            answer.reply_to_message_id == Message.id,
            answer.question_batch_id == Message.question_batch_id,
            answer.message_kind == MessageKind.CLARIFICATION_ANSWER,
        )
        .order_by(answer.sequence_no.desc(), answer.id.desc())
        .limit(1)
        .correlate(Message)
        .scalar_subquery()
    )
    rows = (
        await session.execute(
            select(Message, latest_answer)
            .join(
                batch,
                (Message.conversation_id == batch.c.conversation_id)
                & (Message.question_batch_id == batch.c.question_batch_id),
            )
            .where(Message.message_kind == MessageKind.CLARIFICATION_QUESTION)
            .order_by(Message.sequence_no, Message.id)
        )
    ).all()
    if not rows:
        return None
    lines = ["Current clarification questions"]
    for question, saved_answer in rows:
        lines.append(f"Question: {question.body}")
        if saved_answer is not None:
            lines.append(f"Saved answer: {saved_answer}")
        else:
            lines.append("Status: unanswered")
            if question.suggested_answers_text:
                lines.append(f"Suggested options: {question.suggested_answers_text}")
    return _GroundingRecord(
        id=rows[0][0].question_batch_id,
        sequence_no=0,
        body="\n".join(lines),
        sender_type=MessageSenderType.AGENT,
    )


def _project_facts(summary: dict) -> str:
    """Render status and eligible review roles from saved lifecycle data."""
    lines = [f"Current stage: {summary['current_stage']}"]
    if summary["clarification"] is not None:
        progress = summary["clarification"]
        lines.append(
            f"Required clarification answers: {progress['answered']} "
            + f"of {progress['required']}"
        )
    for kind in REVIEWED_KINDS:
        artifact = summary["artifacts"].get(kind)
        label = kind.replace("_", " ")
        waived = artifact and any(
            item.get("review_waived") for item in artifact["approvals"]
        )
        if waived:
            lines.append(f"{label}: human review was not required by project policy")
        elif kind != "data_source_catalog":
            roles = " or ".join(
                role.value.replace("_", " ") for role in required_roles(kind)
            )
            lines.append(f"{label} needs one approval from: {roles}")
        if artifact:
            approvals = ", ".join(
                f"{item['role']}: {item['status']}"
                for item in artifact["approvals"]
                if not item.get("review_waived")
            )
            lines.append(
                f"{label} v{artifact['revision']} [{artifact['artifact_id']}]: "
                f"{approvals or ('review not required' if waived else 'saved')}"
            )
    latest_actions = set()
    for run in summary["runs"]:
        if run["action"] in latest_actions:
            continue
        latest_actions.add(run["action"])
        lines.append(f"{run['action']} run: {run['status']}")
    return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class _ReviewEvidence:
    """Reuse the verified revision and rank evidence by each submitted decision."""

    artifact_id: UUID
    raw: bytes
    queries: tuple[str, ...]

    def excerpt(self, raw: bytes, budget: int) -> str:
        """Share the excerpt budget across questions and merge duplicate matches."""
        if len(raw) <= budget or budget // len(self.queries) < 3000:
            return _artifact_excerpts(raw, " ".join(self.queries), budget)
        share = budget // len(self.queries) - 2
        excerpts = dict.fromkeys(
            _artifact_excerpts(raw, query, share) for query in self.queries
        )
        return "\n\n".join(excerpts)

    def focus(self, source: AISource) -> AISource:
        """Keep binary evidence intact and preserve citation metadata."""
        if not isinstance(source.content, str):
            return source
        raw = source.content.encode()
        budget = min(36_000, 12_000 * len(self.queries))
        if len(raw) <= budget:
            return source
        return replace(source, content=self.excerpt(raw, budget), cacheable=False)


async def _bound_chat_review(
    session: AsyncSession,
    storage: ArtifactStorage,
    system_id: UUID,
    conversation: Conversation,
    human_turn: Message,
    grounding: _ChatGrounding,
    review_intent: str | None,
    review_section_kind: str | None,
    review_artifact_id: UUID | None,
) -> tuple[bool, str | None, list[str], _ReviewEvidence | None, str | None]:
    """Resolve form replies against the visible conversation and approved version."""
    review_turn = is_attached_review_turn(human_turn.body)
    review_body = discussion_body(human_turn.body) if review_turn else None
    replies = []
    review_evidence = None
    bound_kind = None
    if review_intent:
        replies = explicit_replies(
            human_turn.body, suggestion=review_intent == "suggest"
        )
        if not replies or not is_project_conversation(conversation.view_key):
            raise ConflictError(
                "Provide a complete response for each selected review question."
            )
        if len(replies) > 1:
            review_turn = True
            review_body = human_turn.body
            if not review_artifact_id and (
                REVIEW_HEADER.match(replies[0])["version_type"]
                != "working draft based on version"
            ):
                raise ConflictError("Open the latest version of these questions.")
        if review_artifact_id is not None:
            bound_kind = (
                project_conversation_section(conversation.view_key)
                or review_section_kind
            )
            if (
                not bound_kind
                or dict(grounding.deliverables).get(bound_kind) != review_artifact_id
            ):
                raise ConflictError("Open the latest version of this review question.")
            review_evidence = await _verified_review_evidence(
                session,
                storage,
                system_id,
                conversation.system_version_id,
                bound_kind,
                review_artifact_id,
                replies,
                review_intent,
            )
    return review_turn, review_body, replies, review_evidence, bound_kind


async def _verified_review_evidence(
    session: AsyncSession,
    storage: ArtifactStorage,
    system_id: UUID,
    version_id: UUID,
    bound_kind: str,
    review_artifact_id: UUID,
    replies: list[str],
    intent: str,
) -> _ReviewEvidence:
    """Bind form questions to the latest clean artifact before narrowing evidence."""
    queries = []
    snapshot = await latest_artifact_object(session, system_id, version_id, bound_kind)
    if snapshot is None or snapshot[0].id != review_artifact_id:
        raise ConflictError("Open the latest version of this review question.")
    artifact, stored = snapshot
    if (
        artifact.scan_status != ArtifactScanStatus.CLEAN
        or stored.storage_status != ArtifactStorageStatus.AVAILABLE
    ):
        raise ConflictError("This review question is unavailable.")
    raw = await ArtifactEvidenceService.read_verified(storage, stored)
    questions = saved_questions(
        bound_kind, artifact.artifact_revision, raw, include_status=True
    )
    for reply in replies:
        context = reply.partition(RESPONSE_SEPARATOR)[0]
        header = REVIEW_HEADER.match(context)
        if (
            not header
            or header["version_type"] != "version"
            or header["artifact"]
            not in {
                REVIEW_TITLES.get(bound_kind),
                "Requirements" if bound_kind == "requirement_baseline" else None,
            }
            or not any(
                question.text == context[header.end() :].strip()
                and question.label.split()[0] == header["item"]
                and str(question.revision) == header["revision"]
                for question in questions
            )
        ):
            raise ConflictError("Open the latest version of this review question.")
        query = context[header.end() :].strip()
        if intent == "answer":
            query += "\n" + reply.partition(RESPONSE_SEPARATOR)[2]
        queries.append(query)
    return _ReviewEvidence(review_artifact_id, raw, tuple(queries))


def _chat_source_bytes(source: AISource) -> int:
    """Count prepared text as UTF-8 and preserve binary evidence exactly."""
    content = source.content
    return len(content.encode() if isinstance(content, str) else content)


def _fit_chat_sources(
    uploads: tuple[AISource, ...],
    saved: tuple[AISource, ...],
    query: str,
    budget: int,
) -> tuple[AISource, ...]:
    """Reclaim only bytes actually needed by an eligible, verified saved excerpt."""
    from core.v1.services.lifecycle.api_contract import ContractSource

    sources = [*uploads, *saved]
    excess = sum(map(_chat_source_bytes, sources)) - budget
    if excess <= 0:
        return tuple(sources)
    overhead = len(label_untrusted_text("").encode())
    for i in sorted(range(len(uploads)), key=lambda i: -_chat_source_bytes(uploads[i])):
        source = uploads[i]
        if not isinstance(source.content, str) or isinstance(source, ContractSource):
            continue
        raw = source.content.encode()
        limit = max(1000, len(raw) - excess - overhead)
        if limit + overhead >= len(raw):
            continue
        excerpt = label_untrusted_text(_artifact_excerpts(raw, query, limit, "upload"))
        sources[i] = replace(source, content=excerpt, cacheable=False)
        excess -= len(raw) - len(excerpt.encode())
        if excess <= 0:
            return tuple(sources)
    raise ProviderUnavailableError("source_evidence_too_dense")


def _priority_artifact(
    deliverables: tuple[tuple[str, UUID], ...],
    query: str,
    bound: UUID | None,
    section: str | None,
) -> UUID | None:
    """Rank only current-version deliverables already in the visible conversation."""
    current = dict(deliverables)
    if bound in current.values():
        return bound
    text = query.casefold()
    for key in current.values():
        if str(key) in text:
            return key
    best = current.get(section) if section else None
    longest = 0
    for kind, key in deliverables:
        for name in (*ARTIFACTS.get(kind, ()), kind, kind.replace("_", " ")):
            if len(name) > longest and re.search(
                r"\b" + re.escape(name.casefold()) + r"\b", text
            ):
                longest, best = len(name), key
    return best


async def _indexed_chat_enabled(
    session: AsyncSession, system_id: UUID, version_id: UUID
) -> bool:
    """Resolve the exact permitted experiment version without an extra query when
    disabled.
    """
    if not gemini_config.GEMINI_SCOPED_RETRIEVAL:
        return False
    version_no = await session.scalar(
        select(SystemVersion.version_no).where(
            SystemVersion.system_id == system_id, SystemVersion.id == version_id
        )
    )
    return version_no is not None and gemini_config.scoped_retrieval(
        system_id, version_no, "context_chat"
    )


async def _lifecycle_sources(
    session: AsyncSession,
    storage: ArtifactStorage,
    system_id: UUID,
    version_id: UUID,
    deliverables: tuple[tuple[str, UUID], ...],
    *,
    query: str,
    budget: int,
    uploads: tuple[AISource, ...] = (),
    section: str | None = None,
    review_artifact_id: UUID | None = None,
    review_evidence: _ReviewEvidence | None = None,
    requirement_titles: dict[str, str] | None = None,
    indexed_chat: bool | None = None,
) -> tuple[tuple[AISource, ...], tuple[ReviewQuestion, ...]]:
    """Use bounded excerpts from the saved lifecycle outputs for this version."""
    deliverables = tuple(
        (kind, artifact_id)
        for kind, artifact_id in deliverables
        if kind != "html_prototype"
    )
    if not deliverables:
        return (), ()
    target = _priority_artifact(
        deliverables,
        query,
        review_evidence.artifact_id if review_evidence else review_artifact_id,
        section,
    )
    available = max(0, budget - sum(map(_chat_source_bytes, uploads)))
    per_artifact = min(22_000, available // len(deliverables))
    priority = per_artifact
    if target and per_artifact < 1000:
        # The target gets first claim. Only the minimum useful excerpt can
        # displace upload text, and only after the artifact passes verification.
        priority = min(22_000, max(available, min(4_000, budget)))
    if indexed_chat is None:
        indexed_chat = await _indexed_chat_enabled(session, system_id, version_id)
    scoped = indexed_chat and not review_evidence
    snapshots = []
    requested = [
        (kind, key)
        for kind, key in deliverables
        if per_artifact >= 1000 or key in (review_artifact_id, target)
    ]
    if not requested:
        return (), ()
    records = await latest_artifact_objects(
        session, system_id, version_id, {kind for kind, _ in requested}
    )
    for kind, expected_id in requested:
        record = records.get(kind)
        if record is None or record[0].id != expected_id:
            continue
        artifact, stored = record
        if (
            artifact.scan_status == ArtifactScanStatus.CLEAN
            and stored.storage_status == ArtifactStorageStatus.AVAILABLE
            and stored.size_bytes <= 2_000_000
            and artifact.file_extension in {".md", ".txt", ".json"}
        ):
            snapshots.append((artifact, stored))
    await session.commit()

    async def excerpt(
        artifact: Artifact, stored: ArtifactObject
    ) -> tuple[AISource | None, tuple[ReviewQuestion, ...]]:
        """Verify objects after the query and keep only their excerpts."""
        questions = ()
        limit = priority if artifact.id == target else per_artifact
        if review_evidence and artifact.id == review_evidence.artifact_id:
            raw = review_evidence.raw
        else:
            raw = await ArtifactEvidenceService.read_verified(storage, stored)
            if review_evidence:
                limit = min(limit, 6_000 * len(review_evidence.queries))
        if artifact.id == review_artifact_id:
            questions = saved_questions(artifact.kind, artifact.artifact_revision, raw)
        if artifact.kind == "build_candidate":
            raw = await ArtifactEvidenceService.read_verified(storage, stored)
            try:
                build_json = json.loads(raw.decode("utf-8"))
            except ValueError, UnicodeDecodeError:
                return None, ()
            files = [
                f.get("path")
                for f in build_json.get("files", [])
                if isinstance(f, dict) and isinstance(f.get("path"), str)
            ]
            env_files = [
                path
                for path in files
                if ".env" in path.rsplit("/", 1)[-1].lower()
            ]
            summary = {
                "runtime_id": build_json.get("runtime_id"),
                "file_count": len(files),
                "env_files": env_files,
                "paths_sample": files[:60],
            }
            return AISource(
                artifact_id=artifact.id,
                display_name="build-manifest.json",
                category="saved_build_candidate",
                media_type="application/json",
                content=json.dumps(summary, ensure_ascii=False)[:limit],
                cacheable=False,
            ), ()
        if limit < 1000:
            return None, questions
        if scoped:
            source = AISource(
                artifact.id,
                artifact.original_filename or artifact.kind,
                artifact.kind,
                "application/json"
                if artifact.file_extension == ".json"
                else "text/markdown",
                raw.decode(),
            )
            saved = await indexed_query(
                storage,
                version_id,
                source,
                stored.id,
                stored.checksum_sha256,
                query,
                limit,
            )
            if artifact.kind == "requirement_baseline" and requirement_titles:
                saved = replace(
                    saved, content=display_titles(saved.content, requirement_titles)
                )
            return saved, questions
        if artifact.kind == "requirement_baseline" and requirement_titles:
            raw = display_titles(raw.decode("utf-8"), requirement_titles).encode()
        return AISource(
            artifact_id=artifact.id,
            display_name=artifact.original_filename or artifact.kind.replace("_", " "),
            category=f"saved_{artifact.kind}",
            media_type="text/plain",
            content=review_evidence.excerpt(raw, limit)
            if review_evidence
            else _artifact_excerpts(raw, query, limit, artifact.kind),
            cacheable=review_evidence is None or len(raw) <= limit,
        ), questions

    results = await run_independent(
        (partial(excerpt, *row) for row in snapshots), limit=4
    )
    sources = [source for source, _ in results if source is not None]
    questions = next((items for _, items in results if items), ())
    return tuple(sources), questions


def _flow_outline(raw: bytes) -> str:
    """Keep routes together when detail would push later branches out of chat."""
    try:
        flow = json.loads(raw)
        steps = [
            {key: step[key] for key in ("step_id", "name", "actor", "transitions")}
            for step in flow["steps"]
        ]
        outline = {"start_step_id": flow["start_step_id"], "steps": steps}
    except ValueError, KeyError, TypeError:
        return ""
    return (
        "[Saved flow routes]\n"
        + json.dumps(outline, ensure_ascii=False, separators=(",", ":"))
        + "\n\n"
    )


def _artifact_excerpts(raw: bytes, query: str, budget: int, kind: str = "") -> str:
    """Keep the introduction and prefer passages matching the current question."""
    if len(raw) <= budget:
        return raw.decode("utf-8", errors="replace")
    if kind == "data_flow_design":
        outline = _flow_outline(raw)
        remaining = budget - len(outline.encode())
        if outline and remaining >= 1000:
            return outline + _artifact_excerpts(raw, query, remaining)

    # Overlap passages so identifiers and short sentences survive a boundary,
    # including in compact JSON without paragraph breaks.
    heading = (
        "[Excerpts from the upload]\n\n"
        if kind == "upload"
        else "[Excerpts from the saved artifact]\n\n"
    )
    separator = "\n\n[…]\n\n"
    budget -= len(heading.encode())
    separator_bytes = len(separator.encode())
    width = min(2400, (budget - separator_bytes) // 2)
    search_words = re.compile(r"[^\W_]{2,}(?:-[^\W_]+)*")
    terms = set(search_words.findall(query.casefold()))
    terms -= {
        "what",
        "which",
        "where",
        "when",
        "does",
        "the",
        "and",
        "for",
        "are",
        "this",
        "of",
        "in",
        "to",
        "is",
    }
    passages = [
        raw[start : start + width] for start in range(0, len(raw), width * 3 // 4)
    ]

    def relevance(passage: bytes) -> int:
        """Rank a passage by the number of distinct query terms it contains."""
        words = search_words.findall(
            passage.decode("utf-8", errors="ignore").casefold()
        )
        return len(terms.intersection(words))

    ranked = sorted(
        range(1, len(passages)), key=lambda index: -relevance(passages[index])
    )
    if not ranked or not relevance(passages[ranked[0]]):
        return heading + raw[:budget].decode("utf-8", errors="ignore")
    chosen = {0}
    remaining = budget - width
    for index in ranked:
        cost = separator_bytes + len(passages[index])
        if (
            cost <= remaining
            and (index <= 1 or index - 1 not in chosen)
            and index + 1 not in chosen
        ):
            chosen.add(index)
            remaining -= cost
    return heading + separator.join(
        passages[index].decode("utf-8", errors="ignore") for index in sorted(chosen)
    )
