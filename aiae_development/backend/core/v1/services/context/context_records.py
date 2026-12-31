"""Private evidence indexes for clarification and reviewed Context packages.

These records accelerate lookups. They never grant approval or replace the source
documents, submitted answers, or the approved Markdown artifact.
"""

import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel, Field

from config.v1.metiq_config import GeminiConfig, gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import source_identity
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageStatementOutput,
    SourceInventoryItem,
)
from core.v1.services.context.package_revision import saved_package
from core.v1.services.context.sample_profiles import TableObservation
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_extractors import (
    UNTRUSTED_SOURCE_NOTICE,
    label_untrusted_text,
)
from core.v1.services.context.source_inventory import (
    InvalidInventoryEvidence,
    PreparedSource,
    source_passages,
    validate_inventory,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import DomainError

if TYPE_CHECKING:
    from core.v1.services.context.context_evidence import GroundingRecord
    from model.api.v1.context_source import ClarificationQuestionResponse
    from model.database.v1 import Message

_PREFIX = "evidence/context-records/v1"
_LIMIT = 8_000_000
_WRAPPERS = {UNTRUSTED_SOURCE_NOTICE, "BEGIN SOURCE DATA", "END SOURCE DATA"}


def _digest(*parts: object) -> str:
    """Hash structured values without relying on delimiters in source text."""
    return hashlib.sha256(
        json.dumps(
            parts, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


class Passage(BaseModel):
    """An extracted line or original quote retained in a digest."""

    id: str
    source_id: str
    text: str
    line: int | None = None
    sheet: str | None = None
    row: int | None = None
    page: int | None = None


class QuestionLink(BaseModel):
    """Only uniquely located quotes support a narrower follow-up."""

    id: str
    question: str
    source_references: list[str]
    passage_ids: list[str]


class ClarificationRecord(BaseModel):
    """Reusable extraction bound to the selected file versions and rendered evidence."""

    fingerprint: str
    objects: dict[str, str]
    passages: list[Passage]
    questions: list[QuestionLink]
    samples: dict[str, list[TableObservation]] = Field(default_factory=dict)


class Rule(ContextPackageStatementOutput):
    """Preserve the full statement and any structured grant, with resolved IDs."""

    id: int
    heading: str
    line: int
    passage_ids: list[str] = Field(default_factory=list)
    decision_ids: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    """The submitted question and answer, including explicit uncertainty."""

    id: str
    question_id: str | None
    question: str
    answer: str
    uncertain: bool
    rule_ids: list[int]


class OwnerReview(BaseModel):
    """Inputs needed to replay a clean full audit of an owner-requested version."""

    feedback_id: UUID
    changed_paths: list[str]
    removed: list[tuple[str, str, str]]
    review_message_sha256: str | None = None

    def bind_message(self, grounding: Sequence[GroundingRecord]) -> OwnerReview:
        """Bind the exact downstream review message to the audited change."""
        note = next((item for item in grounding if item.id == self.feedback_id), None)
        if not note or note.answered_question:
            return self
        text = render_prompt(
            "shared/evidence_service_messages",
            "review_comment",
            id=str(note.id),
            body=note.body,
        )
        return self.model_copy(
            update={"review_message_sha256": hashlib.sha256(text.encode()).hexdigest()}
        )


class ContextRecord(ClarificationRecord):
    """A read-only companion to one exact, reviewed Markdown version."""

    artifact_id: str
    markdown_sha256: str
    rules: list[Rule]
    decisions: list[Decision]
    inventory: list[SourceInventoryItem]
    review: ArtifactQualityReview | None = None
    owner_review: OwnerReview | None = None


def _statements(
    markdown: str, package: ContextPackageOutput | None
) -> Iterator[tuple[int, int, str, ContextPackageStatementOutput]]:
    """Bind each line to its exact resolved row. Never merge hash collisions."""
    if not (package := package or saved_package(markdown)):
        return
    lines = (
        n
        for n, line in enumerate(
            markdown.partition("\n## Source register\n")[0].splitlines(), 1
        )
        if line.startswith("- **")
    )
    rows = ((s.heading, row) for s in package.sections for row in s.statements)
    seen = set()
    for line, (heading, row) in zip(lines, rows, strict=True):
        # 48 bits fit exactly in JSON numbers.
        key = _digest(row.classification, row.text, sorted(row.source_references))
        uid = int(key[:12], 16) + 1
        if uid in seen:
            raise ValueError("Ambiguous Context rule identity.")
        seen.add(uid)
        yield line, uid, heading, row


def _rules(markdown: str) -> list[Rule]:
    """Preserve reviewed Markdown content independently of private metadata."""
    return [
        Rule(id=uid, heading=heading, line=line, **row.model_dump())
        for line, uid, heading, row in _statements(markdown, None)
    ]


def stable_rule_ids(
    markdown: str, *, package: ContextPackageOutput | None = None
) -> dict[int, int]:
    """Map statement lines to stable IDs. Accept a prior parse of this exact text."""
    try:
        return {line: uid for line, uid, _, _ in _statements(markdown, package)}
    except ValueError:
        return {}


def bind_extraction_contract(
    context: SourceContext, config: GeminiConfig
) -> SourceContext:
    """Include applicable parser and OCR policies in reusable document identities."""
    from core.v1.services.context.pdf_evidence import ocr_contract

    filenames = [s.display_name.casefold() for s in context.sources]
    versions = []
    if any(name.endswith(".pdf") for name in filenames) or any(
        s.media_type == "application/pdf" for s in context.sources
    ):
        versions.append("all-pdf-pages:" + ocr_contract(config))
    if any(name.endswith(".docx") for name in filenames):
        versions.append("docx-heading-levels-v2")
    if any(name.endswith(".xlsx") for name in filenames):
        versions.append("xlsx-formats-v1")
    contract = _digest(versions) if versions else None
    return (
        replace(context, extraction_contract=contract)
        if contract != context.extraction_contract
        else context
    )


def _selection(context: SourceContext) -> str:
    """Bind the complete selected metadata before deferred documents are read."""
    base = _digest(
        str(context.system_version_id),
        context.state_hash,
        str(context.classification),
        [str(x) for x in context.selected_artifact_ids],
        [
            (
                str(x.artifact_id),
                str(x.object_id),
                x.checksum_sha256,
                x.object_key,
                x.size_bytes,
                x.extension,
            )
            for x in context.object_identities
        ],
        [
            (str(s.artifact_id), s.display_name, s.category, s.media_type)
            for s in context.sources
        ],
    )
    bound = (
        context.extraction_contract
        or bind_extraction_contract(context, gemini_config).extraction_contract
    )
    return _digest(base, bound) if bound else base


def context_fingerprint(context: SourceContext) -> str:
    """Never apply selectors to a different file version or prepared excerpt."""
    return _digest(
        _selection(context),
        [
            (source_identity(s), s.passages if isinstance(s, PreparedSource) else None)
            for s in context.sources
        ],
    )


def _passages(context: SourceContext) -> Iterator[Passage]:
    """Preserve source text with available page, sheet or row labels."""
    versions = {str(x.artifact_id): str(x.object_id) for x in context.object_identities}
    for source in context.sources:
        ref = str(source.artifact_id)
        suffix = source.display_name.lower()
        for part, block in enumerate(source_passages(source)):
            page = sheet = None
            for n, line in enumerate(block.splitlines(), 1):
                if not line.strip() or line in _WRAPPERS:
                    continue
                row = None
                if suffix.endswith((".xlsx", ".xls")):
                    if line.startswith("Worksheet: "):
                        sheet = line.removeprefix("Worksheet: ")
                    if match := re.match(r"Row (\d{1,8})\t", line):
                        row = int(match[1])
                if suffix.endswith(".pdf") and (
                    match := re.fullmatch(r"Page (\d{1,8})", line)
                ):
                    page = int(match[1])
                uid = _digest(ref, versions.get(ref), part, n, line)[:24]
                yield Passage(
                    id=uid,
                    source_id=ref,
                    text=line,
                    line=None if isinstance(source, PreparedSource) else n,
                    sheet=sheet,
                    row=row,
                    page=page,
                )


async def _put(storage: ArtifactStorage, key: str, record: BaseModel) -> None:
    """Bound private indexes independently of the source and Markdown."""
    body = record.model_dump(mode="json")
    payload = {"record": body, "digest": _digest(body)}
    if len(json.dumps(payload, ensure_ascii=False).encode()) <= _LIMIT:
        await save_json(storage, key, payload)


async def _read[T: BaseModel](
    storage: ArtifactStorage, key: str, model: type[T]
) -> T | None:
    """Reject partial, stale or corrupt cache values."""
    with suppress(DomainError, RuntimeError, OSError, ValueError):
        payload = await read_json(storage, key, _LIMIT)
        if (
            payload
            and "record" in payload
            and payload.get("digest") == _digest(payload["record"])
        ):
            return model.model_validate(payload["record"])
    return None


class ExtractedDocument(BaseModel):
    """Verbatim decoded file text and optional observed spreadsheet metadata."""

    key: str
    text: str
    samples: list[TableObservation] | None = None


def extracted_document_key(
    artifact_id: UUID, object_id: UUID, checksum: str, filename: str, pdf_text: bool
) -> str:
    """Key extraction reuse to the verified object and current extraction contract."""
    identity = _digest(str(object_id), checksum, filename, pdf_text)
    if filename.lower().endswith(".xlsx"):
        identity = _digest(identity, "xlsx-formats-v1")
    if pdf_text:
        identity = _digest(identity, "pdf-all-pages-v2")
    if filename.lower().endswith(".docx"):
        identity = _digest(identity, "docx-heading-levels-v2")
    return f"evidence/{artifact_id}/decoded-v1/{identity}.json"


async def load_extraction(
    storage: ArtifactStorage, key: str
) -> ExtractedDocument | None:
    """Read a verified extracted document or fall back to processing the source."""
    saved = await _read(storage, key, ExtractedDocument)
    return saved if saved and saved.key == key else None


async def save_extraction(
    storage: ArtifactStorage, key: str, record: ExtractedDocument
) -> None:
    """Persist verified extraction results for other stages and subsequent refreshes."""
    with suppress(DomainError, OSError, RuntimeError):
        await _put(storage, key, record)


async def save_clarification_record(
    storage: ArtifactStorage,
    sources: SourceContext,
    questions: Sequence[ClarificationQuestionResponse],
    *,
    quotes: Mapping[str, Sequence[str]] | None = None,
) -> None:
    """Capture versioned passages and explicitly selected decision evidence once."""
    fingerprint = context_fingerprint(sources)
    rows = list(_passages(sources))
    links = []
    for q in questions:
        selected = []
        refs = q.source_references
        for quote in (quotes or {}).get(str(q.id), ()):
            hits = [
                p for p in rows if p.source_id in refs and quote and quote in p.text
            ]
            if len(hits) != 1:
                selected = []
                break
            selected.append(hits[0])
        links.append(
            QuestionLink(
                id=str(q.id),
                question=q.question,
                source_references=refs,
                passage_ids=list(dict.fromkeys(x.id for x in selected))
                if {x.source_id for x in selected} == set(refs)
                else [],
            )
        )
    record = ClarificationRecord(
        fingerprint=fingerprint,
        objects={
            str(x.artifact_id): str(x.object_id) for x in sources.object_identities
        },
        passages=rows,
        questions=links,
        samples=sources.sample_profiles,
    )
    with suppress(DomainError, RuntimeError, OSError):
        await _put(storage, _clarification_key(sources), record)


def _clarification_key(sources: SourceContext) -> str:
    """Find the extraction using only verified source metadata."""
    bucket = (
        "clarification-xlsx-formats-v1"
        if any(x.extension == ".xlsx" for x in sources.object_identities)
        else "clarification"
    )
    return f"{_PREFIX}/{bucket}/{_selection(sources)}.json"


async def reuse_complete_documents(
    storage: ArtifactStorage,
    context: SourceContext,
    byte_limit: int,
) -> SourceContext | None:
    """Restore full untrusted text only when every byte matches the extraction."""
    versions = {str(x.artifact_id): str(x.object_id) for x in context.object_identities}
    if (
        not versions
        or context.sources_skipped
        or any(
            s.content != "" or str(s.artifact_id) not in versions
            for s in context.sources
        )
    ):
        return None
    record = await _read(storage, _clarification_key(context), ClarificationRecord)
    if not record or record.objects != versions:
        return None
    # The extraction wrapper occupies three lines. Any unsupported line ending,
    # elided text, summary or whitespace difference forces a fresh extraction.
    blocks: dict[str, list[str]] = defaultdict(list)
    remaining = byte_limit
    for p in record.passages:
        lines = blocks[p.source_id]
        if p.line is None or (skip := p.line - 4 - len(lines)) < 0:
            return None
        remaining -= skip + len(p.text.encode())
        if remaining < 0:
            return None
        lines.extend([""] * skip)
        lines.append(p.text)
    prepared = replace(
        context,
        clarification_record=record,
        sample_profiles=record.samples,
        sources=tuple(
            replace(
                s, content=label_untrusted_text("\n".join(blocks[str(s.artifact_id)]))
            )
            for s in context.sources
        ),
    )
    if sum(
        len(s.content.encode()) if isinstance(s.content, str) else len(s.content)
        for s in prepared.sources
    ) > byte_limit or record.fingerprint != context_fingerprint(prepared):
        return None
    return prepared


async def read_clarification_record(
    storage: ArtifactStorage, sources: SourceContext
) -> ClarificationRecord | None:
    """Read decisions only when prepared text and immutable inputs still match."""
    fingerprint = context_fingerprint(sources)
    record = sources.clarification_record or await _read(
        storage, _clarification_key(sources), ClarificationRecord
    )
    if not record or record.fingerprint != fingerprint:
        return None
    return record


def _bind_rules(
    rules: list[Rule],
    evidence: ClarificationRecord,
    answers: Sequence[Message],
    grounding: Sequence[GroundingRecord],
    inventory: Sequence[SourceInventoryItem],
) -> list[Decision]:
    """Preserve file-level references when no unique line matches."""
    texts = defaultdict(list)
    case_rows = defaultdict(list)
    worksheet_rows = defaultdict(list)
    for p in evidence.passages:
        texts[(p.source_id, p.text.strip())].append(p.id)
        if p.sheet and p.row is not None:
            worksheet_rows[(p.source_id, p.text.partition("\t")[2])].append(p.id)
    # The worksheet renderer adds headers to cell values. Join through a
    # unique original row, never through a case ID or a partial quote alone.
    for item in inventory:
        if item.kind != "case":
            continue
        key = (item.source_reference, item.quote)
        if len(matches := worksheet_rows.get(key, [])) == 1:
            cells = item.quote.split("\t")
            if cells[0] == item.identifier:
                case_rows[(item.source_reference, item.identifier)].append(
                    (matches[0], [cell for cell in cells[1:] if cell.strip()])
                )
    questions = {q.id: q for q in evidence.questions}
    original = {
        str(note.id): note.answered_question
        for note in grounding
        if note.answered_question
    }
    decisions = []
    for answer in answers:
        ident = str(answer.id)
        qid = str(answer.reply_to_message_id) if answer.reply_to_message_id else None
        question = questions.get(qid) if qid else None
        decisions.append(
            Decision(
                id=ident,
                question_id=qid,
                question=original.get(ident) or (question.question if question else ""),
                answer=answer.body,
                uncertain=bool(answer.answer_not_sure),
                rule_ids=[],
            )
        )
    for rule in rules:
        for ref in rule.source_references:
            if len(exact := texts.get((ref, rule.text), [])) == 1:
                rule.passage_ids.extend(exact)
            identifier, separator, body = rule.text.partition(": ")
            candidates = case_rows.get((ref, identifier), [])
            if separator and len(candidates) == 1 and not exact:
                passage, values = candidates[0]
                if values and all(
                    re.search(
                        r"(?:^| · )[^:·]+: " + re.escape(value) + r"(?= · |$)", body
                    )
                    for value in values
                ):
                    rule.passage_ids.append(passage)
        for d in decisions:
            if d.id in rule.source_references:
                rule.decision_ids.append(d.id)
                d.rule_ids.append(rule.id)
    return decisions


def _record_key(artifact_id: UUID) -> str:
    """Use the immutable Context artifact as the only publication identity."""
    return f"{_PREFIX}/packages/{artifact_id}.json"


async def save_context_record(
    storage: ArtifactStorage,
    artifact_id: UUID,
    markdown: str,
    sources: SourceContext,
    answers: Sequence[Message],
    grounding: Sequence[GroundingRecord],
    inventory: Sequence[SourceInventoryItem],
    review: ArtifactQualityReview | None,
    *,
    owner_review: OwnerReview | None = None,
) -> None:
    """Bind already reviewed statements to verified evidence. No model or DB access."""
    with suppress(DomainError, RuntimeError, OSError, ValueError):
        rules = _rules(markdown)
        if not rules:
            return
        evidence = await read_clarification_record(storage, sources)
        if evidence is None:
            evidence = ClarificationRecord(
                fingerprint=context_fingerprint(sources),
                objects={
                    str(x.artifact_id): str(x.object_id)
                    for x in sources.object_identities
                },
                passages=list(_passages(sources)),
                questions=[],
            )
        decisions = _bind_rules(rules, evidence, answers, grounding, inventory)
        linked = {pid for r in rules for pid in r.passage_ids}
        bound = {d.question_id for d in decisions}
        questions = [q for q in evidence.questions if q.id in bound]
        linked.update(pid for q in questions for pid in q.passage_ids)
        record = ContextRecord(
            artifact_id=str(artifact_id),
            markdown_sha256=hashlib.sha256(markdown.encode()).hexdigest(),
            fingerprint=evidence.fingerprint,
            objects=evidence.objects,
            questions=questions,
            passages=[p for p in evidence.passages if p.id in linked],
            rules=rules,
            decisions=decisions,
            inventory=list(
                dict.fromkeys(
                    [
                        *inventory,
                        *(
                            item
                            for s in sources.sources
                            if isinstance(s, PreparedSource)
                            for item in s.inventory
                        ),
                    ]
                )
            ),
            review=review,
            owner_review=owner_review.bind_message(grounding) if owner_review else None,
        )
        await _put(storage, _record_key(artifact_id), record)


async def read_context_record(
    storage: ArtifactStorage, artifact_id: UUID, markdown: str
) -> ContextRecord | None:
    """Match the exact authorized artifact and recompute every rule from Markdown."""
    record = await _read(storage, _record_key(artifact_id), ContextRecord)
    if (
        not record
        or record.artifact_id != str(artifact_id)
        or record.markdown_sha256 != hashlib.sha256(markdown.encode()).hexdigest()
    ):
        return None
    with suppress(ValueError):
        canonical = _rules(markdown)
        if canonical and canonical == [
            r.model_copy(update={"passage_ids": [], "decision_ids": []})
            for r in record.rules
        ]:
            return record
    return None


def replacement_anchors(
    record: ContextRecord,
    base: ContextPackageOutput,
    sources: SourceContext,
    replaced: UUID,
    answers: Sequence[Message],
) -> ContextPackageOutput | None:
    """Focus a replacement draft on sections with changed or newly unbound rules.

    Rebind an unchanged quote only when its old and new locations are both
    unique. The subsequent independent audit still sees all current evidence.
    """
    old = str(replaced)
    current = {
        str(item.artifact_id): str(item.object_id) for item in sources.object_identities
    }
    added = current.keys() - record.objects.keys()
    if (
        sources.sources_skipped
        or record.objects.keys() - current.keys() != {old}
        or len(added) != 1
        or any(
            current[k] != record.objects[k]
            for k in current.keys() & record.objects.keys()
        )
        or {(d.id, d.answer, d.uncertain) for d in record.decisions}
        != {(str(a.id), a.body, bool(a.answer_not_sure)) for a in answers}
        or any(
            rule.permission or rule.classification != "supported"
            for rule in record.rules
        )
    ):
        return None
    new = next(iter(added))
    active = next((s for s in sources.sources if str(s.artifact_id) == new), None)
    if (
        active is None
        or isinstance(active, PreparedSource)
        or not isinstance(active.content, str)
    ):
        return None
    counts = Counter(
        line.strip() for line in active.content.splitlines() if line.strip()
    )
    links = {(p.id, p.text.strip()) for p in record.passages if p.source_id == old}
    unchanged = {
        (rule.heading, rule.text)
        for rule in record.rules
        if rule.source_references == [old]
        and counts[rule.text] == 1
        and len(rule.passage_ids) == 1
        and (rule.passage_ids[0], rule.text) in links
    }
    affected = set()
    for section in base.sections:
        for row in section.statements:
            if old not in row.source_references:
                continue
            if (section.heading, row.text) in unchanged:
                row.source_references = [new]
            else:
                affected.add(section.heading)
    # Additional rules from the new source can be appended to any heading.
    # An unknown or cross-cutting decision still gets the ordinary full draft.
    return base.model_copy(
        update={
            "sections": [
                section
                if section.heading in affected
                else section.model_copy(update={"statements": []})
                for section in base.sections
            ]
        }
    )


async def revision_record(
    storage: ArtifactStorage, artifact_id: UUID, markdown: str, sources: SourceContext
) -> ContextRecord | None:
    """Read prior evidence only for the same artifact, objects and prepared sources."""
    record = await read_context_record(storage, artifact_id, markdown)
    return matching_record(record, sources)


def matching_record(
    record: ContextRecord | None, sources: SourceContext
) -> ContextRecord | None:
    """Reuse a semantic verdict only for the exact original inputs."""
    if record and record.fingerprint == context_fingerprint(sources):
        with suppress(InvalidInventoryEvidence):
            validate_inventory(sources.sources, record.inventory)
            return record
    return None


async def revision_inventory(
    storage: ArtifactStorage, artifact_id: UUID, markdown: str, sources: SourceContext
) -> list[SourceInventoryItem]:
    """Recover verified source quotes omitted from the human-readable package."""
    record = await revision_record(storage, artifact_id, markdown, sources)
    return record.inventory if record else []
