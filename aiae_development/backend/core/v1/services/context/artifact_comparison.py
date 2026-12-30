"""Resolve and compare saved lifecycle revisions without guessing from chat history.

Each response identifies the saved versions used for the comparison.
"""

import json
import re
from collections.abc import Iterator
from difflib import SequenceMatcher
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.context.chat_changes import is_redraw_request
from core.v1.services.context.package_revision import saved_package
from core.v1.services.context.source_references import markdown_reference
from core.v1.services.lifecycle.evidence_queries import latest_artifact_object
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.storage.artifact_storage import ArtifactStorage
from model.database.v1 import Approval, Artifact, ArtifactObject
from utils.v1.enum import ApprovalStatus, ArtifactScanStatus, ArtifactStorageStatus
from utils.v1.errors import ConflictError

# Match user-facing names as well as familiar names used in earlier review screens.
ARTIFACTS = {
    "understanding": ("Saved Understanding", "understanding"),
    "context_package": ("Context review", "context package", "context"),
    "requirement_baseline": (
        "Business requirements",
        "requirements",
        "requirement baseline",
    ),
    "data_source_catalog": ("Data sources", "source catalog", "sources"),
    "data_mapping_feasibility": ("Field mapping", "data mapping"),
    "data_flow_design": ("Data flow", "dataflow"),
    "entity_relationship_design": (
        "ER diagram",
        "data model",
        "erd",
        "entity relationship",
    ),
    "architecture_design": ("Architecture", "solution design", "ai architecture"),
    "test_case_baseline": ("Test cases", "test case", "test plan"),
    "html_prototype": ("Interactive prototype", "prototype"),
    "synthetic_dataset": (
        "Synthetic test data",
        "synthetic data",
        "dataset",
        "test data",
    ),
    "implementation_plan": ("Implementation plan", "build plan", "planning"),
    "build_candidate": ("Code build", "build candidate", "build", "source code"),
    "final_test_report": (
        "Application testing",
        "final test report",
        "final tests",
        "handover",
    ),
}
_STAGE_KIND = {
    "context": "context_package",
    "requirements": "requirement_baseline",
    "solution_design": "architecture_design",
    "test_cases": "test_case_baseline",
    "interactive_prototype": "html_prototype",
    "synthetic_data": "synthetic_dataset",
    "planning": "implementation_plan",
    "build": "build_candidate",
    "test": "final_test_report",
    "uat": "final_test_report",
}
_VERSION = re.compile(
    r"\b(?:versions?|revisions?|v)\s*\.?\s*([1-9][0-9]{0,8})\b|\b(latest|previous|prior)\b"
)
_COMPARES = re.compile(
    r"\b(?:diff|differ(?:s|ed|ing|en\w*)?|compar\w*|cmpar\w*|versus|vs|changed|"
    r"why was (?:the )?(?:(?:new|latest|this) )?(?:version|revision|v)\s*\d*\s+created|"
    r"(?:changes|additions|updates)(?: (?:were )?made)? (?:in|from|between|since)|"
    r"(?:added|removed|new) (?:in|to|from))\b"
)
_MUTATES = re.compile(
    r"^\s*(?:(?:can|could|would) you\s+)?(?:please\s+)?"
    r"(?:update|apply|replace|add|remove|create|fix|change|revise|delete)\b"
)
_BASELINE = re.compile(
    r"\b(?:from|since|compared (?:to|with)|vs|versus)\s+(?:the\s+)?$"
)
_METADATA = {"created_at", "updated_at", "generated_at", "prompt_version", "inputs"}
_IDENTITIES = (
    "id",
    "step_id",
    "task_id",
    "screen_id",
    "test_id",
    "entity_id",
    "field_id",
    "path",
    "name",
    "title",
)


def task_lookup(message: str) -> str | None:
    """Resolve an explicit task reference by its ID, independent of row order."""
    if not re.match(
        r"^\s*(?:where\b|what happened to\b|why (?:is|can|was)\b|"
        r"(?:i )?(?:can['’]?t|cannot|cnt) (?:see|find)\b|(?:show|find|locate)\b)",
        message,
        re.I,
    ):
        return None
    ids = re.findall(r"\btask[-\s]*([0-9]{1,9})\b", message, re.I)
    if len(ids) != 1:
        return None
    return f"TASK-{int(ids[0]):03d}"


async def locate_plan_task(
    session: AsyncSession,
    storage: ArtifactStorage,
    system_id: UUID,
    version_id: UUID,
    artifact_id: UUID,
    task_id: str,
) -> str:
    """Answer from the exact visible plan, including gaps in its task IDs."""
    record = await latest_artifact_object(
        session, system_id, version_id, "implementation_plan"
    )
    if (
        not record
        or record[0].id != artifact_id
        or record[0].scan_status != ArtifactScanStatus.CLEAN
        or record[1].storage_status != ArtifactStorageStatus.AVAILABLE
    ):
        return "Open the latest Implementation plan to check this task."
    artifact, stored = record
    revision = artifact.artifact_revision
    source = markdown_reference(
        f"Implementation plan · Version {revision} | {artifact_id}"
    )
    await session.commit()
    raw = await ArtifactEvidenceService.read_verified(storage, stored)
    plan = PlanningBundle.model_validate_json(raw).plan
    tasks = {task.task_id: task for task in plan.tasks}
    if task := tasks.get(task_id):
        row = list(tasks).index(task_id) + 1
        answer = f"{task_id} is on row {row}, **{_short(task.title, 240)}**."
    else:
        answer = f"{task_id} is absent from this version."
        number = int(task_id[5:])
        if 1 <= number <= len(plan.tasks):
            row_task = plan.tasks[number - 1]
            title = _short(row_task.title, 240)
            answer += f" Row {number} is {row_task.task_id}, **{title}**."
        requirement = f"REQ-{task_id[5:]}"
        for coverage in plan.coverage:
            if coverage.requirement_id == requirement:
                answer += (
                    f"\n\n{requirement} is covered by {', '.join(coverage.task_ids)}."
                )
                break
    return f"{answer}\n\n{source}"


def comparison_request(
    message: str, stage: str, *, section: str | None = None
) -> tuple[list[str], list[int | str]] | None:
    """Recognize revision questions separately from commands that update artifacts."""
    if is_redraw_request(message):
        return None
    text = message.casefold()
    if not _COMPARES.search(text) or _MUTATES.match(text):
        return None
    versions = list(_VERSION.finditer(text))
    refs: list[int | str] = [
        int(match[1]) if match[1] else ("previous" if match[2] == "prior" else match[2])
        for match in versions
    ]
    # "Changes in v2" targets v2. "Changes since v2" uses v2 as the baseline.
    if (
        len(refs) == 1
        and refs[0] != "latest"
        and _BASELINE.search(text[: versions[0].start()])
    ):
        refs.append("latest")
    named = [
        (len(alias), kind, match.span())
        for kind, names in ARTIFACTS.items()
        for alias in (*names, kind.replace("_", " "))
        if (match := re.search(r"\b" + re.escape(alias.casefold()) + r"\b", text))
    ]
    matches = []
    for _, kind, (start, end) in sorted(named, reverse=True):
        if not any(start < stop and first < end for _, first, stop in matches):
            matches.append((kind, start, end))
    kinds = list(dict.fromkeys(kind for kind, _, _ in matches))
    if (
        not refs
        and not kinds
        and not re.search(r"\b(?:this|current|new) (?:version|revision)\b", text)
    ):
        return None
    if not refs and not re.search(
        r"\b(?:versions?|revisions?|diff|comp(?:are|arison))\b", text
    ):
        return None
    fallback = section if section in ARTIFACTS else _STAGE_KIND.get(stage)
    if not kinds and fallback:
        kinds = [fallback]
    return kinds, refs


async def _context_review_history(
    session: AsyncSession, earlier: Artifact, later: Artifact
) -> str:
    """Report the recorded decision without inferring that the request was fulfilled."""
    first, last = earlier.artifact_revision, later.artifact_revision
    if last == first + 1:
        decision = await session.scalar(
            select(Approval.id)
            .where(
                Approval.system_id == earlier.system_id,
                Approval.system_version_id == earlier.introduced_in_version_id,
                Approval.gate_key == "context",
                Approval.subject_type == "context_package",
                Approval.subject_id == earlier.id,
                Approval.status == ApprovalStatus.CHANGES_REQUESTED,
                Approval.decided_at <= later.uploaded_at,
            )
            .limit(1)
        )
        if decision is not None:
            return f"A reviewer requested changes to v{first} before v{last} was saved."
    return f"I couldn’t verify why v{last} was created from these two versions."


async def compare_saved(
    session: AsyncSession,
    storage: ArtifactStorage,
    system_id: UUID,
    version_id: UUID,
    kinds: list[str],
    refs: list[int | str],
    *,
    explain: bool = False,
) -> str:
    """Compare two visible, checksum-verified snapshots scoped to the project."""
    if len(kinds) != 1 or len(refs) > 2:
        return (
            "Name one saved output and up to two versions to compare. "
            "For example, “Compare Data flow v1 and v3.”"
        )
    kind = kinds[0]
    label = ARTIFACTS[kind][0]
    latest_object = (
        select(ArtifactObject.id)
        .where(ArtifactObject.artifact_id == Artifact.id)
        .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
        .limit(1)
        .correlate(Artifact)
        .scalar_subquery()
    )
    rows = (
        await session.execute(
            select(Artifact, ArtifactObject)
            .outerjoin(ArtifactObject, ArtifactObject.id == latest_object)
            .where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind == kind,
            )
            .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
        )
    ).all()
    versions = {}
    for artifact, stored in rows:
        versions.setdefault(artifact.artifact_revision, (artifact, stored))
    if len(versions) < 2:
        return (
            f"{label} needs two saved versions to compare. "
            f"This project has {len(versions)}."
        )
    latest, previous = list(versions)[:2]
    if not refs:
        refs = [previous, latest]
    elif len(refs) == 1:
        target = {"latest": latest, "previous": previous}.get(refs[0], refs[0])
        prior = next((revision for revision in versions if revision < target), None)
        refs = [prior, target]
    resolved = [{"latest": latest, "previous": previous}.get(ref, ref) for ref in refs]
    if any(revision not in versions for revision in resolved):
        available = ", ".join(f"v{revision}" for revision in list(versions)[:12])
        return (
            f"I can’t compare those {label} revisions. "
            f"Saved versions in this project: {available}."
        )
    if resolved[0] == resolved[1]:
        return (
            f"Both references point to {label} v{resolved[0]}. "
            "Choose two different versions."
        )
    first, last = sorted(resolved)
    selected = [versions[first], versions[last]]
    citations = " ".join(
        markdown_reference(f"{label} · Version {revision} | {artifact.id}")
        for revision, (artifact, _) in zip((first, last), selected, strict=True)
    )

    def response(body: str) -> str:
        """Attach both version references to the comparison."""
        return f"## {label} · v{first} → v{last}\n\n{body}\n\nSources: {citations}"

    if any(
        stored is None
        or artifact.scan_status != ArtifactScanStatus.CLEAN
        or stored.storage_status != ArtifactStorageStatus.AVAILABLE
        for artifact, stored in selected
    ):
        return response("One version is no longer available to compare.")
    history = ""
    if explain and kind == "context_package":
        history = await _context_review_history(session, selected[0][0], selected[1][0])
    await session.commit()
    try:
        before, after = [
            (await ArtifactEvidenceService.read_verified(storage, stored)).decode(
                "utf-8"
            )
            for _, stored in selected
        ]
    except ConflictError, UnicodeError, FileNotFoundError:
        return response("One version could not be read and verified.")
    changes = describe_changes(before, after, kind=kind)
    return response(f"{history}\n\n{changes}" if history else changes)


def _short(value: object, limit: int = 115) -> str:
    """Format one value for display on a single line."""
    text = " ".join(str(value).split())
    # A value stays on one line and cannot manufacture a citation or reply block.
    text = text.replace("[", "(").replace("]", ")").replace("`", "'")
    return text[: limit - 1] + "…" if len(text) > limit else text


def _records(value: list) -> dict | None:
    """Index records when each row has a unique stable key."""
    for key in _IDENTITIES:
        if all(
            isinstance(row, dict) and isinstance(row.get(key), str) for row in value
        ):
            keyed = {row[key]: row for row in value}
            if len(keyed) == len(value):
                return keyed
    return None


def _describe(before: object, after: object, path: str = "") -> Iterator[str]:
    """Yield field changes between the two stored values."""
    if before == after:
        return
    if isinstance(before, dict) and isinstance(after, dict):
        for key in dict.fromkeys((*after, *before)):
            if not path and key in _METADATA:
                continue
            name = (
                f"{path} · {key.replace('_', ' ')}" if path else key.replace("_", " ")
            )
            if key not in before or key not in after:
                action = "Added" if key in after else "Removed"
                yield f"{action} {_short(name)}."
            else:
                yield from _describe(before[key], after[key], name)
    elif isinstance(before, list) and isinstance(after, list):
        left, right = _records(before), _records(after)
        if left is not None and right is not None:
            for key in dict.fromkeys((*right, *left)):
                if key in left and key in right:
                    continue
                item = right.get(key) or left[key]
                name = item.get("name") or item.get("title") or item.get("path") or key
                yield f"{'Added' if key in right else 'Removed'} {_short(name)}."
            for key, item in right.items():
                if key in left:
                    name = (
                        item.get("name") or item.get("title") or item.get("path") or key
                    )
                    yield from _describe(left[key], item, f"{path} · {name}")
            if left == right:
                yield f"Reordered {_short(path)}."
        elif all(isinstance(item, str) for item in [*before, *after]):
            if set(before) == set(after):
                yield f"Changed the order or repetitions in {_short(path)}."
            else:
                for item in after:
                    if item not in before:
                        yield f"{_short(path)} now includes {_short(item, 180)}"
                for item in before:
                    if item not in after:
                        yield f"{_short(path)} no longer includes {_short(item, 180)}"
        else:
            yield f"Updated {_short(path)} ({len(before)} → {len(after)} entries)."
    elif (
        isinstance(before, str)
        and isinstance(after, str)
        and (max(len(before), len(after)) > 320 or "\n" in before or "\n" in after)
    ):
        label = _short(path or "Content")
        if max(len(before), len(after)) > 30000:
            yield f"Updated {label}."
            return
        words = before.split(), after.split()
        for action, i, j, k, end in SequenceMatcher(
            None, *words, autojunk=True
        ).get_opcodes():
            if action != "equal":
                old, new = (
                    _short(" ".join(words[0][i:j]), 140),
                    _short(" ".join(words[1][k:end]), 140),
                )
                if old and new:
                    yield f"{label}: {old} → {new}"
                elif old or new:
                    yield f"{label}: {'added ' + new if new else 'removed ' + old}"
        if words[0] == words[1]:
            yield f"Updated {label} formatting."
    else:
        yield f"{_short(path or 'Value')}: {_short(before)} → {_short(after)}."


def _context_statements(markdown: str) -> dict[str, list[str]] | None:
    """Resolve compact citations before comparing the actual statements."""
    try:
        package = saved_package(markdown)
    except ValueError:
        # An older saved statement can predate the current permission schema.
        return None
    if not package:
        return None
    return {
        section.heading: [
            f"{item.classification.replace('_', ' ')}: {item.text}"
            for item in section.statements
        ]
        for section in package.sections
    }


def _summary(left: object, right: object) -> str:
    """Keep the chat response bounded even for large revisions."""
    items = []
    for detail in _describe(left, right):
        if len(items) == 12:
            items.append("More changes are available in the linked versions.")
            break
        items.append(detail)
    return "\n".join(f"- {item}" for item in items) or "No content changes were found."


def describe_changes(before: str, after: str, *, kind: str = "") -> str:
    """Use stable record identifiers and headings rather than dumping raw JSON."""
    if before == after:
        return "The saved contents are identical."
    if kind == "context_package":
        left, right = _context_statements(before), _context_statements(after)
        if left is not None and right is not None:
            if left == right:
                return (
                    "No Context statements or classifications changed. The differences "
                    "are limited to source references, formatting or section order."
                )
            # Show the actual statements even for wholly new or removed sections.
            for heading in dict.fromkeys((*left, *right)):
                left.setdefault(heading, [])
                right.setdefault(heading, [])
            return _summary(left, right)
        # Unstructured legacy documents still support heading-based comparisons.
        citation = re.compile(r" \[(?:source \d+|[^\n\]]+ \| [0-9a-f-]{36})\]")
        before, after = (
            citation.sub("", text.partition("\n## Source register\n")[0])
            for text in (before, after)
        )
        if before == after:
            return "Only the source references or register changed."
    try:
        left, right = json.loads(before), json.loads(after)
    except json.JSONDecodeError:
        split = re.compile(r"(?m)^(#{1,6} [^\n]+)\n")
        left_parts, right_parts = split.split(before), split.split(after)
        if len(left_parts) == len(right_parts) == 1:
            return "The document text changed. Open both saved versions to inspect it."
        left = dict(zip(left_parts[1::2], left_parts[2::2], strict=True))
        right = dict(zip(right_parts[1::2], right_parts[2::2], strict=True))
        if left_parts[0] != right_parts[0]:
            left["Introduction"], right["Introduction"] = left_parts[0], right_parts[0]
    return _summary(left, right)
