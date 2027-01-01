"""Generate large native acceptance suites in bounded, independently reviewed parts.

The model defines the public interface once and writes every test. Partitioning only
limits request scope; the combined suite still must cover the exact original baseline.
"""

import asyncio
import fcntl
import hashlib
import json
import re
from collections.abc import Callable
from contextlib import nullcontext, suppress
from dataclasses import replace
from functools import partial
from inspect import getsource
from itertools import batched
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import Field, create_model

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.prompts.loader import (
    _load_templates,
    artifact_review_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
    ProviderMeter,
    json_safe_asdict,
    request_digest,
    versioned_evidence_request,
)
from core.v1.services.agents.runtime.evidence_scope import compact_context_citations
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.model_generation import (
    check_verification,
    verification_review_storage,
)
from core.v1.services.build.profile_harness import assert_passed_developer_result
from core.v1.services.build.prompt_context import (
    coding_context as coding_context,
)
from core.v1.services.build.prompt_context import (
    pack_build_sources,
    runtime_instruction,
    verification_partition,
)
from core.v1.services.build.prompt_context import (
    prototype_context as prototype_context,
)
from core.v1.services.build.prompt_context import (
    verification_context as verification_context,
)
from core.v1.services.build.schemas import (
    BuildModel,
    PlatformVerificationCase,
    ProjectFile,
    VerificationEdit,
    VerificationFileRepair,
    VerificationSuite,
)
from core.v1.services.build.structured_generation import (
    checkpoint_rejection_identity,
    generate_checked,
)
from core.v1.services.build.validation import (
    generation_policy_identity,
    validate_files,
    validate_suite,
)
from core.v1.services.build.verification_integrity import (
    baseline_case_links,
    bind_setup_json,
    reject_fixed_due_date_fixtures,
    reject_swallowed_http_setup,
    validate_fixture_literals,
)
from core.v1.services.data_design.evidence import compact_flow_sources, pack_rows
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.prototype.schemas import PrototypePlan
from core.v1.services.requirements.baseline_contract import (
    compact_scenario_rows,
    executable_cases,
    scope_scenarios,
)
from core.v1.services.requirements.case_baseline import (
    case_sections,
    compact_walkthroughs,
)
from core.v1.services.telemetry.observations import record_build_reuse
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.atomic_files import write_text_atomic
from utils.v1.errors import ProviderUnavailableError


def build_capacity(provider: AIProvider | None, configured: int | None) -> int | None:
    """Read live admission through the build's transparent usage meter."""
    source = provider.provider if isinstance(provider, ProviderMeter) else provider
    live = getattr(source, "concurrency_limit", None)
    if not isinstance(live, int):
        return configured
    capacity = max(1, live)
    return min(configured, capacity) if configured is not None else capacity


class VerificationTimingControl(BuildModel):
    """Make timing-dependent acceptance use a reachable, observable boundary."""

    test_id: str = Field(pattern=r"^TC-\d{3,}$")
    setup: str = Field(
        min_length=1, description="Exact setting, value, units and public setup."
    )
    clock_and_observations: str = Field(
        min_length=1,
        description=(
            "Exact clock, threshold and observations before and after crossing."
        ),
    )


class VerificationContract(BuildModel):
    """Freeze public test interfaces before independently drafting suite parts."""

    contract: str = Field(min_length=1, max_length=30_000)
    interfaces: str = Field(
        min_length=1,
        description=(
            "Exact public operations, request/response JSON keys, "
            "statuses/errors, UI locators or CLI/library interfaces. "
            "No unresolved alternatives."
        ),
    )
    configuration: str = Field(
        min_length=1,
        description=(
            "Exact external configuration names, defaults, types, required "
            "values and failure behavior. Explain if not applicable."
        ),
    )
    storage: str = Field(
        min_length=1,
        description=(
            "Exact observable storage paths, object/column names and "
            "permitted write/query inspection required by baseline cases. "
            "Never guess private helpers. Explain if stateless."
        ),
    )
    test_lifecycle: str = Field(
        min_length=1,
        description=(
            "Exact public startup, lifespan/readiness, isolation and cleanup "
            "procedure usable by independent test batches."
        ),
    )
    platform_cases: list[PlatformVerificationCase] = Field(default_factory=list)
    timing_controls: list[VerificationTimingControl] = Field(default_factory=list)


class VerificationContractRepair(BuildModel):
    """Allow literal text edits and identified timing rows, keeping ownership fixed."""

    edits: list[VerificationEdit] = Field(default_factory=list, max_length=80)
    timing_controls: list[VerificationTimingControl] = Field(default_factory=list)

    def apply(self, rejected: VerificationContract) -> VerificationContract:
        """Apply edits to the reviewed draft and restore its runtime-bound schema."""
        data = rejected.model_dump(mode="json")
        if self.edits:
            original = {
                key: ProjectFile(path=key, content=data[key])
                for key in (
                    "contract",
                    "interfaces",
                    "configuration",
                    "storage",
                    "test_lifecycle",
                )
            }
            change = VerificationFileRepair(
                edits=self.edits, explanation="Update contract"
            )
            for file in change.expanded(original).files:
                data[file.path] = file.content
        rows = {item.test_id: item for item in rejected.timing_controls}
        updates = {item.test_id: item for item in self.timing_controls}
        if len(updates) != len(self.timing_controls):
            raise ValueError("Use each corrected timing ID once.")
        if updates:
            ordered = list(rows) == sorted(rows)
            rows.update(updates)
            keys = sorted(rows) if ordered else list(rows)
            data["timing_controls"] = [rows[key].model_dump() for key in keys]
        revised = type(rejected).model_validate(data)
        if revised == rejected:
            raise ValueError("The rejected contract is unchanged.")
        return revised


_QA_POLICY_FUNCTIONS = (
    scope_scenarios,
    compact_context_citations,
    compact_flow_sources,
    pack_rows,
    validate_suite,
    validate_files,
    check_verification,
    VerificationFileRepair.expanded,
    verification_context,
    prototype_context,
    assert_passed_developer_result,
)


def _verification_policy() -> str:
    """Bind QA to the worker's loaded code, templates and response contracts."""
    root = Path(__file__).parent
    digest = hashlib.sha256()
    for name in (
        "verification_generation.py",
        "verification_revision.py",
        "task_scope.py",
        "prompt_context.py",
        "verification_integrity.py",
        "client_preflight.py",
        "native_contract.py",
        "../agents/runtime/quality_review.py",
        "../agents/runtime/code_evidence.py",
        "../agents/runtime/review_references.py",
        "../agents/runtime/quality_review_models.py",
    ):
        digest.update(name.encode() + b"\0" + (root / name).read_bytes())
    for document in (
        "build/prompt_context_messages",
        "build/verification_generation_messages",
        "build/verification_review_messages",
        "shared/quality_review_messages",
    ):
        templates = _load_templates(document)
        digest.update(json.dumps([document, templates], sort_keys=True).encode())
    for function in _QA_POLICY_FUNCTIONS:
        digest.update(getsource(function).encode())
    for schema in (
        VerificationContract,
        VerificationContractRepair,
        VerificationSuite,
        VerificationFileRepair,
    ):
        digest.update(json.dumps(schema.model_json_schema(), sort_keys=True).encode())
    return digest.hexdigest()


_VERIFICATION_POLICY = _verification_policy()


def verification_policy_identity() -> str:
    """Do not stamp resident QA work with later source edits on disk."""
    return _VERIFICATION_POLICY


def _case_features(
    request: AIRequest, profile: BuildRuntimeProfile | None
) -> dict[str, list[str]]:
    """Bind the writer and its cache to only the relevant setup assignments."""
    if not profile or profile.id != "react-fastapi":
        return {}
    source = next(
        (s for s in request.sources if s.category == "implementation_plan"), None
    )
    if not source:
        return {}
    plan = PlanningBundle.model_validate_json(source.content)
    titles = {task.task_id: task.title for task in plan.plan.tasks}
    return {
        case.test_id: [titles[key] for key in case.required_task_ids]
        for case in plan.test_dependencies
        if case.status == "mapped"
    }


def verification_policy(
    request: AIRequest, suite: VerificationSuite, profile: BuildRuntimeProfile | None
) -> str:
    """Bind inherited QA to current evidence, review rules, model and runtime."""
    data = {
        "version": "native-review-evidence-v3",
        "policy": verification_policy_identity(),
        "case_features": _case_features(request, profile),
        "suite": suite.model_dump(mode="json"),
        "sources": [
            (str(s.artifact_id), s.category, str(s.content))
            for s in verification_context(request).sources
            if s.category not in {"build_task_scope", "repository_baseline"}
        ],
        "review_model": gemini_config.GEMINI_REVIEW_MODEL or request.model,
        "review_thinking": gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        "runtime": profile.model_dump(mode="json") if profile else None,
        "prompts": [artifact_review_prompt("VerificationSuite")]
        + [
            load_agent_prompt(name)
            for name in (
                AgentPromptName.BUILD_VERIFICATION_REVIEW,
                AgentPromptName.BUILD_VERIFICATION_CONTRACT,
                AgentPromptName.BUILD_VERIFICATION,
            )
        ],
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


_CLOCK_CHANGE = re.compile(
    r"\b(?:advance|set|freeze)\s+(?:(?:the|a|controllable|business|system|test|"
    r"session)\s+)*(?:clock|time)\b"
    r"|\bclock\s+(?:is\s+)?set\s+(?:to|at)\b"
    r"|\b\d+\s+(?:(?:full|calendar|business)\s+)?(?:days?|hours?|weeks?)"
    r"\s+(?:since|ago|have\s+elapsed\s+since)\b",
    re.I,
)


def verification_draft_context(request: AIRequest) -> AIRequest:
    """Pack shared QA evidence once, keeping original inputs for policy checks."""
    request = verification_context(request)
    return pack_build_sources(request)


def _compact_qa_preview(source: AISource) -> AISource:
    """Share repeated browser-step and screen field names in QA prompts only."""
    if source.category != "html_prototype" or not isinstance(source.content, str):
        return source
    try:
        document = json.loads(source.content)
        plan = PrototypePlan.model_validate(document["plan"])
    except KeyError, TypeError, ValueError, RecursionError:
        return source
    # Preserve legacy plans and any fields normalized on read. Only pack a
    # canonical projection with all original values and no extra keys.
    original = plan.model_dump(mode="json")
    if "criterion_coverage" not in document["plan"]:
        original.pop("criterion_coverage", None)
    if document != {"plan": original}:
        return source
    compact = json.dumps(
        {
            "format": "Read each row in the order of the listed columns.",
            "plan": pack_rows(original),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (
        replace(source, content=compact)
        if len(compact.encode()) < len(source.content.encode())
        else source
    )


def _compact_qa_rows(request: AIRequest) -> AIRequest:
    """Keep scenario headings and all five fields after case ownership is resolved."""
    return replace(
        request,
        sources=tuple(
            compact_scenario_rows(s, keep_headings=True) for s in request.sources
        ),
    )


def _case_dependencies(
    text: str, ids: set[str], cases: set[str]
) -> dict[str, str] | None:
    """Resolve exact setup dependencies or retain the full baseline on ambiguity."""
    sections = case_sections(text)
    prefix = text[: len(text) - sum(map(len, sections.values()))]
    if (
        not ids <= cases
        or sections.keys() != cases
        or prefix.strip()
        not in {
            "",
            "# Acceptance Test Case Baseline",
        }
    ):
        return None  # Preserve unfamiliar shared preconditions verbatim.
    selected = set(ids)
    pending = list(ids)
    while pending:
        body = sections[pending.pop()]
        # A range or an implicit predecessor cannot be scoped by exact ID.
        if re.search(
            r"TC-\d+\s*(?:[-–—…]|\.\.|to\b|through\b)|"
            r"\b(?:previous|prior|preceding|next|earlier) (?:test )?cases?\b|"
            r"\bsame as above\b",
            body,
            re.I,
        ):
            return None
        related = set(re.findall(r"\bTC-\d+\b", body.upper())) - selected
        if not related <= cases:
            return None
        pending.extend(related)
        selected.update(related)

    return {key: body for key, body in sections.items() if key in selected}


def _verified_partition(
    request: AIRequest, selected: set[str], cases: set[str]
) -> AIRequest:
    """Bind reviewed parts to the unchanged cases and all their setup cases."""
    scoped = verification_partition(request, selected)
    originals = [s for s in request.sources if s.category == "test_case_baseline"]
    if len(originals) != 1:
        return scoped
    parent = originals[0]
    index = parent.evidence_index
    if (
        not index
        or parent.scope_fallback
        or not isinstance(parent.content, str)
        or not index.matches(parent.content)
    ):
        return scoped
    dependencies = _case_dependencies(parent.content, selected, cases)
    if not dependencies:
        return scoped
    payload = json.dumps(
        ["verification-cases-v1", sorted(selected), list(dependencies.items())]
    )
    sources = []
    for source in scoped.sources:
        if source.category == "test_case_baseline" and isinstance(source.content, str):
            source = replace(
                source,
                projection_proof=(
                    index.identity,
                    hashlib.sha256(source.content.encode()).hexdigest(),
                    hashlib.sha256(payload.encode()).hexdigest(),
                ),
            )
        sources.append(source)
    return replace(scoped, sources=tuple(sources))


def _contract_group_context(
    request: AIRequest, ids: set[str], cases: set[str]
) -> AIRequest:
    """Include transitive setup cases and their owners without adding verdicts."""
    baselines = [
        s.content for s in request.sources if s.category == "test_case_baseline"
    ]
    if len(baselines) != 1 or not isinstance(baselines[0], str):
        return request
    text = baselines[0]
    dependencies = _case_dependencies(text, ids, cases)
    if dependencies is None:
        return request
    selected = set(dependencies)
    scoped = verification_partition(request, selected) if selected != cases else request
    return replace(
        scoped,
        sources=tuple(
            replace(s, content=compact_walkthroughs(s.content))
            if s.category == "test_case_baseline" and isinstance(s.content, str)
            else compact_scenario_rows(s, keep_headings=True)
            for s in scoped.sources
        ),
    )


def _partition_cases(
    request: AIRequest,
    native: set[str],
    priority: frozenset[str],
    size: int,
) -> list[set[str]]:
    """Avoid sending shared seed tables with otherwise isolated cases."""
    datasets = [s for s in request.sources if s.category == "synthetic_dataset"]
    isolated = set()
    if len(datasets) == 1:
        try:
            rows = json.loads(datasets[0].content)["scenario_coverage"]
            modes = {row["test_id"]: row["seed_mode"] for row in rows}
            if len(rows) == len(modes) and native <= modes.keys():
                isolated = {key for key in native if modes[key] == "isolated"}
        except ValueError, TypeError, KeyError:
            pass  # Narrative or legacy coverage keeps the original order.

    groups = []
    for ids in (native & priority, native - priority):
        ordered = sorted(ids)
        # Even one shared case makes the entire group need every stored row.
        # Reorder only when this removes a full-table copy. Keep case order
        # within each mode and never move a case across the priority boundary.
        shared = ids - isolated
        if sum(
            not isolated.issuperset(group)
            for group in batched(ordered, size, strict=False)
        ) > ceil(len(shared) / size):
            ordered = sorted(shared) + sorted(ids & isolated)
        groups.extend(set(group) for group in batched(ordered, size, strict=False))
    return groups


_INTERFACE_LITERAL = re.compile(r'"(?:\\.|[^"\\])*"' r"|(?<!\w)'(?:\\.|[^'\\])*'")
_SCHEMA_DECLARATION = re.compile(
    r"\b(?:GET|POST|PATCH|PUT|DELETE|HEAD|OPTIONS)\s+(?:/|https?://)"
    r"|\b(?:request|response|payload)\s+schema\b",
    re.I,
)
_SCHEMA_GAP = re.compile(
    r'(?:[{,]\s*(?:""|[\w.-]+)\??\s*:|(?:->|→)\s*[1-5]\d\d(?:/[1-5]\d\d)*)'
    r"\s*(?:\{\s*(?:\.{3}|…)\s*\}|\[\s*(?:\.{3}|…|\{\s*(?:\.{3}|…)\s*\})\s*\])"
)


def _check_contract(
    value: VerificationContract,
    *,
    cases: set[str],
    timing_cases: set[str],
    owners: dict[str, set[str]],
    capabilities: set[str],
) -> None:
    """Reject obvious schema gaps and unsupported deferrals before semantic review."""
    # A literal UI label, fixture value or route can legitimately contain dots.
    # Reject only bare object/array placeholders in declared API shapes.
    for line in value.interfaces.splitlines():
        masked = _INTERFACE_LITERAL.sub('""', line)
        if _SCHEMA_DECLARATION.search(masked) and _SCHEMA_GAP.search(masked):
            raise ValueError(
                "Replace bare JSON placeholders in interfaces with exact nested "
                "fields and array item types. Define shared shapes once by name. "
                "Check UI hook types, readiness and observable properties, and "
                "state the initial clock instant with zone and UTC when applicable."
            )
    ids = [row.test_id for row in value.platform_cases]
    if len(ids) != len(set(ids)) or (ids and not set(ids) < cases):
        raise ValueError(
            "Use original TC IDs exactly once, retaining native cases. "
            "Allowed IDs: " + ", ".join(sorted(cases))
        )
    controls = [control.test_id for control in value.timing_controls]
    if len(controls) != len(set(controls)) or not set(controls) <= (cases - set(ids)):
        raise ValueError("Use one timing control per original executable case.")
    if missing := timing_cases - set(controls):
        raise ValueError(
            "Define the exact setup and clock boundary in timing_controls for "
            + ", ".join(sorted(missing))
        )
    undeclared = []
    for control in value.timing_controls:
        paths = set(
            re.findall(
                r"/api/[\w/{}-]+",
                f"{control.setup}\n{control.clock_and_observations}",
            )
        )
        if absent := sorted(path for path in paths if path not in value.interfaces):
            undeclared.append(f"{control.test_id}: {', '.join(absent)}")
    if undeclared:
        raise ValueError(
            "Define each setup operation in interfaces. Missing "
            + "; ".join(undeclared)
        )
    for row in value.platform_cases:
        if row.capability not in capabilities or set(row.requirement_ids) != owners.get(
            row.test_id
        ):
            raise ValueError(
                "Preserve ownership and use provisioned platform capabilities."
            )


def _validate_draft_fixtures(
    suite: VerificationSuite, request: AIRequest, profile: BuildRuntimeProfile | None
) -> None:
    """Enforce identical fixture checks for complete suites and individual drafts."""
    if profile and profile.acceptance_server:
        suite.files = [bind_setup_json(file) for file in suite.files]
    validate_fixture_literals(suite.files)
    reject_swallowed_http_setup(suite.files)
    if profile and profile.id == "react-fastapi":
        reject_fixed_due_date_fixtures(suite.files, request.sources)


def _patchable_contract(error: QualityReviewError) -> bool:
    """Use a complete response for ambiguous findings or changes to ownership."""
    review = error.review
    if any(row.status != "consistent" for row in review.decision_checks):
        return False
    locations = [row.location for row in review.findings] + [
        row.candidate_location for row in review.coverage if row.status != "covered"
    ]
    return (
        bool(locations)
        and "platform_cases" not in error.repair_detail.lower()
        and all(
            re.match(
                r"^/?(?:contract|interfaces|configuration|storage|test_lifecycle|timing_controls)\b",
                location,
            )
            for location in locations
        )
    )


async def _repair_contract(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    rejected_groups: dict[frozenset[str], str],
    rejected: VerificationContract,
    corrections: tuple[str, ...],
) -> VerificationContract:
    """Send one copy of the reviewed shared contract to a bounded field editor."""
    # The writer request ends with the host's complete-generation assignment.
    # Keep the earlier messages and every diagnosis. On resume group membership
    # is unavailable, so retain all sources rather than guessing from prose.
    ids: set[str] = set().union(*rejected_groups)
    if ids and ids != cases:
        request = _contract_group_context(request, ids, cases)
    payload = {
        "reviewed_draft": rejected.model_dump(mode="json"),
        "validation_history": list(dict.fromkeys(corrections)),
    }
    result = await provider.generate(
        replace(
            request,
            system_instruction=request.system_instruction
            + "\n\n"
            + render_prompt(
                "build/verification_generation_messages", "repair_reviewed_contract"
            ),
            messages=(
                *request.messages[:-1],
                AIMessage(
                    role="user",
                    text=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                ),
            ),
            response_schema=VerificationContractRepair,
            prompt_version=request.prompt_version + "-contract-patch",
            recovery=True,
        )
    )
    return VerificationContractRepair.model_validate(result.output).apply(rejected)


_PART_FILE = re.compile(
    r"(?<![\w@+./\\-])part-\d{3,}/[A-Za-z0-9_@+./-]+(?=$|[\s,;:#()\[\]{}'\"\x60])"
)


def _partition_findings(
    review: ArtifactQualityReview, suites: list[VerificationSuite]
) -> dict[int, dict[str, list[dict]]]:
    """Resolve the entire review to actual case or file owners before any write."""
    cases = {case.test_id: i for i, suite in enumerate(suites) for case in suite.cases}
    files = {
        f"part-{i:03d}/{file.path}": i
        for i, suite in enumerate(suites)
        for file in suite.files
    }
    routed: dict[int, list[dict]] = {}
    shared: list[dict] = []
    for finding in review.findings:
        # Some responses retain a literal JSON slash escape after decoding.
        # Resolve only whole paths in the location, never prose or a directory.
        location = finding.location.replace(r"\/", "/")
        named = set(_PART_FILE.findall(location))
        if not named <= files.keys():
            return {}
        owners = {files[path] for path in named}
        if finding.item_key and finding.item_key in cases:
            owner = cases[finding.item_key]
            if owners and owner not in owners:
                return {}
            owners.add(owner)
        elif finding.item_key and re.fullmatch(r"TC-\d+", finding.item_key):
            return {}
        row = finding.model_dump(mode="json")
        if not owners:
            # An aggregate /contract verdict can inform a named repair but
            # must never grant permission to change another partition.
            if finding.item_key or re.search(r"part-\d+[\\/]", location):
                return {}
            if row not in shared:
                shared.append(row)
            continue
        for owner in owners:
            selected = routed.setdefault(owner, [])
            if row not in selected:
                selected.append(row)
    return {
        owner: {
            "findings": routed[owner],
            **({"read_only_combined_context": shared} if shared else {}),
        }
        for owner in sorted(routed)
    }


def _apply_partition_edits(
    rejected: VerificationSuite, repair: VerificationFileRepair
) -> VerificationSuite:
    """Expand exact edits against the frozen files, preserving order and case IDs."""
    if repair.files or not repair.edits:
        raise ValueError("The edit response must contain exact edits only.")
    original = {file.path: file for file in rejected.files}
    updates = {file.path: file for file in repair.expanded(original).files}
    files = [updates.get(file.path, file) for file in rejected.files]
    if files == rejected.files:
        raise ValueError("The proposed edits left the rejected tests unchanged.")
    return rejected.model_copy(update={"files": files})


def _qa_request(
    request: AIRequest, profile: BuildRuntimeProfile | None
) -> tuple[AIRequest, list[str]]:
    """Apply the same runtime and browser guidance during planning and build."""
    request = verification_draft_context(request)
    guidance = []
    if profile and profile.acceptance_server:
        guidance.append(
            render_prompt(
                "build/verification_generation_messages", "isolated_http_verification"
            )
        )
    if any(
        json.loads(source.content)["plan"].get("screens")
        for source in request.sources
        if source.category == "html_prototype"
    ):
        guidance.append(
            render_prompt(
                "build/verification_generation_messages",
                "approved_browser_verification",
            )
        )
    request = replace(request, sources=tuple(map(_compact_qa_preview, request.sources)))
    if guidance:
        request = replace(
            request,
            system_instruction="\n\n".join(
                (
                    request.system_instruction,
                    *guidance,
                )
            ),
        )
    return request, guidance


async def _draft_contract(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    profile: BuildRuntimeProfile | None,
    contract_path: Path | None,
) -> VerificationContract:
    """Reuse a reviewed contract after repeating structural checks."""
    capabilities = set(profile.platform_verification_capabilities) if profile else set()
    contract_schema = VerificationContract
    if capabilities:
        known_case = create_model(
            "KnownPlatformCase",
            __base__=PlatformVerificationCase,
            test_id=(Literal[tuple(sorted(cases))], ...),
        )
        contract_schema = create_model(
            "VerificationContract",
            __base__=VerificationContract,
            platform_cases=(list[known_case], Field(default_factory=list)),
        )

    timing_cases = {
        key
        for source in request.sources
        if source.category == "test_case_baseline"
        for key, section in case_sections(str(source.content)).items()
        if key in cases and _CLOCK_CHANGE.search(section)
    }

    owners = baseline_case_links(request.sources)
    suite_instruction = render_prompt(
        "build/runtime_selection_messages",
        "specify_executable_checks_for_every_original_test",
    )

    check_contract = partial(
        _check_contract,
        cases=cases,
        timing_cases=timing_cases,
        owners=owners,
        capabilities=capabilities,
    )

    def contract_message(ids: set[str]) -> AIMessage:
        """Keep the global writer instruction out of individual review groups."""
        assignment = (
            render_prompt(
                "build/verification_generation_messages",
                "write_shared_contract",
                sorted_cases=", ".join(sorted(ids)),
            )
            if ids == cases
            else render_prompt(
                "build/verification_generation_messages",
                "review_shared_contract_group",
                sorted_cases=", ".join(sorted(ids)),
            )
        )
        return AIMessage(
            role="user",
            text=render_prompt(
                "build/verification_generation_messages",
                "define_only_the_shared_public_application_interface",
                assignment=assignment,
                timing_cases=", ".join(sorted(timing_cases & ids)) or "None detected",
                profile_else=json.dumps(
                    profile.platform_verification_capabilities if profile else []
                ),
            ),
        )

    writer = contract_message(cases)
    # Keep small/medium contracts in one review pass to avoid duplicating the
    # full ~70K-token evidence prefix across multiple reviewers.
    review_width = (
        1
        if len(cases) <= 48
        else min(4, gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY, len(cases) // 12)
    )

    # Keep reviewer feedback in its original partition. Generation still receives
    # every rejection. On a resumed attempt without a clean review request the
    # checkpoint's complete validation history remains authoritative.
    review_base: AIRequest | None = None
    last_contract: VerificationContract | None = None
    group_feedback: dict[frozenset[str], str] = {}

    async def review_contract(value: VerificationContract, current: AIRequest) -> None:
        """Review one shared contract against disjoint case groups."""
        nonlocal last_contract, review_base
        current = replace(current, sources=request.sources)
        if not current.recovery:
            review_base = current
        focus = render_prompt(
            "build/verification_generation_messages",
            "this_is_execution_scope_planning_not_executable",
        )
        storage = verification_review_storage(contract_path)
        # Keep small reviews together. Large reviews otherwise spend most of their
        # time emitting a serial verdict for every case in the baseline.
        size = ceil(len(cases) / max(1, review_width))
        groups = [set(group) for group in batched(sorted(cases), size, strict=False)]
        recheck = groups
        if (
            last_contract is not None
            and group_feedback
            and len(group_feedback) < len(groups)
            and all(
                getattr(value, field) == getattr(last_contract, field)
                for field in ("contract", "interfaces", "configuration", "storage")
            )
        ):
            candidate_groups = [
                ids for ids in groups if frozenset(ids) in group_feedback
            ]
            if candidate_groups:
                passing_ids = cases - set().union(*candidate_groups)
                kept = {
                    tid for tid in passing_ids if tid in last_contract.test_lifecycle
                }
                old_timing = {
                    row.test_id: row
                    for row in last_contract.timing_controls
                    if row.test_id in passing_ids
                }
                new_timing = {
                    row.test_id: row
                    for row in value.timing_controls
                    if row.test_id in passing_ids
                }
                if old_timing == new_timing and all(
                    tid in value.test_lifecycle for tid in kept
                ):
                    recheck = candidate_groups

        async def check_group(ids: set[str]) -> ArtifactQualityReview | None:
            """Collect one group's findings before combining contract reviews."""
            scoped = current
            if review_base and group_feedback and len(groups) > 1:
                scoped = replace(review_base, recovery=current.recovery)
                if previous := group_feedback.get(frozenset(ids)):
                    scoped = replace(
                        scoped,
                        messages=(
                            *scoped.messages,
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "shared/quality_review_messages",
                                    "previous_findings",
                                    findings=previous,
                                ),
                            ),
                        ),
                    )
            if ids != cases:
                scoped = _contract_group_context(scoped, ids, cases)
                assignment = contract_message(ids)
                scoped = replace(
                    scoped,
                    messages=tuple(
                        assignment if m == writer else m for m in scoped.messages
                    ),
                )
            try:
                await review_artifact(
                    provider,
                    scoped,
                    value,
                    required_coverage_ids=ids,
                    storage=storage,
                    resume_coverage=storage is not None,
                    include_generation_contract=False,
                    focus=focus,
                )
            except QualityReviewError as error:
                return error.review
            return None

        results = await run_independent(
            (partial(check_group, ids) for ids in recheck),
            limit=build_capacity(provider, max(1, review_width)),
        )
        last_contract = value
        # Only replace a group's findings after rechecking its complete case set.
        # Update once after the join so no concurrent reviewer sees partial state.
        group_feedback.clear()
        for ids, rejected in zip(recheck, results, strict=True):
            if rejected is not None:
                group_feedback[frozenset(ids)] = QualityReviewError(
                    rejected
                ).repair_detail
        QualityReviewError.raise_for_failures(results)

    contract = None
    if contract_path:
        try:
            saved = contract_schema.model_validate_json(contract_path.read_text())
            check_contract(saved)
            contract = saved
            record_build_reuse("verification_contract")
        except FileNotFoundError, ValueError:
            pass
    if contract is None:
        contract_request = replace(
            request,
            sources=tuple(executable_cases(s) for s in request.sources),
            system_instruction=runtime_instruction(profile)
            + "\n\n"
            + load_agent_prompt(AgentPromptName.BUILD_VERIFICATION_CONTRACT),
            response_schema=contract_schema,
            messages=(
                *(
                    m
                    for m in request.messages
                    if m.role != "user" or m.text != suite_instruction
                ),
                writer,
            ),
        )
        contract = await generate_checked(
            provider,
            contract_request,
            check_contract,
            repair_checkpoint=contract_path.with_suffix(".repair.json")
            if contract_path
            else None,
            regenerate_on_repeat=True,
            review=review_contract,
            repair_reviewed=partial(
                _repair_contract, provider, contract_request, cases, group_feedback
            )
            if review_width > 1
            else None,
            patchable_review=_patchable_contract,
        )
        if contract_path:
            save_snapshot(contract_path, contract)
    return contract


async def _shared_contract(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    profile: BuildRuntimeProfile,
    path: Path,
) -> VerificationContract:
    """Use one contract writer and reviewer for matching Planning and Build inputs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Lock a stable sibling because checkpoint writes replace the original file.
    with path.with_suffix(".lock").open("a") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                await asyncio.sleep(0.1)
        return await _draft_contract(provider, request, cases, profile, path)


async def _draft_verification(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
    checkpoint: Path | None = None,
    *,
    prepared: Path | None = None,
    reusable_parts: Path | None = None,
    image_id: str = "",
    priority_cases: frozenset[str] = frozenset(),
    on_contract_ready: Callable[[str], None] | None = None,
    on_priority_ready: Callable[[VerificationSuite], None] | None = None,
    on_repair: Callable[[], None] | None = None,
) -> VerificationSuite:
    """Use optional operator-enabled batching for recursive native test runners."""
    # The full implementation plan is intentionally excluded from QA prompts.
    # Retain the small part that defines which features exist when a case runs.
    assignments = _case_features(request, profile)
    original_designs = {
        (s.artifact_id, s.category): s
        for s in request.sources
        if s.category
        in {
            "entity_relationship_design",
            "data_mapping_feasibility",
            "data_flow_design",
        }
    }
    request, guidance = _qa_request(request, profile)
    size = profile.verification_batch_size if profile else 0
    if not size or len(cases) <= size:

        def check_candidate(suite: VerificationSuite) -> None:
            """Verify the candidate fixtures and their coverage before review."""
            _validate_draft_fixtures(suite, request, profile)
            validate_suite(suite, cases, requirements, profile)

        return await generate_checked(
            provider,
            request,
            check_candidate,
            repair_checkpoint=checkpoint.with_suffix(".repair.json")
            if checkpoint
            else None,
            regenerate_on_repeat=True,
            review=lambda suite, current: check_verification(
                provider,
                current,
                suite,
                cases,
                requirements,
                profile,
                review_checkpoint=checkpoint,
            ),
        )
    contract_path = checkpoint.with_suffix(".contract.json") if checkpoint else None
    resuming = contract_path and contract_path.exists()
    if (
        prepared
        and contract_path
        and not contract_path.exists()
        and not contract_path.with_suffix(".repair.json").exists()
    ):
        # Planning may still be writing the first response. Join before reading
        # either checkpoint and publish to Build only after independent review.
        contract = await _shared_contract(provider, request, cases, profile, prepared)
        save_snapshot(contract_path, contract)
    else:
        contract = await _draft_contract(
            provider, request, cases, profile, contract_path
        )
    suite_instruction = render_prompt(
        "build/runtime_selection_messages",
        "specify_executable_checks_for_every_original_test",
    )
    shared_contract = "\n\n".join(
        [
            contract.contract,
            "Public interfaces:\n" + contract.interfaces,
            "Configuration:\n" + contract.configuration,
            "Storage:\n" + contract.storage,
            "Test lifecycle:\n" + contract.test_lifecycle,
            *(
                "Timing control " + control.model_dump_json()
                for control in contract.timing_controls
            ),
        ]
    )
    native = cases - {row.test_id for row in contract.platform_cases}
    groups = _partition_cases(request, native, priority_cases, size)
    if on_contract_ready and groups and not resuming:
        # Only the reviewed public interface crosses into application preparation.
        on_contract_ready(shared_contract)
    priority_count = ceil(len(native & priority_cases) / size)
    # Scheduling can change on resume. A batch belongs to its exact reviewed
    # contract and cases, independent of the order in which it was dispatched.
    contract_key = hashlib.sha256(contract.model_dump_json().encode()).hexdigest()

    def part_path(selected: set[str]) -> Path | None:
        """Locate a saved verification part when checkpointing is enabled."""
        if checkpoint is None:
            return None
        identity = json.dumps([contract_key, sorted(selected)])
        digest = hashlib.sha256(identity.encode()).hexdigest()
        return checkpoint.with_suffix(f".part-{digest}.json")

    # Reserve provider capacity for coding and checks on the first ready task.
    slots = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    width = max(1, min(6, slots - 1))

    partition_inputs = replace(
        request,
        sources=tuple(
            original_designs.get((s.artifact_id, s.category), s)
            for s in request.sources
        ),
    )
    reusable = {}

    async def part(selected: set[str]) -> VerificationSuite:
        """Generate and independently review one bounded original-case partition."""
        path = part_path(selected)
        if path:
            saved = read_reviewed_suite(path, selected, requirements, profile)
            if saved and saved.contract == shared_contract:
                record_build_reuse("verification_group")
                return saved
        scope = {key: assignments[key] for key in sorted(selected & assignments.keys())}
        max_files = max(2, ceil(len(selected) / 6))
        partition_instruction = AIMessage(
            role="user",
            text=render_prompt(
                "build/verification_generation_messages",
                "this_response_is_one_part_of_a",
                sorted_selected=", ".join(sorted(selected)),
                shared_contract=shared_contract,
            )
            + (
                "\n"
                + render_prompt(
                    "build/verification_generation_messages",
                    "partition_max_files",
                    count=len(selected),
                    max_files=max_files,
                )
                if max_files > 2
                else ""
            )
            + (
                "\n"
                + render_prompt(
                    "build/verification_generation_messages",
                    "approved_case_features",
                    scope=json.dumps(scope, ensure_ascii=False),
                )
                if scope
                else ""
            ),
        )
        current = replace(
            _compact_qa_rows(
                pack_build_sources(
                    _verified_partition(partition_inputs, selected, cases)
                )
            ),
            system_instruction=render_prompt(
                "build/verification_generation_messages",
                "protected_file_paths_are_relative_to_the",
                request_system_instruction=request.system_instruction,
                test__py=json.dumps(
                    profile.verification_file_globs if profile else ["test_*.py"]
                ),
            ),
            messages=(*request.messages, partition_instruction),
        )

        async def check_part(value: VerificationSuite) -> None:
            """Limit partition files before structural and semantic review."""
            _validate_draft_fixtures(value, current, profile)
            if len(value.files) > max_files:
                raise ValueError(
                    f"A partition contains at most {max_files} self-contained test "
                    "files. Do not implement the application or its developer tests. "
                    "Use the selected runtime's public verification boundary."
                )

        normalized = versioned_evidence_request(current) if reusable_parts else None
        if normalized and path is not None:
            scoped, prefixes = normalized
            digest = request_digest(
                scoped,
                provider,
                policy=verification_policy_identity(),
                image=image_id,
                runtime=profile.model_dump(mode="json") if profile else None,
                contract=contract_key,
                cases=sorted(selected),
                requirements=sorted(requirements),
                review_model=gemini_config.GEMINI_REVIEW_MODEL or current.model,
                review_effort=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                review_prompt=artifact_review_prompt("VerificationSuite"),
                review_focus=load_agent_prompt(
                    AgentPromptName.BUILD_VERIFICATION_REVIEW
                ),
            )
            portable = reusable_parts / (digest + ".json")
            reusable[frozenset(selected)] = (portable, prefixes)
            if not path.with_suffix(".repair.json").exists():
                saved = read_reviewed_suite(portable, selected, requirements, profile)
                if saved and saved.contract == shared_contract:
                    try:
                        await check_part(saved)
                    except ValueError:
                        pass
                    else:
                        save_snapshot(path, saved)
                        record_build_reuse("verification_group")
                        return saved

        async def review_part(
            value: VerificationSuite, review_request: AIRequest
        ) -> None:
            """Check current test bodies against all earlier repair findings."""
            # The host includes the authoritative contract in the candidate.
            # The writer-only instruction repeats it and asks for a test suite.
            review_request = replace(
                review_request,
                messages=tuple(
                    message
                    for message in review_request.messages
                    if message != partition_instruction
                ),
            )
            await check_verification(
                provider,
                review_request,
                value.model_copy(update={"contract": shared_contract}),
                selected,
                requirements,
                profile,
                review_checkpoint=path,
            )

        async def repair_part(
            rejected: VerificationSuite, corrections: tuple[str, ...]
        ) -> VerificationSuite:
            """Edit rejected test bodies against one frozen copy of the draft."""
            # Send the frozen contract once with the candidate. The original
            # assignment asks for a full suite, which conflicts with an edit.
            draft = rejected.model_copy(update={"contract": shared_contract})
            edit_request = replace(
                current,
                system_instruction="\n\n".join(
                    (
                        runtime_instruction(profile),
                        *guidance,
                        render_prompt(
                            "build/verification_generation_messages",
                            "repair_reviewed_partition",
                        ),
                    )
                ),
                messages=(
                    *(
                        message
                        for message in request.messages
                        if message.role != "user" or message.text != suite_instruction
                    ),
                    AIMessage(
                        role="user",
                        text=json.dumps(
                            {
                                "approved_case_features": scope,
                                "reviewed_draft": draft.model_dump(mode="json"),
                                "validation_history": list(dict.fromkeys(corrections)),
                            },
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ),
                    ),
                ),
                response_schema=VerificationFileRepair,
                prompt_version=current.prompt_version + "-qa-patch",
                recovery=True,
            )
            result = await provider.generate(edit_request)
            repair = VerificationFileRepair.model_validate(result.output)
            return _apply_partition_edits(rejected, repair)

        suite = await generate_checked(
            provider,
            current,
            check_part,
            review=review_part,
            repair_checkpoint=path.with_suffix(".repair.json") if path else None,
            regenerate_on_repeat=True,
            max_attempts=max(1, agent_run_config.AIAE_CORRECTION_ATTEMPTS),
            repair_reviewed=repair_part if len(selected) > 1 else None,
        )
        suite = suite.model_copy(update={"contract": shared_contract})
        if path:
            save_snapshot(path, suite)
        return suite

    def assemble(
        suites: list[VerificationSuite], scope: set[str] | frozenset[str]
    ) -> VerificationSuite:
        """Merge batch suites and include platform cases within scope."""
        return VerificationSuite(
            contract=shared_contract,
            files=[
                file.model_copy(update={"path": f"part-{i:03d}/{file.path}"})
                for i, suite in enumerate(suites)
                for file in suite.files
            ],
            cases=[case for suite in suites for case in suite.cases],
            platform_cases=[
                row for row in contract.platform_cases if row.test_id in scope
            ],
        )

    # Give a newly identified partition its own repair opportunity, including
    # findings that first appear after other partitions have been corrected.
    repairs = [0] * len(groups)
    rejected_assemblies: set[tuple[str, str]] = set()

    timeout_retried = False

    async def partitions() -> list[VerificationSuite]:
        """Bound the number of live reviewers and publish the priority prefix once."""
        remaining = iter(enumerate(groups))
        completed: dict[int, VerificationSuite] = {}
        priority_left = priority_count if on_priority_ready and not any(repairs) else 0

        async def worker() -> None:
            """Pick the next partition without waiting for a slower sibling."""
            nonlocal priority_left, timeout_retried
            for index, selected in remaining:
                try:
                    completed[index] = await part(selected)
                except ProviderUnavailableError as error:
                    # One transient timeout must not discard other live parts.
                    # Re-enter via the checkpoint so a pending review keeps its
                    # draft. A second timeout follows normal worker recovery.
                    if (
                        error.error_code != "provider_timeout"
                        or error.retry_stopped
                        or error.retry_after_seconds
                        or timeout_retried
                        or width < 2
                    ):
                        raise
                    timeout_retried = True
                    if on_repair:
                        on_repair()
                    completed[index] = await part(selected)
                if priority_left and index < priority_count:
                    priority_left -= 1
                    if not priority_left and on_priority_ready:
                        ready = [completed[i] for i in range(priority_count)]
                        on_priority_ready(assemble(ready, priority_cases))

        capacity = build_capacity(provider, slots) or slots
        # Keep the original partition identities and retry policy, but admit
        # fewer workers when the provider has reduced its live capacity.
        workers = min(width, max(1, capacity - 1))
        async with asyncio.TaskGroup() as tasks:
            for _ in range(min(workers, len(groups))):
                tasks.create_task(worker())
        return [completed[i] for i in range(len(groups))]

    while True:
        suites = await partitions()
        combined = assemble(suites, cases)
        try:
            await check_verification(
                provider,
                request,
                combined,
                cases,
                requirements,
                profile,
                partitions_reviewed=True,
                review_checkpoint=checkpoint,
            )
            for group, suite in zip(groups, suites, strict=True):
                entry = reusable.get(frozenset(group))
                if entry:
                    portable, prefixes = entry
                    content = suite.model_dump_json().casefold()
                    if not any(prefix in content for prefix in prefixes):
                        with suppress(OSError):
                            save_snapshot(portable, suite)
            return combined
        except QualityReviewError as error:
            if checkpoint is None:
                raise
            rejection = checkpoint_rejection_identity(
                checkpoint,
                json.dumps(combined.model_dump(mode="json"), sort_keys=True),
                error.detail,
            )
            repeated = rejection in rejected_assemblies
            affected = _partition_findings(error.review, suites)
            for i, scoped_findings in affected.items():
                selected = groups[i]
                path = part_path(selected)
                if path is None:
                    raise RuntimeError(
                        "Partition repair requires a saved checkpoint."
                    ) from error
                candidate = suites[i]
                write_text_atomic(
                    path.with_suffix(".repair.json"),
                    json.dumps(
                        {
                            "candidate": candidate.model_dump(mode="json"),
                            "corrections": [json.dumps(scoped_findings)],
                            # A single reviewed file has an unambiguous edit boundary.
                            # Retain full generation for repeat and multi-file repairs.
                            "repair_reviewed": (
                                not repeated
                                and len(selected) > 1
                                and len(candidate.files) == 1
                            ),
                            **({"regenerate": True} if repeated else {}),
                        }
                    ),
                )
                path.unlink(missing_ok=True)
            if not affected or any(repairs[i] >= 2 for i in affected):
                error.rejected_build_checkpoint = rejection
                raise
            rejected_assemblies.add(rejection)
            if on_repair:
                on_repair()
            for i in affected:
                repairs[i] += 1


def verification_checkpoint(
    request: AIRequest,
    profile: BuildRuntimeProfile | None,
    root: Path,
    image_id: str,
    *,
    for_build_recovery: bool = False,
) -> Path:
    """Bind a reviewed suite to exact inputs, prompt, model and runtime image."""
    from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt

    # Build recovery still binds the full source. Only the QA cache may
    # ignore artifacts excluded from both verification generation and review.
    sources = (
        [(str(s.artifact_id), str(s.content)) for s in request.sources]
        if for_build_recovery
        else [
            (
                str(s.artifact_id),
                s.category,
                s.display_name,
                s.media_type,
                str(s.content),
            )
            for s in verification_context(request).sources
        ]
    )
    identity = json.dumps(
        {
            "version": "reviewed-verification-v10"
            if for_build_recovery
            else "reviewed-verification-v11",
            "policy": verification_policy_identity(),
            **(
                {"generation": generation_policy_identity()}
                if for_build_recovery
                else {}
            ),
            "model": request.model,
            "prompt": request.system_instruction,
            "thinking": request.thinking_level,
            "review": artifact_review_prompt("VerificationSuite"),
            "review_focus": load_agent_prompt(
                AgentPromptName.BUILD_VERIFICATION_REVIEW
            ),
            "contract_prompt": load_agent_prompt(
                AgentPromptName.BUILD_VERIFICATION_CONTRACT
            ),
            "review_model": gemini_config.GEMINI_REVIEW_MODEL or request.model,
            "review_thinking": gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            "messages": [json_safe_asdict(m) for m in request.messages],
            "case_features": _case_features(request, profile),
            "sources": sources,
            "runtime": profile.model_dump(mode="json") if profile else None,
            "image_id": image_id,
        },
        sort_keys=True,
    )
    return root / (hashlib.sha256(identity.encode()).hexdigest() + ".json")


def read_reviewed_suite(
    path: Path,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
) -> VerificationSuite | None:
    """Load exact reviewed cache entries only when they still cover the baseline."""
    try:
        suite = VerificationSuite.model_validate_json(path.read_text())
        validate_fixture_literals(suite.files)
        validate_suite(suite, cases, requirements, profile)
        return suite
    except FileNotFoundError, ValueError, SyntaxError:
        return None


def _prepared_contract_path(
    request: AIRequest,
    profile: BuildRuntimeProfile,
    root: Path,
    image_id: str,
    cases: set[str],
) -> Path:
    """Only the executable partitions depend on approved task assignments."""
    scoped = replace(
        request,
        sources=tuple(
            s for s in request.sources if s.category != "implementation_plan"
        ),
    )
    identity = verification_checkpoint(scoped, profile, root, image_id)
    digest = request_digest(scoped, None, policy=identity.name, cases=sorted(cases))
    return root / f"prepared-contract-{digest}.json"


async def prepare_verification_contract(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    profile: BuildRuntimeProfile,
    root: Path,
    image_id: str,
) -> None:
    """Publish only the reviewed contract, isolating all partial work from Build."""
    path = _prepared_contract_path(request, profile, root, image_id, cases)
    current, _ = _qa_request(request, profile)
    await _shared_contract(provider, current, cases, profile, path)


async def draft_verification(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
    *,
    cache_root: Path | None = None,
    image_id: str = "",
    priority_cases: frozenset[str] = frozenset(),
    on_contract_ready: Callable[[str], None] | None = None,
    on_priority_ready: Callable[[VerificationSuite], None] | None = None,
    on_repair: Callable[[], None] | None = None,
) -> VerificationSuite:
    """Reuse only a completed reviewed suite; failed generation never gets cached."""
    with nullcontext(cache_root) if cache_root else TemporaryDirectory() as root:
        path = verification_checkpoint(request, profile, Path(root), image_id)
        if suite := read_reviewed_suite(path, cases, requirements, profile):
            record_build_reuse("verification_suite")
            return suite
        suite = await _draft_verification(
            provider,
            request,
            cases,
            requirements,
            profile,
            path,
            reusable_parts=cache_root / "reviewed-parts" if cache_root else None,
            image_id=image_id,
            prepared=_prepared_contract_path(
                request, profile, path.parent, image_id, cases
            )
            if cache_root
            and profile
            and 0 < profile.verification_batch_size < len(cases)
            else None,
            priority_cases=priority_cases,
            on_contract_ready=on_contract_ready,
            on_priority_ready=on_priority_ready,
            on_repair=on_repair,
        )
        if cache_root:
            save_snapshot(path, suite)
        return suite
