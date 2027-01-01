"""Repair large, case-owned fixture failures against one immutable seed.

Partition independent corrections by test case so concurrent repairs share
the same source data and can be checked together before publication.
"""

import json
import re
from dataclasses import dataclass, replace
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    request_digest,
)
from core.v1.services.agents.runtime.draft_groups import (
    read_draft,
    repair_groups,
    save_draft,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import (
    StructuredOutput,
    TestCaseBaselineOutput,
)
from core.v1.services.data_design.evidence import (
    design_prompt_sources,
    entity_projection,
    packed_evidence,
)
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.fixture_repair import (
    FixtureCatalogDraft,
    InvalidFixtureRevisionError,
    SyntheticDatasetRevision,
    _repair_sources,
    apply_fixture_revision,
    fixture_errors,
    fixture_review_targets,
    fixture_revision_request,
    named_record_message,
    normalize_fixture_blanks,
    numbered_catalog,
)
from core.v1.services.delivery_stages.fixture_review import (
    REVIEW_BATCH_SIZE,
    EarlyFixtureReviews,
    _balanced_groups,
)
from core.v1.services.delivery_stages.schemas import CaseFixture, SyntheticDataset
from core.v1.services.requirements.baseline_contract import (
    compact_scenario_rows,
    saved_cases,
)
from core.v1.services.requirements.case_baseline import case_sections
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ProviderUnavailableError


class FixtureSetups(StructuredOutput):
    """Case writers may select existing records or supply executable inputs."""

    scenario_coverage: list[CaseFixture]


class TableAssignment(StructuredOutput):
    """Reserve keys and links before concurrent table generation."""

    entity_id: str
    test_ids: list[str]
    records: list[str]


class FixtureDirectory(StructuredOutput):
    """Shared record identities for a large generated seed."""

    title: str
    tables: list[TableAssignment]
    limitations: list[str]


def _correct_group(request: AIRequest, error: ProviderUnavailableError) -> AIRequest:
    """Retry only this group's assignment with its specific validation failure."""
    return replace(
        request,
        recovery=True,
        messages=(
            *request.messages[:-1],
            AIMessage("user", getattr(error, "detail", error.message)),
            *request.messages[-1:],
        ),
    )


def _table_evidence(
    sources: tuple[AISource, ...],
    model: EntityRelationshipDesign,
    groups: list[list[str]],
) -> list[tuple[AISource, ...]]:
    """Verify the shared ER once and retain assigned tables and linked keys.

    The directory and setup writers still see the complete ER. Do not narrow a
    legacy, unresolved or differently serialized source using a separate model.
    """
    er = [s for s in sources if s.category == "entity_relationship_design"]
    if len(er) != 1 or model.mapping_blockers or model.unresolved_questions:
        return [sources] * len(groups)
    original = replace(er[0], content=model.model_dump_json())
    if er[0] != original and er[0] != design_prompt_sources((original,))[0]:
        return [sources] * len(groups)
    size = len(er[0].content.encode())
    result = []
    for group in groups:
        try:
            projection = entity_projection(model, set(group))
        except ValueError:
            result.append(sources)
            continue
        compact = design_prompt_sources(
            (replace(original, content=projection.model_dump_json(), cacheable=False),)
        )[0]
        if len(compact.content.encode()) >= size:
            result.append(sources)
        else:
            result.append(tuple(compact if item is er[0] else item for item in sources))
    return result


async def draft_catalog_groups(
    provider: AIProvider,
    request: AIRequest,
    model: EntityRelationshipDesign,
    usage: list[AIResult],
    storage: ArtifactStorage | None,
    scope: str,
) -> SyntheticDataset:
    """Plan keys once, write disjoint tables concurrently and restore ER order."""
    plan_request = replace(
        request,
        system_instruction=render_prompt(
            "synthetic_test_data/fixture_messages", "record_directory"
        ),
        response_schema=FixtureDirectory,
        messages=request.messages,
        prompt_version=request.prompt_version + "-directory",
    )
    digest = request_digest(
        plan_request, provider, scope=scope, cases=request.fixture_case_ids
    )
    key_plan = f"repair-groups/fixture-directory-{digest}.json"
    saved = (
        await read_draft(storage, key_plan, plan_request) if storage and scope else None
    )
    result = saved or await provider.generate(plan_request)
    usage.append(result)
    plan = FixtureDirectory.model_validate(result.output)
    entities = [e.entity_id for e in model.entities]
    owners = {t.entity_id: t for t in plan.tables}
    if (
        len(owners) != len(plan.tables)
        or owners.keys() != set(entities)
        or any(
            not set(t.test_ids) <= set(request.fixture_case_ids) for t in plan.tables
        )
    ):
        if saved and storage:
            await storage.delete(key_plan)
        raise InvalidFixtureRevisionError(
            "Use each approved entity once and only assigned test IDs."
        )
    if storage and scope and not saved:
        await save_draft(storage, key_plan, plan)
    directory = plan.model_dump_json()
    groups: list[list[str]] = []
    weight = 0
    catalog_weight = max(REVIEW_BATCH_SIZE * 2, 16)
    for key in entities:
        size = max(len(owners[key].test_ids), len(owners[key].records), 1)
        if not groups or weight + size > catalog_weight or len(groups[-1]) >= 10:
            groups.append([])
            weight = 0
        groups[-1].append(key)
        weight += size
    requests = []
    evidence = _table_evidence(request.sources, model, groups)
    baseline = next(
        (s for s in request.sources if s.category == "test_case_baseline"), None
    )
    sections = case_sections(str(baseline.content)) if baseline else {}
    directory_source = AISource(
        uuid5(NAMESPACE_URL, "fixture-directory:" + directory),
        "fixture-directory.json",
        "fixture_directory",
        "application/json",
        directory,
    )
    for group, sources in zip(groups, evidence, strict=True):
        cases = {k for key in group for k in owners[key].test_ids}
        instruction = render_prompt(
            "synthetic_test_data/fixture_messages",
            "table_batch",
            assigned=json.dumps(group, separators=(",", ":")),
            directory="see attached fixture-directory.json source",
        )
        if cases:
            sources = _repair_sources(
                replace(request, sources=sources), cases, isolated=True
            )
        messages = (
            _named_records(request, sections, cases) if cases else request.messages
        )
        requests.append(
            replace(
                request,
                prompt_version=request.prompt_version + "-tables",
                sources=(directory_source, *sources),
                messages=(*messages, AIMessage("user", instruction)),
            )
        )
    assignments = dict(zip(requests, groups, strict=True))
    parts: dict[AIRequest, SyntheticDataset] = {}

    def check_tables(req: AIRequest, output: BaseModel) -> None:
        """Validate ownership before any table group can enter its checkpoint."""
        group = assignments[req]
        part = FixtureCatalogDraft.model_validate(output).materialize()
        if (
            part.origin != "generated"
            or len(part.tables) != len(group)
            or {t.entity_id for t in part.tables} != set(group)
        ):
            raise InvalidFixtureRevisionError("Generate exactly the assigned tables.")
        parts[req] = part

    results = await repair_groups(
        provider,
        requests,
        storage,
        scope,
        validate=check_tables,
        correct=_correct_group,
    )
    if storage and scope:
        await storage.delete(key_plan)
    usage.extend(results)
    tables = {}
    limits = list(plan.limitations)
    for req in requests:
        part = parts[req]
        tables.update({t.entity_id: t for t in part.tables})
        limits.extend(part.limitations)
    return SyntheticDataset(
        title=plan.title,
        tables=[tables[k] for k in entities],
        scenario_coverage=[],
        limitations=list(dict.fromkeys(limits)),
    )


def _setup_evidence(source: AISource) -> AISource:
    """Pack canonical executable cases only after selecting each writer's scope."""
    if source.category != "test_case_baseline" or not isinstance(source.content, str):
        return compact_scenario_rows(source, keep_headings=True)
    cases = list(saved_cases(source.content).values())
    if len(cases) < 2:
        return source
    try:
        rendered = RequirementsRenderer.test_cases(
            TestCaseBaselineOutput(cases=cases),
            {key for case in cases for key in case.requirement_ids},
            {key for case in cases for key in case.scenario_ids},
        )
    except ValueError, ProviderUnavailableError:
        return source
    # The selected baseline can omit its document title. Preserve every
    # other character, including any nonstandard controls or annotations.
    text = rendered.markdown
    if source.content.rstrip("\n") not in (
        text,
        text.removeprefix("# Acceptance Test Case Baseline\n\n"),
    ):
        return source
    drop = {"business_uat"} if any(case.business_uat for case in cases) else None
    compact = packed_evidence(
        [case.model_dump(mode="json", exclude=drop) for case in cases]
    )
    if len(compact.encode()) >= len(source.content.encode()):
        return source
    return replace(source, content=compact, media_type="application/json")


def _named_records(
    request: AIRequest, sections: dict[str, str], assigned: set[str]
) -> tuple[AIMessage, ...]:
    """Replace only the host-generated inventory, preserving owner messages."""
    # Credential validation loads the prototype package and this writer.
    from core.v1.services.delivery_stages.fixture_auth import seed_account_message

    if not assigned <= sections.keys():
        return request.messages
    local = {key: value for key, value in sections.items() if key in assigned}
    messages = list(request.messages)
    for render in (named_record_message, seed_account_message):
        inventory = render(sections)
        if inventory and inventory in messages:
            scoped = render(local)
            index = len(messages) - 1 - messages[::-1].index(inventory)
            messages[index : index + 1] = [scoped] if scoped else []
    totals_prefix = render_prompt(
        "synthetic_test_data/fixture_messages", "database_totals", totals="__SPLIT__"
    ).partition("__SPLIT__")[0]
    for i, msg in enumerate(messages):
        if msg.role == "user" and msg.text.startswith(totals_prefix):
            raw = msg.text.removeprefix(totals_prefix).strip()
            try:
                rows = json.loads(raw.split("\n", 1)[0])
            except ValueError:
                continue
            if isinstance(rows, list):
                scoped_rows = [
                    r
                    for r in rows
                    if isinstance(r, dict) and r.get("test_id") in assigned
                ]
                messages[i : i + 1] = (
                    [
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "synthetic_test_data/fixture_messages",
                                "database_totals",
                                totals=json.dumps(scoped_rows, ensure_ascii=False),
                            ),
                        )
                    ]
                    if scoped_rows
                    else []
                )
            break
    return tuple(messages)


async def draft_case_setups(
    provider: AIProvider,
    request: AIRequest,
    dataset: SyntheticDataset,
    model: EntityRelationshipDesign,
    required: set[str],
    usage: list[AIResult],
    storage: ArtifactStorage | None,
    scope: str,
    *,
    early: EarlyFixtureReviews | None = None,
    defer_named_repairs: bool = False,
) -> SyntheticDataset:
    """Freeze a validated catalog and merge case assignments in baseline order."""
    # The delivery validator loads the prototype package, which imports these writers.
    from core.v1.services.delivery_stages.validation import (
        missing_named_prerequisites,
        shared_fixture_keys,
        validate_dataset,
    )

    normalize_fixture_blanks(dataset, model)
    report = validate_dataset(dataset, model)
    if not report["ok"]:
        raise InvalidFixtureRevisionError(fixture_errors(report["errors"]))
    baseline = next(s for s in request.sources if s.category == "test_case_baseline")
    cases = case_sections(str(baseline.content))
    if cases.keys() != required:
        raise InvalidFixtureRevisionError("The executable case inventory has changed.")
    setups = {
        entry.test_id: entry
        for entry in dataset.scenario_coverage
        if isinstance(entry, CaseFixture)
    }
    if len(setups) != len(dataset.scenario_coverage) or not setups.keys() <= required:
        raise InvalidFixtureRevisionError(
            "Use distinct approved test IDs for partial setups."
        )
    catalog = numbered_catalog(dataset, setups=False)
    requests = []
    shared = (
        shared_fixture_keys(cases, dataset, model)
        if len(cases) > REVIEW_BATCH_SIZE or setups
        else {}
    )
    for group in _balanced_groups([key for key in cases if key not in setups]):
        assigned = set(group)
        sources = _repair_sources(request, assigned, isolated=True)
        # A case writer sees only its own baseline. Flag repeated keys only
        # when another writer (or an already frozen setup) also uses the key.
        overlaps = {
            name: owners
            for name, owners in shared.items()
            if not assigned.isdisjoint(owners) and not assigned.issuperset(owners)
        }
        messages = _named_records(request, cases, assigned)
        if overlaps:
            note = render_prompt(
                "synthetic_test_data/fixture_messages",
                "shared_keys",
                owners=json.dumps(overlaps, ensure_ascii=False, separators=(",", ":")),
            )
            messages = (*messages, AIMessage("user", note))
        requests.append(
            replace(
                request,
                sources=(
                    AISource(
                        uuid5(NAMESPACE_URL, "fixture-catalog:" + catalog),
                        "fixture-catalog.json",
                        "fixture_catalog",
                        "application/json",
                        catalog,
                    ),
                    *sorted(
                        (
                            _setup_evidence(s)
                            for s in sources
                            if s.category
                            in {
                                "test_case_baseline",
                                "requirement_baseline",
                                "entity_relationship_design",
                            }
                        ),
                        key=lambda s: {
                            "entity_relationship_design": 0,
                            "requirement_baseline": 1,
                            "test_case_baseline": 2,
                        }[s.category],
                    ),
                ),
                response_schema=FixtureSetups,
                thinking_level=(
                    gemini_config.GEMINI_REVIEW_THINKING_LEVEL
                    if not request.recovery
                    and request.thinking_level == "medium"
                    and gemini_config.GEMINI_REVIEW_THINKING_LEVEL == "low"
                    else request.thinking_level
                ),
                fixture_case_ids=tuple(group),
                prompt_version=request.prompt_version + "-case-setups",
                system_instruction=render_prompt(
                    "synthetic_test_data/fixture_messages", "case_setups"
                ),
                messages=(
                    *messages,
                    AIMessage(
                        "user",
                        render_prompt(
                            "synthetic_test_data/fixture_messages",
                            "fixture_catalog_note",
                        ),
                    ),
                ),
            )
        )

    def check_setups(req: AIRequest, output: BaseModel) -> None:
        """Require every assigned case exactly once before checkpointing."""
        entries = FixtureSetups.model_validate(output).scenario_coverage
        if len(entries) != len(req.fixture_case_ids) or {
            c.test_id for c in entries
        } != set(req.fixture_case_ids):
            raise InvalidFixtureRevisionError("Supply each assigned case exactly once.")
        if early is not None and not setups:
            early.start(dataset, req.fixture_case_ids, entries, len(requests))

    results = await repair_groups(
        provider,
        requests,
        storage,
        scope,
        validate=check_setups,
        correct=_correct_group,
    )
    usage.extend(results)
    for result in results:
        entries = FixtureSetups.model_validate(result.output).scenario_coverage
        setups.update((c.test_id, c) for c in entries)
    candidate = dataset.model_copy(
        update={"scenario_coverage": [setups[k] for k in cases]}
    )
    if defer_named_repairs:
        return candidate
    gaps = missing_named_prerequisites(candidate, cases)
    if not gaps:
        return candidate
    # Fix only the affected rows and case assignments before handing the
    # complete draft back to the normal schema, relationship and review gates.
    detail = "\n".join(gaps.values())
    groups = fixture_groups(candidate, [detail], request) or [detail]
    return await repair_fixture_groups(
        provider, request, candidate, groups, usage, storage=storage, scope=scope
    )


def fixture_groups(
    candidate: SyntheticDataset, feedback: list[str], request: AIRequest | None = None
) -> list[ArtifactQualityReview | str]:
    """Require complete case ownership. Keep global and cross-case fixes together."""
    if not feedback:
        return []
    try:
        review = ArtifactQualityReview.model_validate_json(feedback[-1])
    except ValidationError:
        # A named record omission is a code finding. Keep its original
        # diagnostic and avoid manufacturing a model verdict.
        lines = feedback[-1].splitlines()
        named = {}
        for line in lines:
            match = re.fullmatch(
                r"(TC-\d{3,}) must seed named prerequisite records: (.+?)\. "
                r"Include the corresponding rows, parents and approved attributes\. "
                r"Runtime instructions alone cannot establish an existing record\.",
                line,
            )
            if not match or match[1] in named:
                return []
            named[match[1]] = line
        groups = _independent_cases(candidate, set(named), request)
        return ["\n".join(named[key] for key in group) for group in groups]
    targets = fixture_review_targets(review, candidate)
    if len(targets) < 2 or review.decision_checks:
        return []
    rows = {}
    inferred = {}
    for row in review.coverage:
        match = re.match(r"TC-\d+\b", row.evidence)
        if not match or match[0] in rows:
            return []
        rows[match[0]] = row
        inferred[(row.candidate_location, row.evidence, row.explanation)] = match[0]
    findings = {key: [] for key in targets}
    for item in review.findings:
        key = item.item_key or inferred.get((item.location, item.evidence, item.issue))
        mentions = set(
            re.findall(
                r"\bTC-\d+\b",
                " ".join((item.location, item.issue, item.correction, item.evidence)),
            )
        )
        if key not in targets or mentions - {key}:
            return []
        findings[key].append(item)
    if not targets <= rows.keys() or not all(findings.values()):
        return []
    if any(
        item.location.lstrip("/").startswith(("tables.", "tables/"))
        for item in review.findings
    ):
        return []
    return [
        ArtifactQualityReview(
            coverage=[rows[key] for key in keys],
            findings=[f for key in keys for f in findings[key]],
            decision_checks=[],
        )
        for keys in _independent_cases(candidate, targets, request)
    ]


def _independent_cases(
    candidate: SyntheticDataset, targets: set[str], request: AIRequest | None
) -> list[list[str]]:
    """Group cases sharing records, explicitly named prerequisites or dependencies."""
    from core.v1.services.delivery_stages.validation import named_preconditions

    by_id = {
        c.test_id: c for c in candidate.scenario_coverage if isinstance(c, CaseFixture)
    }
    if not targets <= by_id.keys() or any(
        by_id[k].seed_mode != "isolated" for k in targets
    ):
        return []
    sections = {}
    if request is not None:
        for source in request.sources:
            if source.category == "test_case_baseline" and isinstance(
                source.content, str
            ):
                sections = case_sections(source.content)
                break
        if not targets <= sections.keys():
            return []
    components: list[set[str]] = []
    owners = {}
    dependencies = {}
    for key in sorted(targets):
        case = by_id[key]
        text = sections.get(key, "")
        refs = {(ref.entity_id, ref.row) for ref in case.rows}
        refs.update(("named", name) for name in named_preconditions(text))
        refs.add(("case", key))
        refs.update(
            ("case", dep)
            for dep in re.findall(
                r"\bTC-\d{3,}\b", text + "\n" + (case.execution_input or "")
            )
        )
        dependencies[key] = refs
        linked = {owners[ref] for ref in refs if ref in owners}
        merged = {key}
        for index in sorted(linked):
            merged.update(components[index])
            components[index].clear()
        components.append(merged)
        for member in merged:
            for ref in dependencies[member]:
                owners[ref] = len(components) - 1
    components = [part for part in components if part]
    if len(components) < 2:
        return []
    count = min(4, len(components), max(2, len(targets) // 6))
    buckets = [[] for _ in range(count)]
    for i, part in enumerate(components):
        buckets[i * count // len(components)].extend(sorted(part))
    return buckets


@dataclass(frozen=True)
class _CheckedGroup:
    """Keep verified fixture ownership and positions for the final merge."""

    request: AIRequest
    cases: set[str]
    revision: SyntheticDatasetRevision
    positions: set[tuple[str, int]]
    lengths: dict[str, int]


def _check_group(
    candidate: SyntheticDataset,
    request: AIRequest,
    keys: set[str],
    revision: SyntheticDatasetRevision,
) -> _CheckedGroup:
    """Apply one bounded patch against the original, before saving its draft."""
    lengths = {t.entity_id: len(t.rows) for t in candidate.tables}
    positions = {
        (edit.entity_id, edit.row)
        for edit in [*revision.row_edits, *revision.cell_edits]
        if edit.row <= lengths.get(edit.entity_id, 0)
    }
    selected = {
        (ref.entity_id, ref.row)
        for case in candidate.scenario_coverage
        if isinstance(case, CaseFixture) and case.test_id in keys
        for ref in case.rows
    }
    if not positions <= selected:
        raise InvalidFixtureRevisionError("Edit only rows assigned to this group.")
    if (
        revision.tables
        or revision.remove_table_ids
        or revision.remove_test_ids
        or revision.title is not None
        or revision.limitations is not None
        or any(c.test_id not in keys for c in revision.scenario_coverage)
    ):
        raise InvalidFixtureRevisionError("Keep edits within the assigned cases.")
    local = apply_fixture_revision(candidate, revision, request=request)
    if local == candidate:
        raise InvalidFixtureRevisionError("Supply changes for every affected group.")
    local_lengths = {t.entity_id: len(t.rows) for t in local.tables}
    if any(
        ref.row > local_lengths.get(ref.entity_id, 0)
        for case in revision.scenario_coverage
        for ref in case.rows
    ):
        raise InvalidFixtureRevisionError("Cite rows in this group's seed.")
    return _CheckedGroup(request, keys, revision, positions, local_lengths)


def merge_fixture_groups(
    candidate: SyntheticDataset,
    parts: list[tuple[AIRequest, set[str], SyntheticDatasetRevision]],
) -> SyntheticDataset:
    """Validate each local patch and translate indices into combined positions."""
    return _merge_checked_groups(
        candidate, [_check_group(candidate, *part) for part in parts]
    )


def _merge_checked_groups(
    candidate: SyntheticDataset, parts: list[_CheckedGroup]
) -> SyntheticDataset:
    """Reject cross-group collisions and apply the combined edits atomically."""
    lengths = {t.entity_id: len(t.rows) for t in candidate.tables}
    offsets = {key: 0 for key in lengths}
    merged = SyntheticDatasetRevision()
    assigned = set()
    written = set()
    for part in parts:
        if assigned & part.cases:
            raise InvalidFixtureRevisionError("A case can have only one repair owner.")
        assigned.update(part.cases)
        if written & part.positions:
            raise InvalidFixtureRevisionError(
                "Combine edits to a shared row in one patch."
            )
        written.update(part.positions)
        edits = part.revision.model_copy(deep=True)
        for edit in edits.row_edits:
            if edit.row > lengths[edit.entity_id]:
                edit.row += offsets[edit.entity_id]
        for case in edits.scenario_coverage:
            for ref in case.rows:
                if ref.row > lengths[ref.entity_id]:
                    ref.row += offsets[ref.entity_id]
        merged.row_edits.extend(edits.row_edits)
        merged.cell_edits.extend(edits.cell_edits)
        merged.scenario_coverage.extend(edits.scenario_coverage)
        for key, size in part.lengths.items():
            offsets[key] += size - lengths[key]
    # The standard applicator rejects conflicting writes before publication.
    combined = replace(
        parts[0].request,
        fixture_case_ids=tuple(sorted(assigned)),
    )
    return apply_fixture_revision(candidate, merged, request=combined)


async def repair_fixture_groups(
    provider: AIProvider,
    request: AIRequest,
    candidate: SyntheticDataset,
    groups: list[ArtifactQualityReview | str],
    usage: list[AIResult],
    *,
    storage: ArtifactStorage | None = None,
    scope: str | None = None,
) -> SyntheticDataset:
    """Generate case repairs concurrently and validate the combined result once."""
    requests = []
    for group in groups:
        note = group if isinstance(group, str) else group.model_dump_json()
        scoped = fixture_revision_request(request, candidate, [note])
        keys = set(scoped.fixture_case_ids)
        instruction = render_prompt(
            "synthetic_test_data/fixture_messages",
            "group_revision",
            cases=", ".join(sorted(keys)),
        )
        requests.append(
            replace(
                scoped,
                recovery=True,
                system_instruction=scoped.system_instruction + "\n\n" + instruction,
            )
        )
    checked: dict[AIRequest, _CheckedGroup] = {}

    def validate(req: AIRequest, output: BaseModel) -> None:
        """Check this revision against its assigned cases before saving it."""
        checked[req] = _check_group(
            candidate,
            req,
            set(req.fixture_case_ids),
            SyntheticDatasetRevision.model_validate(output),
        )

    results = await repair_groups(
        provider, requests, storage, scope, validate=validate, correct=_correct_group
    )
    usage.extend(results)
    return _merge_checked_groups(candidate, [checked[req] for req in requests])
