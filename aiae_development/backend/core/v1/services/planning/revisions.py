"""Patch the saved task graph for both validation and review findings.

Narrow evidence for mechanical links and test setup. Validate the merged graph
before accepting a patch.
"""

import json
import re
from collections import Counter
from dataclasses import replace

from pydantic import ValidationError

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.planning.feedback import (
    BOUNDARY_FEEDBACK,
    CONTROL_FEEDBACK,
    TASK_LINK_FEEDBACK,
)
from core.v1.services.planning.schemas import (
    ImplementationTask,
    ObligationRevision,
    PlanningObligations,
    SetupRevision,
    TaskCriterionAddition,
    TaskPlan,
    TaskPlanRevision,
    TestPrerequisites,
    task_coverage,
)
from core.v1.services.prototype.validation import invalid
from core.v1.services.requirements.case_baseline import (
    case_sections,
    execution_controls,
)


def obligation_revision_request(
    request: AIRequest, ledger: PlanningObligations, feedback: list[str]
) -> AIRequest:
    """Keep the approved evidence and identify the exact rows to patch."""
    indexed = {i: row.model_dump() for i, row in enumerate(ledger.criteria)}
    return replace(
        request,
        response_schema=ObligationRevision,
        prompt_version=request.prompt_version + "-criteria-patch-v1",
        messages=(
            *request.messages,
            AIMessage(
                "assistant",
                json.dumps(indexed, ensure_ascii=False, separators=(",", ":")),
            ),
            AIMessage(
                "user",
                render_prompt(
                    "implementation_plan/drafting_messages",
                    "repair_obligations",
                    feedback="\n".join(dict.fromkeys(feedback)),
                ),
            ),
        ),
    )


def apply_obligation_revision(
    ledger: PlanningObligations, patch: ObligationRevision
) -> PlanningObligations:
    """Apply edits atomically in original order before full source validation."""
    rows = ledger.criteria.copy()
    indices = [edit.index for edit in patch.replacements] + patch.remove_indices
    if len(set(indices)) != len(indices) or any(
        i not in range(len(rows)) for i in indices
    ):
        invalid("Use each existing criterion index at most once.")
    for edit in patch.replacements:
        rows[edit.index] = edit.criterion
    for index in sorted(patch.remove_indices, reverse=True):
        del rows[index]
    rows.extend(patch.additions)
    if not rows or rows == ledger.criteria:
        invalid("Correct the affected criteria and keep a nonempty ledger.")
    return PlanningObligations(criteria=rows)


def _control_ids(notes: list[str]) -> set[str]:
    """Extract control identifiers from the latest planning feedback."""
    for note in reversed(notes):
        if note.startswith(CONTROL_FEEDBACK):
            return set(re.findall(r"(?m)^(TC-\d{3,}): ", note))
        if not note.startswith("Invalid setup patch"):
            break
    return set()


def _setup_data(source: AISource, requested: set[str]) -> AISource:
    """Keep the physical rows and their indices but only the relevant case setups."""
    from core.v1.services.delivery_stages.fixture_repair import fixture_projection
    from core.v1.services.delivery_stages.schemas import CaseFixture, SyntheticDataset

    if source.category == "planning_fixture_index":
        index = json.loads(source.content)
        selected = [
            row for row in index["scenario_coverage"] if row["test_id"] in requested
        ]
        if {row["test_id"] for row in selected} != requested:
            return source
        index["scenario_coverage"] = selected
        return replace(
            source,
            content=json.dumps(index, ensure_ascii=False, separators=(",", ":")),
            cacheable=False,
        )

    try:
        dataset = SyntheticDataset.model_validate_json(source.content)
    except ValidationError:
        return source
    known = {
        case.test_id
        for case in dataset.scenario_coverage
        if isinstance(case, CaseFixture)
    }
    if not requested <= known:
        return source
    return replace(
        source, content=fixture_projection(dataset, requested, set()), cacheable=False
    )


def _control_sources(
    sources: tuple[AISource, ...], requested: set[str]
) -> tuple[AISource, ...]:
    """Keep approved control cases, technical constraints and fixture evidence."""
    baseline = next((s for s in sources if s.category == "test_case_baseline"), None)
    if baseline is None or not isinstance(baseline.content, str):
        return sources
    cases = case_sections(baseline.content)
    controls = execution_controls(cases) & requested
    if not controls:
        return sources
    text = "\n".join(body for key, body in cases.items() if key in controls)
    keep = {
        "requirement_baseline",
        "architecture_design",
        "planning_fixture_checks",
        "test_case_baseline",
    }
    selected = []
    for source in sources:
        if source is baseline:
            selected.append(replace(source, content=text, cacheable=False))
        elif source.category in {"synthetic_dataset", "planning_fixture_index"}:
            selected.append(_setup_data(source, requested))
        elif source.category in keep:
            selected.append(source)
    return tuple(sorted(selected, key=lambda s: not s.cacheable))


def _task_snapshot(candidate: TaskPlan, sources: tuple[AISource, ...]) -> str:
    """Factor repeated quotes into existing ledger references for lossless repairs."""
    ledgers = [s.content for s in sources if s.category == "planning_obligations"]
    if len(ledgers) != 1:
        return candidate.model_dump_json()
    try:
        groups = json.loads(ledgers[0])
        refs = {}
        for group in groups:
            for ref, text in group["outcomes"].items():
                if not re.fullmatch(r"OBL-\d+", ref) or ref in refs:
                    return candidate.model_dump_json()
                refs[ref] = (group["requirement_id"], group["source_quote"], text)
        lookup = {link: key for key, link in refs.items()}
    except ValueError, TypeError, KeyError, AttributeError:
        return candidate.model_dump_json()
    if len(lookup) != len(refs):
        return candidate.model_dump_json()

    snapshot = candidate.model_dump()
    if candidate.coverage == task_coverage(candidate.tasks):
        del snapshot["coverage"]
    for task in snapshot["tasks"]:
        texts, ids = [], []
        owners = set()
        for row in task["source_criteria"]:
            owner = (row["requirement_id"], row["source_quote"])
            owners.add(owner)
            for text in row["acceptance_criteria"]:
                texts.append(text)
                ids.append(lookup.get((*owner, text)))
        # Expansion groups by owner and removes duplicates, so require the
        # exact same grouping and ordering before eliding any evidence.
        if (
            texts == task["acceptance_criteria"]
            and len(set(texts)) == len(texts)
            and len(owners) == len(task["source_criteria"])
            and all(ids)
        ):
            task["acceptance_criteria"] = ids
            task["source_criteria"] = []
    return json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))


def task_revision_request(
    request: AIRequest, candidate: TaskPlan, notes: list[str]
) -> AIRequest:
    """Keep full evidence for semantic changes and scope link-only repairs."""
    sources = request.sources
    requested = _control_ids(notes)
    if notes and notes[-1].startswith(TASK_LINK_FEEDBACK):
        notes = notes[-1:]
        # Exact criteria, ownership and dependency checks need only
        # the task graph, approved requirements and outcome ledger.
        sources = tuple(
            s
            for s in sources
            if s.category in {"requirement_baseline", "planning_obligations"}
        )
    elif notes and notes[-1].startswith(BOUNDARY_FEEDBACK):
        # Correct the task graph against executable cases. The global review
        # still sees the original evidence and every new dependency.
        notes = notes[-1:]
        sources = tuple(
            s
            for s in sources
            if s.category
            in {
                "requirement_baseline",
                "planning_obligations",
                "test_case_baseline",
                "planning_fixture_checks",
                "architecture_design",
                "html_prototype",
            }
        )
    elif requested:
        sources = _control_sources(sources, requested)
        # A later audit replaces the set of missing controls. Older requests
        # can contain different IDs and must not be repeated after a failed edit.
        start = max(
            i for i, note in enumerate(notes) if note.startswith(CONTROL_FEEDBACK)
        )
        notes = notes[start:]
        prefix = render_prompt(
            "implementation_plan/drafting_messages", "execution_controls", cases="{}"
        ).partition("{}")[0]
        messages = (
            *(m for m in request.messages if not m.text.startswith(prefix)),
            AIMessage(
                role="user",
                text=render_prompt(
                    "implementation_plan/drafting_messages",
                    "execution_controls",
                    cases=", ".join(sorted(requested)),
                ),
            ),
        )
        snapshot = candidate.model_dump_json(
            include={
                "tasks": {
                    "__all__": {
                        "task_id",
                        "title",
                        "description",
                        "requirement_ids",
                        "depends_on",
                        "blockers",
                    }
                }
            }
        )
    if not requested:
        messages = request.messages
        if target := request.owner_patch_target:
            task = next(
                (task for task in candidate.tasks if task.task_id == target), None
            )
            if task is None:
                invalid("The selected task is missing from the saved plan.")
            # Other tasks remain read-only dependency candidates. The full
            # graph still passes dependency, coverage and test placement checks.
            snapshot = json.dumps(
                {
                    "selected_task": task.model_dump(),
                    "dependencies": [
                        {
                            "task_id": t.task_id,
                            "title": t.title,
                            "depends_on": t.depends_on,
                            "requirement_ids": t.requirement_ids,
                        }
                        for t in candidate.tasks
                        if t.task_id != target
                    ],
                },
                ensure_ascii=False,
                separators=(",", ":"),
            )
            notes = [
                *notes,
                f"Edit only {target}. Preserve other tasks and plan-level fields.",
            ]
        else:
            snapshot = _task_snapshot(candidate, sources)
    instruction = (
        load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        if requested
        else request.system_instruction
    )
    return replace(
        request,
        system_instruction=instruction,
        sources=sources,
        thinking_level="low" if requested else request.thinking_level,
        response_schema=SetupRevision if requested else TaskPlanRevision,
        messages=(
            *messages,
            AIMessage(role="assistant", text=snapshot),
            AIMessage(
                role="user",
                text=render_prompt(
                    "implementation_plan/drafting_messages",
                    "repair_setup" if requested else "repair_tasks",
                    findings="\n".join(dict.fromkeys(notes)),
                ),
            ),
        ),
    )


def _setup_revision(
    candidate: TaskPlan, revision: SetupRevision, requested: set[str]
) -> TaskPlanRevision:
    """Append only requested controls. Keep the approved task descriptions intact."""
    tasks = {task.task_id: task for task in candidate.tasks}
    patches = {}
    seen = set()
    for edit in revision.controls:
        key = (edit.task_id, edit.test_id)
        setup = (
            " ".join(edit.setup.split())
            .removeprefix(f"Test control {edit.test_id}: ")
            .strip()
        )
        if edit.task_id not in tasks:
            invalid(f"Invalid setup patch. Unknown owning task {edit.task_id}.")
        if edit.test_id not in requested:
            invalid(
                f"Invalid setup patch. Only return controls for {sorted(requested)}."
            )
        if key in seen or not setup or "Test control TC-" in setup:
            invalid("Invalid setup patch. Use each task and requested case pair once.")
        seen.add(key)
        previous = patches.get(edit.task_id, tasks[edit.task_id])
        line = f"Test control {edit.test_id}: {setup}"
        if line not in previous.description.splitlines():
            patches[edit.task_id] = previous.model_copy(
                update={"description": previous.description.rstrip() + "\n" + line}
            )
    decisions = [*candidate.open_decisions, *revision.open_decisions]
    if not patches and set(decisions) == set(candidate.open_decisions):
        invalid("Invalid setup patch. Supply a missing control or a new decision.")
    return TaskPlanRevision(
        tasks=list(patches.values()),
        remove_task_ids=[],
        open_decisions=list(dict.fromkeys(decisions)),
    )


def _add_task_criterion(
    original: ImplementationTask,
    task: ImplementationTask,
    addition: TaskCriterionAddition,
) -> ImplementationTask:
    """Keep the quoted obligation and extend its testable controls on a private copy."""
    index = addition.criterion_index
    text = addition.criterion.strip()
    if (
        index >= len(original.acceptance_criteria)
        or not text
        or re.fullmatch(r"OBL-\d+", text)
    ):
        invalid("Supply a valid original criterion index and a new observable check.")
    anchor = original.acceptance_criteria[index]
    links = [c for c in original.source_criteria if anchor in c.acceptance_criteria]
    if (
        len(links) != 1
        or links[0].requirement_id not in task.requirement_ids
        or text in task.acceptance_criteria
    ):
        invalid("Extend a uniquely linked outcome once under its original requirement.")
    source = links[0]
    updated = task.model_copy(deep=True)
    row = next(
        (
            c
            for c in updated.source_criteria
            if (c.requirement_id, c.source_quote)
            == (source.requirement_id, source.source_quote)
            and anchor in c.acceptance_criteria
        ),
        None,
    )
    if row is None:
        row = source.model_copy(update={"acceptance_criteria": [anchor]})
        updated.source_criteria.append(row)
    # A simultaneous replacement may still contain compact OBL references.
    # Normal expansion resolves them and deduplicates the exact original text.
    for criterion in (anchor, text):
        if criterion not in row.acceptance_criteria:
            row.acceptance_criteria.append(criterion)
        if criterion not in updated.acceptance_criteria:
            updated.acceptance_criteria.append(criterion)
    return updated


def apply_task_revision(
    candidate: TaskPlan,
    revision: TaskPlanRevision | SetupRevision,
    feedback: list[str] | None = None,
    *,
    target: str | None = None,
) -> TaskPlan:
    """Preserve existing task order and validate the merged plan as a whole."""
    if isinstance(revision, SetupRevision):
        revision = _setup_revision(candidate, revision, _control_ids(feedback or []))
    if target and (
        target not in {t.task_id for t in candidate.tasks}
        or revision.remove_task_ids
        or any(t.task_id != target for t in revision.tasks)
        or any(edit.task_id != target for edit in revision.criterion_additions)
        or any(
            value is not None and value != getattr(candidate, field)
            for field, value in (
                ("title", revision.title),
                ("summary", revision.summary),
                ("open_decisions", revision.open_decisions),
                ("coverage", revision.coverage),
            )
        )
    ):
        invalid(
            f"Only replace or extend {target}; preserve the plan and all other tasks."
        )
    tasks = {task.task_id: task for task in candidate.tasks}
    duplicates = {
        key
        for key, count in Counter(t.task_id for t in candidate.tasks).items()
        if count > 1
    }
    removed = set(revision.remove_task_ids)
    replacements = {task.task_id: task for task in revision.tasks}
    if (
        duplicates - removed - replacements.keys()
        or removed - tasks.keys()
        or removed & replacements.keys()
        or len(replacements) != len(revision.tasks)
    ):
        invalid(
            "Replace duplicate task IDs explicitly. Remove only existing "
            "tasks and supply each replacement once, without also deleting it."
        )
    original = tasks.copy()
    tasks.update(replacements)
    for addition in revision.criterion_additions:
        key = addition.task_id
        if key not in original or key in removed or key in duplicates:
            invalid("Extend only an existing, unambiguous task retained in the plan.")
        tasks[key] = _add_task_criterion(original[key], tasks[key], addition)
    edits = revision.model_dump(
        exclude_none=True, exclude={"remove_task_ids", "criterion_additions"}
    )
    edits["tasks"] = [task for key, task in tasks.items() if key not in removed]
    if revision.coverage is None:
        # Keep historical notes on unchanged links. Rebuild only changed owners.
        prior = {row.requirement_id: row for row in candidate.coverage}
        renamed = {
            task.task_id
            for task in candidate.tasks
            if tasks[task.task_id].title != task.title
        }
        coverage = task_coverage(edits["tasks"])
        edits["coverage"] = [
            old
            if (old := prior.get(row.requirement_id))
            and old.task_ids == row.task_ids
            and not renamed.intersection(row.task_ids)
            else row
            for row in coverage
        ]
    merged = TaskPlan.model_validate({**candidate.model_dump(), **edits})
    if merged == candidate:
        invalid("No changes made. Correct the rejected items in the saved draft.")
    return merged


def prerequisite_patch_request(
    request: AIRequest, candidate: TestPrerequisites, detail: str
) -> AIRequest | None:
    """Keep accepted rows locally when every defect identifies a specific test."""
    lines = detail.splitlines()
    targets = {line.partition(":")[0] for line in lines}
    if not targets or not all(re.fullmatch(r"TC-\d{3,}", key) for key in targets):
        return None
    source = next(s for s in request.sources if s.category == "test_case_baseline")
    sections = case_sections(str(source.content))
    if not targets < sections.keys():
        return None
    body = "".join(section for key, section in sections.items() if key in targets)
    subset = replace(source, content=body, cacheable=False)
    previous = TestPrerequisites(
        cases=[case for case in candidate.cases if case.test_id in targets]
    )
    reordered = tuple(
        sorted(
            (subset if s is source else s for s in request.sources),
            key=lambda s: not s.cacheable,
        )
    )
    return replace(
        request,
        prompt_version=request.prompt_version + "-patch",
        sources=reordered,
        messages=(
            *request.messages,
            AIMessage(role="assistant", text=previous.model_dump_json()),
            AIMessage(role="user", text=detail),
        ),
    )


def merge_prerequisite_patch(
    request: AIRequest, candidate: TestPrerequisites, patch: TestPrerequisites
) -> TestPrerequisites:
    """Replace only requested rows and validate the full audit in the caller."""
    source = next(s for s in request.sources if s.category == "test_case_baseline")
    targets = case_sections(str(source.content))
    if any(case.test_id not in targets for case in patch.cases):
        return candidate
    rows = [case for case in candidate.cases if case.test_id not in targets]
    return TestPrerequisites(
        cases=sorted([*rows, *patch.cases], key=lambda c: c.test_id)
    )
