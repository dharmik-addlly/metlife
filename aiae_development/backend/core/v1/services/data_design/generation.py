"""Generate the four governed Data Design deliverables.

This service prepares approved and raw evidence, invokes the configured provider with a
strict schema, validates cross references, and delegates atomic JSON persistence.
"""

import json
from dataclasses import replace
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import load_agent_prompt, render_prompt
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
from core.v1.services.data_design.persistence import DataDesignPersistence
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    RenderedDataDesign,
)
from core.v1.services.data_design.schemas import DataSourceCatalog
from core.v1.services.data_design.source_inventory import DataDesignSourceInventory
from core.v1.services.data_design.specs import SPECS, DataDesignSpec
from core.v1.services.data_design.tabular_evidence import prepare_workbooks
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.data_design import DataDesignArtifactResponse, DataDesignStep
from model.database.v1 import WorkItem
from utils.v1.errors import ProviderUnavailableError

_MAX_ATTEMPTS = 5


def _progress_stage(step: DataDesignStep) -> str:
    return "data_mapping" if step is DataDesignStep.SOURCES else f"data_{step.value}"


_FOCUSED_REVIEW = {
    DataDesignStep.MAPPING: (
        "Audit each feature_feasibility data_dependency=none claim against the "
        "requirement's actual reads, writes, authorization checks, returned fields, "
        "and UI state. Reusing another feature's mapped source does not make the "
        "requirement data-free. A rationale saying no NEW or UNIQUE data source "
        "is insufficient. Cite the existing relevant mappings or give a concrete "
        "reason no operational input, output, or state is involved. "
        "Focus on application-created records required by the approved stories. "
        "For EACH distinct contact decision, content review, communication attempt, "
        "hold and resume, handoff decision, and status history lifecycle, compare "
        "identity, state, time, and lead association with target_entities. A single "
        "Lead or MessageDraft text field is not a complete history. Report material "
        "missing records with exact story evidence; do not invent unsupported ones. "
        "Inspect every unmapped_fields reason: a field described as copied, retained, "
        "stored in raw staging, or used is mapped data, not an exclusion."
    ),
    DataDesignStep.FLOW: (
        "Independently trace EACH required source ingress and EACH permitted, denied, "
        "unknown, held, rejected, failed, retried, resumed, no-recipient, and handoff "
        "outcome supported by the evidence. Check that distinct paths have labeled "
        "transitions to reachable steps and that effects follow permission, timing "
        "and review checks. Flag a serial success chain that describes failure only "
        "in prose instead of routing it to a visible outcome. A staff registration, "
        "login, or logout step must not be a mandatory predecessor of uploaded-data "
        "ingress unless the source states that dependency. Distinct source files "
        "must enter as independent alternatives, not as one serial dependency."
    ),
    DataDesignStep.MODEL: (
        "Inspect EACH relationship status against source identifier semantics, "
        "matching evidence, keys, and cardinality. Check each endpoint minimum "
        "against the evidence and flag values filled in by assumption. Identical "
        "source and application field names cannot establish a verified join. "
        "Check that every distinct persisted decision, hold, attempt, event, and "
        "history required by the approved mapping and flow has a sufficient entity. "
        "Report material unsupported supported-links and missing lifecycles."
    ),
}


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
        requirement_ids = set(
            await session.scalars(
                select(WorkItem.item_key).where(
                    WorkItem.system_version_id == evidence.system_version_id,
                    WorkItem.item_type == "requirement",
                    WorkItem.status == "approved",
                )
            )
        )
        await session.commit()
        request = AIRequest(
            system_instruction=load_agent_prompt(spec.prompt),
            messages=(
                AIMessage(
                    role="user",
                    text=(
                        render_prompt(
                            "data_design/generation_messages",
                            "create_the_governed",
                            progress_name=f"{spec.progress_name}",
                            optional_detail=(
                                render_prompt(
                                    "data_design/generation_messages",
                                    "optional_detail_when",
                                )
                                if source_inventory is not None
                                else ""
                            ),
                        )
                    ),
                ),
                *evidence.review_messages,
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
            max_output_tokens=None,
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
            rendered,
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
    ) -> tuple[AIResult, RenderedDataDesign]:
        """Draft, check, review and refine a candidate before artifact staging."""
        step = spec.step
        is_mapping = step is DataDesignStep.MAPPING
        stage = _progress_stage(step)
        report_progress(
            progress,
            stage=stage,
            step="drafting",
            message=f"Creating {spec.progress_name}",
        )
        review_request = request
        result = None
        for attempt in range(_MAX_ATTEMPTS):
            missing_fields: set[str] = set()
            status_issue = ""
            try:
                result = await provider.generate(request)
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
                        (
                            *request.sources,
                            *(
                                evidence.raw_context.sources
                                if evidence.raw_context
                                else ()
                            ),
                        ),
                    )
                    rendered = DataDesignGenerationService._render(
                        spec, result.output, evidence, requirement_ids
                    )
                except ProviderUnavailableError as exc:
                    if is_mapping or exc.error_code != "provider_invalid_response":
                        raise
                    validation_error = exc
                try:
                    review_options = {}
                    if focus := _FOCUSED_REVIEW.get(step):
                        review_options["focus"] = focus
                    review_result = await review_artifact(
                        provider,
                        review_request,
                        result.output,
                        retry_invalid_response=is_mapping,
                        **review_options,
                    )
                except QualityReviewError as exc:
                    if validation_error is not None:
                        exc.detail = (
                            "Integrity: "
                            + getattr(
                                validation_error, "detail", validation_error.message
                            )
                            + "\n"
                            f"Quality: {exc.detail}"
                        )
                    raise
                if validation_error is not None:
                    raise validation_error
                if rendered is None:
                    raise RuntimeError(
                        "Data Design review produced no renderable output"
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
                    or (is_mapping and isinstance(exc, InvalidReviewResponseError))
                ):
                    raise
                correction = (
                    " Include every approved requirement ID in at least one "
                    "reachable flow step; represent unavailable behavior as a "
                    "decision or stop step rather than as operational."
                    if spec.step is DataDesignStep.FLOW
                    else ""
                )
                if missing_fields:
                    correction += (
                        " Preserve these exact source field names: "
                        + json.dumps(sorted(missing_fields), ensure_ascii=False)
                        + "."
                    )
                if status_issue:
                    correction += f" {status_issue}"
                if detail := getattr(exc, "detail", None):
                    correction += f" Fix this validation issue: {detail}"
                request = replace(
                    request,
                    thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                    messages=(
                        *review_request.messages,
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
                            text=(
                                render_prompt(
                                    "data_design/generation_messages",
                                    "the_previous_candidate_had_invalid_or_incomplete",
                                    correction=f"{correction}",
                                )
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
            issue = (
                "Discovery-only fields were marked verified without "
                "a verified field record."
            )
        for label, state in (
            ("existence", "verified"),
            ("access", "available"),
            ("sample_data", "available"),
        ):
            if any(
                getattr(item, label) == state for item in candidate.sources
            ) and not any(item[label] == state for item in inventory):
                issue = (
                    f"{label}={state} lacks technical evidence "
                    "in the reviewed inventory."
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
        inputs = {
            item.source.category: json.loads(item.source.content)
            for item in evidence.inputs
            if isinstance(item.source.content, str)
            and item.source.category
            in {"data_source_catalog", "data_mapping_feasibility", "data_flow_design"}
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
            return DataDesignRenderer.flow(output, requirement_ids, data_ids)
        mapping = inputs["data_mapping_feasibility"]
        return DataDesignRenderer.model(
            output,
            {item["entity_id"] for item in mapping["target_entities"]},
            {item["mapping_id"] for item in mapping["mappings"]},
            {
                item["entity_id"]: {field["name"] for field in item["fields"]}
                for item in mapping["target_entities"]
            },
        )


__all__ = ["DataDesignGenerationService"]
