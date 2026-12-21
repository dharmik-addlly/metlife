"""Generate the four governed Data Design deliverables.

This service prepares approved and raw evidence, invokes the configured provider with a
strict schema, validates cross references, and delegates atomic JSON persistence.
"""

import hashlib
import json
from dataclasses import asdict, replace
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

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
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    DataDesignEvidenceService,
)
from core.v1.services.data_design.mapping_batches import generate_mapping
from core.v1.services.data_design.mapping_repair import MappingRepair
from core.v1.services.data_design.persistence import DataDesignPersistence
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    RenderedDataDesign,
)
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    DataSourceInventoryDraft,
    EntityRelationshipDesign,
)
from core.v1.services.data_design.source_inventory import DataDesignSourceInventory
from core.v1.services.data_design.source_reconciliation import (
    qualify_catalog_evidence,
    reconcile_database_references,
)
from core.v1.services.data_design.specs import SPECS, DataDesignSpec
from core.v1.services.data_design.tabular_evidence import prepare_workbooks
from core.v1.services.lifecycle.evidence_queries import approved_requirement_items
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.services.requirements.baseline_contract import scenario_heading_ids
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.data_design import DataDesignArtifactResponse, DataDesignStep
from model.database.v1 import WorkItem
from utils.v1.errors import MappingRevisionRequired, ProviderUnavailableError

_MAX_ATTEMPTS = 5


def _progress_stage(step: DataDesignStep) -> str:
    """Map source feasibility work to the Field Mapping progress stage."""
    return "data_mapping" if step is DataDesignStep.SOURCES else f"data_{step.value}"


class DataDesignGenerationService:
    """Coordinate generation for one selected Data Design workflow step."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        step: DataDesignStep,
        *,
        progress: ProgressReporter | None = None,
        source_artifact_ids: list[UUID] | None = None,
        mapping_blocker: str | None = None,
    ) -> DataDesignArtifactResponse:
        """Generate, validate and persist one stage from exact approved evidence."""
        spec = SPECS[step]
        stage = _progress_stage(step)
        report_progress(
            progress,
            stage=stage,
            step="preparing_sources",
            message=f"Preparing approved information for {spec.progress_name}",
        )
        evidence = await DataDesignEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            step=step,
            input_kinds=spec.input_kinds,
            output_kind=spec.kind,
            progress=progress,
            source_artifact_ids=source_artifact_ids,
        )
        if step is DataDesignStep.MAPPING and mapping_blocker:
            evidence = replace(
                evidence,
                review_messages=(
                    *evidence.review_messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "data_design/generation_messages",
                            "verified_mapping_blocker",
                            blocker=mapping_blocker,
                        ),
                    ),
                ),
            )
        raw_context = (
            await prepare_workbooks(evidence.raw_context, session, storage, provider)
            if evidence.raw_context is not None
            else None
        )
        tabular_profiles = (
            tuple(
                source
                for source in raw_context.sources
                if source.category == "tabular_profile"
            )
            if raw_context
            else ()
        )
        source_inventory = None
        if raw_context is not None:
            if step is DataDesignStep.SOURCES and (
                any(
                    isinstance(item.content, bytes)
                    or LargeSourceEvidence._bytes(item.content)
                    > gemini_config.GEMINI_MAX_PREPARED_SOURCE_BYTES
                    for item in raw_context.sources
                )
            ):
                source_inventory = await DataDesignSourceInventory.build(
                    raw_context,
                    provider,
                    storage,
                    progress=progress,
                    stage=stage,
                )
                raw_context = None
            else:
                raw_context = await LargeSourceEvidence.prepare(
                    raw_context,
                    provider,
                    storage,
                    purpose="data_design",
                    preserve_workflow=step is DataDesignStep.FLOW,
                    progress=progress,
                    progress_stage=stage,
                )
        source_ids = (
            [str(item.artifact_id) for item in evidence.raw_context.object_identities]
            if evidence.raw_context is not None
            else []
        )
        evidence_ids = [str(item.artifact_id) for item in evidence.inputs]
        source_selection = (
            ExecutionService.encode_source_selection(evidence.source_artifact_ids)
            if step is DataDesignStep.SOURCES
            and evidence.source_artifact_ids is not None
            else ",".join([*evidence_ids, *source_ids])
        )
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type=spec.kind,
            agent_key=spec.prompt.value,
            step_key="generate",
            input_hash=evidence.fingerprint,
            source_selection_text=source_selection,
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=spec.prompt_version,
            correlation_id=correlation_id,
        )
        requirement_ids: set[str] = set()
        scenario_ids: set[str] = set()
        requirements = next(
            item
            for item in evidence.inputs
            if item.source.category == "requirement_baseline"
        )
        items = approved_requirement_items(
            evidence.system_version_id, requirements.artifact_id
        )
        if step is DataDesignStep.FLOW:
            rows = await session.execute(
                items.with_only_columns(WorkItem.item_key, WorkItem.acceptance_criteria)
            )
            for key, criteria in rows:
                requirement_ids.add(key)
                scenario_ids.update(scenario_heading_ids(criteria or "", key))
        else:
            requirement_ids.update(
                await session.scalars(items.with_only_columns(WorkItem.item_key))
            )
        await session.commit()
        request = AIRequest(
            system_instruction=load_agent_prompt(spec.prompt),
            messages=(
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "data_design/generation_messages",
                        "create_the_governed",
                        progress_name=spec.progress_name,
                        optional_detail=(
                            render_prompt(
                                "data_design/generation_messages",
                                "optional_detail_when",
                            )
                            if source_inventory is not None
                            else ""
                        ),
                    ),
                ),
                *evidence.generation_messages,
            ),
            sources=(
                *(item.source for item in evidence.inputs),
                *((evidence.prior.source,) if evidence.prior is not None else ()),
                *((raw_context.sources) if raw_context is not None else ()),
                *((source_inventory,) if source_inventory is not None else ()),
            ),
            response_schema=spec.schema,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=spec.prompt_version,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )
        try:
            result, rendered = await DataDesignGenerationService._draft(
                provider,
                request,
                evidence,
                spec,
                requirement_ids,
                tabular_profiles,
                source_inventory,
                progress,
                scenario_ids=scenario_ids,
                storage=storage,
                correlation_id=correlation_id,
            )
        except BaseException as exc:
            await fail_provider(session, handle, exc)
        try:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                message=f"Saving {spec.progress_name}",
            )
            staged = await GeneratedArtifactService.stage_json(
                storage,
                rendered.structured_json,
                session=session,
                handle=handle,
            )
        except BaseException:
            await fail_staging(session, handle)
            raise
        response = await DataDesignPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            staged,
            storage,
            handle,
            spec,
            correlation_id,
            result,
        )
        report_progress(
            progress,
            stage=stage,
            step="completed",
            status="completed",
            message=(
                "Data sources reviewed; assessing field mapping and feasibility"
                if step is DataDesignStep.SOURCES
                else f"{spec.progress_name.title()} is ready for review"
            ),
        )
        return response

    @staticmethod
    async def _draft(
        provider: AIProvider,
        request: AIRequest,
        evidence: DataDesignEvidence,
        spec: DataDesignSpec,
        requirement_ids: set[str],
        tabular_profiles: tuple[AISource, ...],
        source_inventory: AISource | None,
        progress: ProgressReporter | None,
        *,
        scenario_ids: set[str] | None = None,
        storage: ArtifactStorage | None = None,
        correlation_id: UUID | None = None,
    ) -> tuple[AIResult, RenderedDataDesign]:
        """Draft, check, review and refine a candidate before artifact staging."""
        step = spec.step
        stage = _progress_stage(step)
        report_progress(
            progress,
            stage=stage,
            step="drafting",
            message=f"Creating {spec.progress_name}",
        )
        reviewed_sources = (
            DataSourceInventoryDraft.model_validate_json(
                source_inventory.content
            ).sources
            if source_inventory is not None
            else []
        )
        generation_messages = request.messages
        review_request = request
        review_options = {}
        if step in {DataDesignStep.MAPPING, DataDesignStep.FLOW, DataDesignStep.MODEL}:
            # Require approved baseline IDs without making every raw source ID in scope.
            review_options.update(
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                required_coverage_ids=requirement_ids | (scenario_ids or set()),
            )
        if step is DataDesignStep.MAPPING:
            review_options["focus"] = render_prompt(
                "data_design/generation_messages", "data_mapping_review_focus"
            )
        elif step is DataDesignStep.FLOW:
            review_options["focus"] = load_agent_prompt(
                AgentPromptName.DATA_FLOW_REVIEWER
            )
        elif step is DataDesignStep.MODEL:
            review_options["focus"] = render_prompt(
                "data_design/generation_messages", "data_model_review_focus"
            )
        if step in {DataDesignStep.MAPPING, DataDesignStep.FLOW, DataDesignStep.MODEL}:
            review_options["include_generation_contract"] = False
            review_request = replace(
                request,
                messages=evidence.generation_messages,
                sources=tuple(
                    source
                    for source in request.sources
                    if evidence.prior is None
                    or source.artifact_id != evidence.prior.artifact_id
                ),
            )
        result = None
        resume = None
        review_checkpoint = None
        saved = None
        if storage is not None and correlation_id is not None:
            identity = json.dumps(
                {
                    "inputs": evidence.fingerprint,
                    "model": request.model,
                    "thinking": request.thinking_level,
                    "instruction": request.system_instruction,
                    "messages": [
                        (message.role, message.text) for message in request.messages
                    ],
                    "sources": [
                        (
                            str(source.artifact_id),
                            hashlib.sha256(
                                source.content.encode()
                                if isinstance(source.content, str)
                                else source.content
                            ).hexdigest(),
                        )
                        for source in request.sources
                    ],
                    "version": request.prompt_version,
                },
                sort_keys=True,
            )
            key = hashlib.sha256(identity.encode()).hexdigest()
            review_checkpoint = (
                f"data-design/review/{correlation_id}/{step.value}/{key}.json"
            )
            saved = await read_json(storage, review_checkpoint, 5_000_000)
            if saved is not None:
                try:
                    resume = AIResult(
                        **{
                            **saved,
                            "output": spec.schema.model_validate(saved["output"]),
                        }
                    )
                except KeyError, TypeError, ValidationError:
                    resume = None
                    await storage.delete(review_checkpoint)
                    saved = None
        evidence_sources = (
            *request.sources,
            *(evidence.raw_context.sources if evidence.raw_context else ()),
        )
        prior_conflicts: dict[str, str] = {}
        repair = None
        for attempt in range(_MAX_ATTEMPTS):
            missing_fields: set[str] = set()
            status_issue = ""
            integrity_detail = None
            try:
                if resume is not None:
                    result = resume
                elif step is DataDesignStep.MAPPING:
                    result = await generate_mapping(
                        provider,
                        request,
                        requirement_ids,
                        progress,
                        lambda output: DataDesignGenerationService._render(
                            spec, output, evidence, requirement_ids
                        ),
                        evidence_sources,
                        repair=repair,
                    )
                else:
                    result = await provider.generate(request)
                resume = None
                if isinstance(result.output, DataSourceCatalog):
                    sources = reconcile_database_references(
                        result.output.sources, reviewed_sources
                    )
                    result = replace(
                        result,
                        output=result.output.model_copy(
                            update={
                                "sources": qualify_catalog_evidence(
                                    sources, tabular_profiles
                                )
                            }
                        ),
                    )
                if source_inventory is not None:
                    missing_fields, status_issue = (
                        DataDesignGenerationService._inventory_issues(
                            DataSourceCatalog.model_validate(result.output),
                            source_inventory,
                        )
                    )
                    if missing_fields or status_issue:
                        raise ProviderUnavailableError("provider_invalid_response")
                report_progress(
                    progress,
                    stage=stage,
                    step="checking",
                    message=f"Checking {spec.progress_name} and traceability",
                )
                validation_error = None
                rendered = None
                try:
                    if step is DataDesignStep.SOURCES:
                        DataDesignRenderer.source_profiles(
                            result.output, tabular_profiles
                        )
                    DataDesignRenderer.reference_ids(
                        result.output,
                        evidence_sources,
                    )
                    rendered = DataDesignGenerationService._render(
                        spec, result.output, evidence, requirement_ids
                    )
                except ProviderUnavailableError as exc:
                    if (
                        step is not DataDesignStep.SOURCES
                        or exc.error_code != "provider_invalid_response"
                    ):
                        raise
                    validation_error = exc
                if (
                    storage is not None
                    and review_checkpoint is not None
                    and rendered is not None
                    and saved is None
                ):
                    saved = asdict(
                        replace(result, output=result.output.model_dump(mode="json"))
                    )
                    await save_json(storage, review_checkpoint, saved)
                try:
                    review_result = await review_artifact(
                        provider,
                        review_request,
                        result.output,
                        storage=storage,
                        **review_options,
                    )
                except QualityReviewError:
                    if validation_error is not None:
                        integrity_detail = getattr(
                            validation_error, "detail", validation_error.message
                        )
                    raise
                if validation_error is not None:
                    raise validation_error
                if rendered is None:
                    raise RuntimeError(
                        "Data Design review produced no renderable output"
                    )
                if (
                    storage is not None
                    and review_checkpoint is not None
                    and saved is not None
                ):
                    await storage.delete(review_checkpoint)
                    saved = None
                if (
                    isinstance(result.output, EntityRelationshipDesign)
                    and result.output.mapping_blockers
                ):
                    details = "\n".join(
                        f"{item.flow_step_id}: {item.reason}"
                        for item in result.output.mapping_blockers
                    )
                    raise MappingRevisionRequired(
                        "Update and approve Field Mapping before generating the ER "
                        f"diagram.\n{details}"
                    )
                result = replace(
                    result,
                    input_token_count=(result.input_token_count or 0)
                    + (review_result.input_token_count or 0),
                    output_token_count=(result.output_token_count or 0)
                    + (review_result.output_token_count or 0),
                    cached_input_token_count=(result.cached_input_token_count or 0)
                    + (review_result.cached_input_token_count or 0),
                    latency_ms=result.latency_ms + review_result.latency_ms,
                )
                return result, rendered
            except ProviderUnavailableError as exc:
                if (
                    exc.error_code != "provider_invalid_response"
                    or attempt == _MAX_ATTEMPTS - 1
                    or isinstance(exc, InvalidReviewResponseError)
                ):
                    raise
                if (
                    storage is not None
                    and review_checkpoint is not None
                    and saved is not None
                ):
                    await storage.delete(review_checkpoint)
                    saved = None
                correction = ""
                if missing_fields:
                    correction += render_prompt(
                        "data_design/generation_messages",
                        "retry_missing_source_fields",
                        field_names=json.dumps(
                            sorted(missing_fields), ensure_ascii=False
                        ),
                    )
                if status_issue:
                    correction += f" {status_issue}"
                if detail := getattr(exc, "detail", None):
                    if integrity_detail is not None:
                        detail = f"Integrity: {integrity_detail}\nQuality: {detail}"
                    correction += render_prompt(
                        "data_design/generation_messages",
                        "retry_validation_issue",
                        detail=detail,
                    )
                if prior_conflicts:
                    correction += render_prompt(
                        "data_design/generation_messages",
                        "prior_catalog_conflicts",
                        conflicts=json.dumps(prior_conflicts, ensure_ascii=False),
                    )
                if step is DataDesignStep.SOURCES and isinstance(
                    exc, QualityReviewError
                ):
                    # Earlier source IDs and array positions may now point to
                    # different rows. Retain the decision, not the old location.
                    for check in exc.review.decision_checks:
                        if check.status == "conflict":
                            prior_conflicts[check.pending_decision] = check.explanation
                if (
                    step is DataDesignStep.MAPPING
                    and gemini_config.AIAE_MAPPING_SCOPED_REPAIR_ENABLED
                    and repair is None
                    and isinstance(exc, QualityReviewError)
                    and result is not None
                ):
                    repair = MappingRepair.from_findings(
                        result.output, exc.review.findings
                    )
                else:
                    # A failed partial correction may require a different target plan.
                    repair = None
                request = replace(
                    request,
                    thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                    messages=(
                        *generation_messages,
                        *(
                            [
                                AIMessage(
                                    role="assistant",
                                    text=result.output.model_dump_json(),
                                )
                            ]
                            if result is not None
                            else []
                        ),
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "data_design/generation_messages",
                                "replace_invalid_candidate",
                                correction=correction,
                            ),
                        ),
                    ),
                )
        raise AssertionError("Unreachable Data Design generation attempt")

    @staticmethod
    def _inventory_issues(
        candidate: DataSourceCatalog, source_inventory: AISource
    ) -> tuple[set[str], str]:
        """Keep verified field names and reject unsupported source status claims."""
        inventory = json.loads(source_inventory.content)["sources"]
        verified = {
            field["name"].casefold()
            for item in inventory
            for field in item["fields"]
            if field["availability"] == "verified"
        }
        present = {
            field.name.casefold() for item in candidate.sources for field in item.fields
        }
        issue = ""
        if any(
            field.availability == "verified" and field.name.casefold() not in verified
            for item in candidate.sources
            for field in item.fields
        ):
            issue = render_prompt(
                "data_design/generation_messages", "inventory_unverified_fields"
            )
        for label, state in (
            ("existence", "verified"),
            ("access", "available"),
            ("sample_data", "available"),
        ):
            if any(
                getattr(item, label) == state for item in candidate.sources
            ) and not any(item[label] == state for item in inventory):
                issue = render_prompt(
                    "data_design/generation_messages",
                    "inventory_unsupported_status",
                    label=label,
                    state=state,
                )
        return verified - present, issue

    @staticmethod
    def _render(
        spec: DataDesignSpec,
        output: BaseModel,
        evidence: DataDesignEvidence,
        requirement_ids: set[str],
    ) -> RenderedDataDesign:
        """Select the integrity checks for the active Data Design step."""
        if spec.step is DataDesignStep.SOURCES:
            return DataDesignRenderer.sources(output, requirement_ids)
        categories = {
            DataDesignStep.MAPPING: {"data_source_catalog"},
            DataDesignStep.FLOW: {"data_source_catalog", "data_mapping_feasibility"},
            DataDesignStep.MODEL: {"data_mapping_feasibility"},
        }[spec.step]
        blockers = (
            output.mapping_blockers
            if isinstance(output, EntityRelationshipDesign)
            else []
        )
        if blockers:
            categories.add("data_flow_design")
        inputs = {
            item.source.category: json.loads(item.source.content)
            for item in evidence.inputs
            if isinstance(item.source.content, str)
            and item.source.category in categories
        }
        if spec.step is DataDesignStep.MAPPING:
            catalog_sources = inputs["data_source_catalog"]["sources"]
            source_fields = {
                item["source_id"]: {field["name"] for field in item["fields"]}
                for item in catalog_sources
            }
            ready_sources = {
                item["source_id"]
                for item in catalog_sources
                if (
                    item["existence"] == "verified"
                    and item["access"] == "available"
                    and item["sample_data"] in {"available", "not_applicable"}
                )
                or (
                    item.get("origin") == "application_created"
                    and item.get("creation_authority")
                    and all(
                        field["availability"] != "unknown" for field in item["fields"]
                    )
                )
            }
            return DataDesignRenderer.mapping(
                output, source_fields, requirement_ids, ready_sources
            )
        if spec.step is DataDesignStep.FLOW:
            catalog = inputs["data_source_catalog"]
            mapping = inputs["data_mapping_feasibility"]
            data_ids = {
                *(item["source_id"] for item in catalog["sources"]),
                *(item["mapping_id"] for item in mapping["mappings"]),
                *(item["entity_id"] for item in mapping["target_entities"]),
            }
            flow = DataDesignRenderer.flow(output, requirement_ids, data_ids)
            used = {
                ref
                for step in output.steps
                for ref in (*step.input_ids, *step.output_ids)
            }
            used.update(
                row["target_entity_id"]
                for row in mapping["mappings"]
                if row["mapping_id"] in used
            )
            for entity in mapping["target_entities"]:
                if entity.get("state_role") and entity["entity_id"] not in used:
                    raise DataDesignValidationError(
                        f"Show the read or write of {entity['entity_id']} "
                        f"({entity['state_role']}) in step inputs or outputs."
                    )
            return flow
        mapping = inputs["data_mapping_feasibility"]
        if blockers:
            flow_steps = {
                item["step_id"] for item in inputs["data_flow_design"]["steps"]
            }
            for blocker in blockers:
                if blocker.flow_step_id not in flow_steps:
                    raise DataDesignValidationError(
                        "Each mapping blocker needs an approved flow step ID. "
                        f"Check {blocker.flow_step_id}."
                    )
        return DataDesignRenderer.model(
            output,
            {item["entity_id"] for item in mapping["target_entities"]},
            {
                item["mapping_id"]: (item["target_entity_id"], item["target_field"])
                for item in mapping["mappings"]
            },
            {
                item["entity_id"]: {field["name"] for field in item["fields"]}
                for item in mapping["target_entities"]
            },
            state_roles={
                item["entity_id"]: item["state_role"]
                for item in mapping["target_entities"]
                if item.get("state_role")
            },
        )


__all__ = ["DataDesignGenerationService"]
