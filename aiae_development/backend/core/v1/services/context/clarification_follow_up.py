"""Resolve explicit choices and scope clarification follow-ups to exact passages.

Use the original evidence whenever a question cannot be linked unambiguously
to the source text selected during clarification.
"""

import re
from collections import defaultdict
from dataclasses import replace
from uuid import UUID

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.schemas import (
    ClarificationBatchOutput,
    ClarificationQuestionOutput,
)
from core.v1.services.context.context_records import (
    ClarificationRecord,
    read_clarification_record,
)
from core.v1.services.context.provisional_cases import _result_table, _worksheet_rows
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_extractors import (
    UNTRUSTED_SOURCE_NOTICE,
    label_untrusted_text,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.context_source import ClarificationQuestionResponse
from model.database.v1 import Message
from utils.v1.enum import MessageKind

ATTACHED_ANSWER = "Answer provided in attached document."
_SELECTOR = re.compile(r"(@[0-9a-f]{8}|[0-9a-f-]{36})\s*::\s*(.*)", re.I)


def document_reference(line: str) -> str:
    """Keep evidence excerpts out of displayed and persisted citation labels."""
    match = _SELECTOR.fullmatch(line)
    return match[1] if match else line


def record_inputs(
    context: SourceContext,
    candidates: list[ClarificationQuestionOutput],
    questions: list[ClarificationQuestionResponse],
) -> tuple[list[ClarificationQuestionResponse], dict[str, list[str]]]:
    """Keep exact quotes only when every selector has an unambiguous document."""
    texts = {str(s.artifact_id): s.content for s in context.sources}
    canonical = []
    quotes = {}
    for candidate, question in zip(candidates, questions, strict=True):
        ids = [
            label.rpartition("|")[2].strip().removesuffix("]")
            for label in question.source_references
        ]
        ids = [key for key in ids if key in texts]
        canonical.append(question.model_copy(update={"source_references": ids}))
        selected = []
        for ref in candidate.source_references:
            match = _SELECTOR.fullmatch(ref.strip())
            if not match or not match[2]:
                break
            prefix = match[1].removeprefix("@").lower()
            hits = [key for key in texts if key.startswith(prefix)]
            if len(hits) != 1 or hits[0] not in ids:
                break
            text = texts[hits[0]]
            if not isinstance(text, str) or match[2] not in text:
                break
            selected.append(match[2])
        else:
            if selected:
                quotes[str(question.id)] = selected
    return canonical, quotes


def worksheet_excerpt(source: AISource, selected: dict[int, str]) -> str | None:
    """Keep worksheet notes, headers, selected rows and linked examples verbatim."""
    if not isinstance(source.content, str):
        return None
    lines = source.content.splitlines()
    if (
        lines[:3] != [UNTRUSTED_SOURCE_NOTICE, "", "BEGIN SOURCE DATA"]
        or lines[-1] != "END SOURCE DATA"
        or "END SOURCE DATA" in lines[:-1]
    ):
        return None
    try:
        tables = {
            name: _result_table(source, name, rows)
            for name, rows in _worksheet_rows(source).items()
        }
    except ValueError:
        return None
    rows = {}
    sheet = None
    for index, line in enumerate(lines):
        if line.startswith("Worksheet: "):
            sheet = line.removeprefix("Worksheet: ")
        elif table := tables.get(sheet):
            if not line or line == "END SOURCE DATA":
                continue
            match = re.fullmatch(r"Row (\d+)\t([^\t]+)(?:\t.*)?", line)
            if not match:
                return None
            if int(match[1]) >= table.first_row:
                rows[index] = match[2]
    if (
        not rows
        or any(
            n - 1 not in rows or lines[n - 1] != text for n, text in selected.items()
        )
        or len(set(rows.values())) != len(rows)
    ):
        return None
    # Include cross-references in either direction, even across worksheets.
    names = set(rows.values())
    links = defaultdict(set)
    for index, name in rows.items():
        for linked in names.intersection(re.findall(r"[\w-]+", lines[index])):
            links[name].add(linked)
            links[linked].add(name)
    keep = {rows[n - 1] for n in selected}
    pending = list(keep)
    while pending:
        linked = links[pending.pop()] - keep
        keep.update(linked)
        pending.extend(linked)
    excerpt = []
    for index, line in enumerate(lines):
        if index in rows and rows[index] not in keep:
            if not excerpt or excerpt[-1] != "…":
                excerpt.append("…")
        else:
            excerpt.append(line)
    return "\n".join(excerpt)


def selected_lines(
    record: ClarificationRecord,
    questions: dict[UUID, str],
    *,
    allow_full_files: bool = False,
) -> dict[str, dict[int, str]] | None:
    """Resolve every current question to its original cited source lines."""
    if {q.id: q.question for q in record.questions} != {
        str(k): v for k, v in questions.items()
    }:
        return None
    passages = {p.id: p for p in record.passages}
    selected = defaultdict(dict)
    full_files = set()
    for q in record.questions:
        if not q.passage_ids:
            if not allow_full_files or not q.source_references:
                return None
            full_files.update(q.source_references)
            continue
        for key in q.passage_ids:
            passage = passages.get(key)
            if (
                not passage
                or not passage.line
                or passage.source_id not in q.source_references
            ):
                if not allow_full_files or not q.source_references:
                    return None
                full_files.update(q.source_references)
                break
            selected[passage.source_id][passage.line] = passage.text
    return {ref: lines for ref, lines in selected.items() if ref not in full_files}


async def focused_request(
    storage: ArtifactStorage,
    context: SourceContext,
    batch_id: UUID,
    messages: list[Message],
    decisions: tuple[AIMessage, ...],
    request: AIRequest,
) -> AIRequest | None:
    """Use the full request for incomplete, changed or uncertain submissions."""
    if context.sources_skipped or any(
        not isinstance(s.content, str) for s in context.sources
    ):
        return None
    batch = [m for m in messages if m.question_batch_id == batch_id]
    if not batch or messages[-len(batch) :] != batch:
        return None  # A later note can introduce scope outside the selected passages.
    questions = {
        m.id: m.body
        for m in batch
        if m.message_kind == MessageKind.CLARIFICATION_QUESTION
    }
    replies = [m for m in batch if m.message_kind == MessageKind.CLARIFICATION_ANSWER]
    if (
        not questions
        or len(replies) != len(questions)
        or {r.reply_to_message_id for r in replies} != questions.keys()
    ):
        return None
    records = {r for message in decisions for r in message.decision_records}
    for reply in replies:
        if (
            reply.answer_not_sure is not False
            or reply.body == ATTACHED_ANSWER
            or (str(reply.id), questions[reply.reply_to_message_id], reply.body)
            not in records
        ):
            return None

    record = await read_clarification_record(storage, context)
    if not record or not (
        selected := selected_lines(record, questions, allow_full_files=True)
    ):
        return None
    sources = []
    for source in context.sources:
        target = selected.get(str(source.artifact_id))
        if not target:
            sources.append(source)
            continue
        lines = source.content.splitlines()
        if any(
            not 1 <= n <= len(lines) or lines[n - 1] != text
            for n, text in target.items()
        ):
            sources.append(source)
            continue
        if source.display_name.lower().endswith(".xlsx"):
            content = worksheet_excerpt(source, target)
            sources.append(
                replace(source, content=content, cacheable=False)
                if content and len(content) < len(source.content)
                else source
            )
            continue
        if source.category == "data_sample" or source.display_name.lower().endswith(
            (".csv", ".xls")
        ):
            sources.append(source)
            continue
        indexes = {
            i for n in target for i in range(max(0, n - 3), min(len(lines), n + 2))
        }
        excerpt = []
        previous = None
        for i in sorted(indexes):
            if previous is not None and i > previous + 1:
                excerpt.append("…")
            if lines[i] not in {"BEGIN SOURCE DATA", "END SOURCE DATA"}:
                excerpt.append(lines[i])
            previous = i
        content = label_untrusted_text("\n".join(excerpt))
        sources.append(
            replace(source, content=content, cacheable=False)
            if len(content) < len(source.content)
            else source
        )
    guidance = render_prompt(
        "context/clarification_service_messages", "selected_passages", batch_id=batch_id
    )
    instructions = (
        load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT) + "\n\n" + guidance
    )
    if tuple(sources) == context.sources or sum(
        len(s.content.encode()) for s in sources
    ) + len(instructions.encode()) >= sum(
        len(s.content.encode()) for s in context.sources
    ) + len(request.system_instruction.encode()):
        return None
    return replace(
        request,
        sources=tuple(sources),
        system_instruction=instructions,
        prompt_version=request.prompt_version + "-focused",
    )


def resolved(
    output: ClarificationBatchOutput,
    questions: set[str],
    evidence: set[str],
    *,
    exact_questions: set[str] | frozenset[str] = frozenset(),
) -> bool:
    """Accept the focused reply only if each submitted decision is settled once."""
    rows = output.decision_reviews
    reviewed = {row.question_id for row in rows}
    return (
        not output.questions
        and len(rows) == len(reviewed)
        and questions - exact_questions <= reviewed <= questions
        and all(
            row.status == "resolved"
            and row.follow_up_number is None
            and set(row.resolution_evidence_ids) <= evidence
            for row in rows
        )
    )
