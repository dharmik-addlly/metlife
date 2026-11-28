"""Generate, review and repair one draft, reusing only fully reviewed cached results.

Cache identities include the prompt, model, exact evidence and prior draft/feedback.
Retries reuse completed inventory/application drafts. Persistence still checks
current authority.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import replace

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
from core.v1.services.context.source_cache import read_json, save_json
from core.v1.storage.artifact_storage import ArtifactStorage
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
) -> BaseModel:
    """Reuse or produce one structurally and semantically checked model output."""
    identity = json.dumps(
        {
            "contract": "prototype-draft-v3",
            "prompt": request.system_instruction,
            "version": request.prompt_version,
            "model": request.model,
            "focus": focus,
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
                check(output)
                return output
            except ValidationError, ProviderUnavailableError:
                pass
    current = request
    rejected = 0
    repair_key = key + ".repair.json"
    if storage is not None:
        saved = await read_json(storage, repair_key, 5_000_000)
        if saved:
            try:
                candidate = request.response_schema.model_validate(saved["candidate"])
                detail = saved["feedback"]
                if not isinstance(detail, str):
                    raise ValueError
                rejected = int(saved.get("rejected_candidates", 0))
                current = replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(role="assistant", text=candidate.model_dump_json()),
                        AIMessage(
                            role="user",
                            text="Continue repairing this rejected draft. " + detail,
                        ),
                    ),
                )
            except ValidationError, KeyError, ValueError, TypeError:
                pass
    for attempt in range(max_attempts):
        result = None
        try:
            result = await provider.generate(current)
            usage.append(result)
            output = current.response_schema.model_validate(result.output)
            check(output)
            usage.append(await review_artifact(provider, request, output, focus=focus))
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
            if storage is not None and result is not None:
                await save_json(
                    storage,
                    repair_key,
                    {
                        "candidate": result.output.model_dump(mode="json"),
                        "feedback": getattr(
                            exc, "detail", "Invalid structured response."
                        ),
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
                                role="assistant", text=result.output.model_dump_json()
                            ),
                        )
                        if result
                        else ()
                    ),
                    AIMessage(
                        role="user",
                        text="Return a corrected complete replacement. "
                        + getattr(exc, "detail", "Invalid structured response."),
                    ),
                ),
            )
    raise AssertionError("Unreachable generation attempt")
