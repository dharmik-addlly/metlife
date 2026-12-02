"""Generate, review and repair one draft, reusing only fully reviewed cached results.

Cache identities include the prompt, model, exact evidence and prior draft/feedback.
Retries reuse completed inventory/application drafts. Persistence still checks
current authority.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import replace
from inspect import isawaitable

from pydantic import BaseModel, ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import review_artifact
from core.v1.services.prototype.application_revision import (
    PrototypeApplicationRevision,
    apply_revision,
    revision_request,
)
from core.v1.services.prototype.schemas import PrototypeApplication
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import ProviderUnavailableError


async def reviewed_draft(
    provider: AIProvider,
    request: AIRequest,
    check: Callable,
    focus: str,
    usage: list[AIResult],
    progress: ProgressReporter | None,
    storage: ArtifactStorage | None = None,
    *,
    stage: str = "prototype",
    max_attempts: int = 3,
    initial_candidate: BaseModel | None = None,
    coverage_subjects: Callable[[BaseModel], dict[str, tuple[str, str]]] | None = None,
) -> BaseModel:
    """Reuse or produce one structurally and semantically checked model output."""
    identity = json.dumps(
        {
            "contract": "prototype-draft-v4",
            "prompt": request.system_instruction,
            "version": request.prompt_version,
            "model": request.model,
            "focus": focus,
            **({"subject_review": "bound-claims-v2"} if coverage_subjects else {}),
            "review_model": gemini_config.GEMINI_REVIEW_MODEL,
            "review_prompt": load_agent_prompt(AgentPromptName.ARTIFACT_QUALITY_REVIEW),
            "review_thinking": gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            "schema": request.response_schema.model_json_schema(),
            "messages": [(m.role, m.text) for m in request.messages],
            "sources": [
                (str(s.artifact_id), s.category, str(s.content))
                for s in request.sources
            ],
        },
        sort_keys=True,
    )
    key = "prototype-cache/" + hashlib.sha256(identity.encode()).hexdigest() + ".json"
    if storage is not None:
        cached = await read_json(storage, key, 5_000_000)
        if cached is not None:
            try:
                output = request.response_schema.model_validate(cached)
                checked = check(output)
                if isawaitable(checked):
                    await checked
                return output
            except ValidationError:
                pass
            except ProviderUnavailableError as error:
                if error.error_code != "provider_invalid_response":
                    raise
    current = request
    rejected = 0
    feedback_history = []
    repair_candidate = initial_candidate
    repair_key = key + ".repair.json"
    if storage is not None:
        saved = await read_json(storage, repair_key, 5_000_000)
        if saved:
            try:
                candidate = request.response_schema.model_validate(saved["candidate"])
                repair_candidate = candidate
                detail = saved["feedback"]
                if not isinstance(detail, str):
                    raise ValueError
                feedback_history = saved.get("feedback_history", [detail])
                if not isinstance(feedback_history, list) or not all(
                    isinstance(item, str) for item in feedback_history
                ):
                    raise ValueError
                rejected = int(saved.get("rejected_candidates", 0))
                current = replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(role="assistant", text=candidate.model_dump_json()),
                        AIMessage(
                            role="user",
                            text="Continue repairing this rejected draft. Verify all "
                            "prior findings against the current candidate and preserve "
                            "valid structure and behavior:\n"
                            + "\n".join(feedback_history),
                        ),
                    ),
                )
            except ValidationError, KeyError, ValueError, TypeError:
                pass
    for attempt in range(max_attempts):
        try:
            generated_request = (
                revision_request(current, repair_candidate)
                if isinstance(repair_candidate, PrototypeApplication)
                else current
            )
            result = await provider.generate(generated_request)
            usage.append(result)
            output = (
                apply_revision(
                    repair_candidate,
                    PrototypeApplicationRevision.model_validate(result.output),
                )
                if isinstance(repair_candidate, PrototypeApplication)
                else current.response_schema.model_validate(result.output)
            )
            repair_candidate = output
            checked = check(output)
            if isawaitable(checked):
                await checked
            review_options = (
                {"coverage_subjects": coverage_subjects(output)}
                if coverage_subjects is not None
                else {}
            )
            usage.append(
                await review_artifact(
                    provider, current, output, focus=focus, **review_options
                )
            )
            if storage is not None:
                await save_json(storage, key, output.model_dump(mode="json"))
                await save_json(
                    storage,
                    key + ".feedback.json",
                    {
                        "rejected_candidates": rejected,
                        "status": "reviewed",
                        "candidate_sha256": hashlib.sha256(
                            output.model_dump_json().encode()
                        ).hexdigest(),
                    },
                )
                await storage.delete(repair_key)
            return output
        except ProviderUnavailableError as exc:
            if exc.error_code != "provider_invalid_response":
                raise
            rejected += 1
            detail = getattr(exc, "detail", "Invalid structured response.")
            feedback_history.append(detail)
            if storage is not None and repair_candidate is not None:
                await save_json(
                    storage,
                    repair_key,
                    {
                        "candidate": repair_candidate.model_dump(mode="json"),
                        "feedback": detail,
                        "feedback_history": feedback_history,
                        "rejected_candidates": rejected,
                    },
                )
            if attempt == max_attempts - 1:
                raise
            report_progress(
                progress,
                stage=stage,
                step="refining",
                message=f"Refining {stage} after validation and review",
            )
            current = replace(
                request,
                messages=(
                    *request.messages,
                    *(
                        (
                            AIMessage(
                                role="assistant",
                                text=repair_candidate.model_dump_json(),
                            ),
                        )
                        if repair_candidate is not None
                        else ()
                    ),
                    AIMessage(
                        role="user",
                        text="Return a corrected complete replacement. "
                        "Preserve valid structure and working behaviors. Verify all "
                        "prior findings against the current candidate, keeping "
                        "unresolved clauses in scope:\n" + "\n".join(feedback_history),
                    ),
                ),
            )
    raise AssertionError("Unreachable generation attempt")
