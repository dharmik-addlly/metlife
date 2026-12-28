"""Prepare named test records before the build runs.

Validate isolated additions against the approved model and test cases.
Use the repaired fixture for execution while preserving the approved dataset.
"""

import json
import re
from dataclasses import replace

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIResult,
    request_digest,
)
from core.v1.services.agents.runtime.draft_groups import read_draft, save_draft
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.fixture_auth import (
    build_snapshot_cases,
    prepare_fixture_auth,
    seed_account_cases,
)
from core.v1.services.delivery_stages.fixture_groups import (
    fixture_groups,
    repair_fixture_groups,
)
from core.v1.services.delivery_stages.fixture_repair import (
    InvalidFixtureRevisionError,
    fixture_errors,
    include_isolated_fixture_parents,
    normalize_fixture_blanks,
)
from core.v1.services.delivery_stages.fixture_review import (
    FixtureReviewScope,
    review_fixture_batches,
)
from core.v1.services.delivery_stages.schemas import CaseFixture, SyntheticDataset
from core.v1.services.delivery_stages.validation import (
    approved_fixture_totals,
    named_preconditions,
    validate_dataset,
    validate_fixture_coverage,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.preflight import require_named_fixtures
from core.v1.services.requirements.case_baseline import case_sections, deferred_tests
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ConflictError, ProviderUnavailableError


async def prepare_named_records(
    evidence: ApprovedEvidence,
    provider: AIProvider,
    storage: ArtifactStorage,
    usage: list[AIResult],
    progress: ProgressReporter | None,
) -> ApprovedEvidence:
    """Repair missing setup data while preserving approved inputs."""
    sources = {item.category: item for item in evidence.execution_sources()}
    baseline = str(sources["test_case_baseline"].content)
    deferred = deferred_tests(baseline)
    cases = {
        key: text
        for key, text in case_sections(baseline).items()
        if key not in deferred
    }
    named = {key: text for key, text in cases.items() if named_preconditions(text)}
    if not named:
        return evidence
    source = sources["synthetic_dataset"]
    original = SyntheticDataset.model_validate_json(source.content)
    if original.origin != "generated" or any(
        not isinstance(item, CaseFixture) or item.seed_mode != "isolated"
        for item in original.scenario_coverage
    ):
        # Uploaded and shared datasets cannot receive isolated row additions.
        # Check them before scheduling any plan audit or generation work.
        require_named_fixtures(baseline, str(source.content))
        return evidence
    subset = original.model_copy(
        update={
            "scenario_coverage": [
                item for item in original.scenario_coverage if item.test_id in named
            ]
        }
    )
    try:
        validate_fixture_coverage(subset, named)
    except ProviderUnavailableError as error:
        detail = error.detail
    else:
        return evidence
    targets = set()
    for line in detail.splitlines():
        match = re.match(r"^(TC-\d+) must seed named prerequisite records: ", line)
        if not match:
            raise ConflictError(detail)
        targets.add(match[1])

    design = sources["entity_relationship_design"]
    model = EntityRelationshipDesign.model_validate_json(design.content)
    totals = approved_fixture_totals(
        cases, {e.entity_id: e.name for e in model.entities}
    )
    # The writer and host must agree on which new rows may represent accounts
    # that the application provisions at runtime without a stored credential.
    targeted = {key: cases[key] for key in sorted(targets)}
    snapshot_cases = build_snapshot_cases(original, targeted)
    accounts = seed_account_cases(targeted)
    setup = render_prompt("synthetic_test_data/fixture_messages", "build_named_records")
    if snapshot_cases or accounts:
        setup += "\n" + render_prompt(
            "synthetic_test_data/fixture_messages",
            "build_seed_accounts",
            accounts=json.dumps(accounts),
            snapshots=json.dumps(sorted(snapshot_cases)),
        )
    base = initial_request(evidence)
    request = replace(
        base,
        system_instruction=load_agent_prompt(AgentPromptName.SYNTHETIC_DATA),
        prompt_version="build-fixture-repair-v1",
        response_schema=SyntheticDataset,
        sources=(
            sources["requirement_baseline"],
            design,
            replace(sources["test_case_baseline"], content="".join(cases.values())),
        ),
        messages=(*evidence.generation_messages, AIMessage("user", setup)),
    )
    review = replace(
        request,
        system_instruction=load_agent_prompt(AgentPromptName.SYNTHETIC_DATA_REVIEWER),
        messages=evidence.generation_messages,
    )
    identity = request_digest(
        request,
        provider,
        approved=evidence.fingerprint,
        data=original.model_dump_json(),
        reviewer=review.system_instruction,
    )
    key = f"build-fixtures/{identity}.json"
    prior = {c.test_id: c for c in original.scenario_coverage}

    def validate(candidate: SyntheticDataset) -> None:
        """Check the complete catalog and ensure the patch is strictly additive."""
        if len(candidate.tables) != len(original.tables):
            raise InvalidFixtureRevisionError("Preserve every approved table.")
        added = set()
        for before, after in zip(original.tables, candidate.tables, strict=True):
            count = len(before.rows)
            if (
                before.model_dump(exclude={"rows"})
                != after.model_dump(exclude={"rows"})
                or after.rows[:count] != before.rows
            ):
                raise InvalidFixtureRevisionError(
                    f"Preserve all existing rows and columns of {before.entity_id}."
                )
            added.update(
                (before.entity_id, index)
                for index in range(count + 1, len(after.rows) + 1)
            )
        used = set()
        for case in candidate.scenario_coverage:
            if not isinstance(case, CaseFixture) or case.test_id not in prior:
                raise InvalidFixtureRevisionError(
                    "Preserve the original case inventory."
                )
            if case.test_id not in targets:
                if case != prior[case.test_id]:
                    raise InvalidFixtureRevisionError(
                        "Preserve unrelated fixture setups."
                    )
                continue
            if case.seed_mode != "isolated" or case.disposition != "fixture":
                raise InvalidFixtureRevisionError("Keep the repaired setup isolated.")
            used.update((row.entity_id, row.row) for row in case.rows)
        if not added <= used:
            raise InvalidFixtureRevisionError("Reference every added row in its case.")
        report = validate_dataset(candidate, model)
        if not report["ok"]:
            raise InvalidFixtureRevisionError(fixture_errors(report["errors"]))
        validate_fixture_coverage(candidate, cases, approved_totals=totals)

    cached = await read_draft(storage, key, request, validate)
    if cached is not None:
        return replace(
            evidence,
            execution_fixture=replace(source, content=cached.output.model_dump_json()),
        )
    report_progress(
        progress,
        stage="build",
        step="test_setup",
        message="Preparing missing test records for " + ", ".join(sorted(targets)),
    )
    groups = fixture_groups(original, [detail], request) or [detail]
    feedback = ""
    for attempt in range(4):
        current = (
            replace(request, messages=(*request.messages, AIMessage("user", feedback)))
            if feedback
            else request
        )
        try:
            candidate = await repair_fixture_groups(
                provider,
                current,
                original,
                groups,
                usage,
                storage=storage,
                scope=identity,
            )
            normalize_fixture_blanks(candidate, model)
            include_isolated_fixture_parents(candidate, model)
            lengths = {t.entity_id: len(t.rows) for t in original.tables}
            runtime_accounts = {
                (ref.entity_id, ref.row)
                for case in candidate.scenario_coverage
                if isinstance(case, CaseFixture)
                and case.test_id in snapshot_cases
                and re.search(
                    r"\b(?:provision|register|create)\b",
                    case.execution_input or "",
                    re.I,
                )
                for ref in case.rows
                if ref.row > lengths[ref.entity_id]
            }
            prepare_fixture_auth(candidate, cases, runtime_accounts=runtime_accounts)
            validate(candidate)
            await review_fixture_batches(
                provider,
                review,
                candidate,
                set(cases),
                storage,
                usage,
                None,
                affected=FixtureReviewScope(targets, catalog_changed=False),
            )
        except ProviderUnavailableError as error:
            if error.error_code != "provider_invalid_response" or attempt == 3:
                raise
            feedback = (
                error.repair_detail
                if isinstance(error, QualityReviewError)
                else getattr(error, "detail", error.message)
            )
            report_progress(
                progress,
                stage="build",
                step="test_setup",
                message=f"Correcting the isolated test records, pass {attempt + 2}",
            )
            continue
        await save_draft(storage, key, candidate)
        report_progress(
            progress,
            stage="build",
            step="test_setup",
            status="completed",
            message="Verified isolated test records for " + ", ".join(sorted(targets)),
        )
        return replace(
            evidence,
            execution_fixture=replace(source, content=candidate.model_dump_json()),
        )
    raise AssertionError("Unreachable fixture repair attempt")
