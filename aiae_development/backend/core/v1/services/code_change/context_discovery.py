"""Discover repository evidence for a requested change.

Bound reads and searches while preserving source identities for later review.
"""

import hashlib
import json

from config.v1.code_change_config import CodeChangeConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.repository_context import (
    read_context_files,
    require_base,
)
from core.v1.services.code_change.repository_search import (
    repository_inventory,
    search_repository,
)
from core.v1.services.code_change.repository_syntax import (
    discovery_view,
    rank_syntax_matches,
)
from core.v1.services.code_change.service_core import _hash_json
from model.api.v1.code_context import RepositorySelection
from utils.v1.errors import BadRequestError, ConflictError

_PROMPT_VERSION = "code-context-v3"


async def discover_context(
    repository: LocalRepository,
    base_sha: str,
    intent: str,
    allowed_paths: list[str],
    approved_context: str,
    provider: AIProvider,
) -> tuple[dict, dict]:
    """Read dependencies until ready, blocked, or the round budget expires."""
    inventory = await repository_inventory(repository.repo, base_sha)
    safe = {item["path"] for item in inventory}
    if not set(allowed_paths) <= safe:
        raise BadRequestError(
            "Edit files must be regular nonsensitive committed files."
        )
    evidence = {
        "base_sha": base_sha,
        "queries": [],
        "gaps": [],
        "inventory_sha256": _hash_json(inventory),
        "files": await read_context_files(repository.repo, base_sha, allowed_paths),
        "search": {"matches": [], "truncated": False},
    }
    instruction = load_agent_prompt(AgentPromptName.CODE_CONTEXT)
    full_paths = set(allowed_paths)
    calls, feedback = [], None
    for _ in range(CodeChangeConfig().AIAE_CODE_CONTEXT_ROUNDS):
        await require_base(repository.repo, base_sha)
        observed_context, excerpt_paths = discovery_view(evidence, full_paths)
        result = await provider.generate(
            AIRequest(
                system_instruction=instruction,
                messages=(
                    AIMessage(
                        role="user",
                        text=json.dumps(
                            {
                                "intent": intent,
                                "approved_context": approved_context,
                                "inventory": inventory,
                                "editable_paths": allowed_paths,
                                "observed_context": observed_context,
                                "retrieval_feedback": feedback,
                            }
                        ),
                    ),
                ),
                sources=(),
                response_schema=RepositorySelection,
                model=gemini_config.GEMINI_MODEL,
                prompt_version=_PROMPT_VERSION,
                max_output_tokens=1800,
                thinking_level="low",
            )
        )
        calls.append(
            {
                "model": result.model,
                "latency_ms": result.latency_ms,
                "input_tokens": result.input_token_count,
                "output_tokens": result.output_token_count,
            }
        )
        selection = RepositorySelection.model_validate(result.output)
        if not set(selection.paths) <= safe:
            raise BadRequestError(
                "Context selector named a file outside readable scope."
            )
        if selection.status == "blocked":
            raise ConflictError(
                "Required repository context is missing: " + "; ".join(selection.gaps)
            )
        if selection.status == "ready":
            read_paths = {file["path"] for file in evidence["files"]} - excerpt_paths
            unread = set(selection.paths) - read_paths
            unsearched = selection.queries and selection.queries != evidence["queries"]
            if not unread and not unsearched and not selection.gaps and not feedback:
                await require_base(repository.repo, base_sha)
                evidence["gaps"] = []
                return evidence, {
                    "selection_calls": calls,
                    "selection_prompt_version": _PROMPT_VERSION,
                    "selection_prompt_sha256": hashlib.sha256(
                        instruction.encode()
                    ).hexdigest(),
                }
            # A readiness claim never authorizes skipping requested evidence.
            # Execute its read/search request and let the model reassess next round.
        search = await search_repository(
            repository.repo, base_sha, sorted(safe), selection.queries
        )
        paths = list(
            dict.fromkeys(
                [file["path"] for file in evidence["files"]]
                + selection.paths
                + [match["path"] for match in search["matches"]]
            )
        )
        if search["truncated"] or len(paths) > 50:
            feedback = (
                "Search exceeds the evidence budget. "
                "Select narrower literal queries or paths."
            )
            continue
        try:
            files = await read_context_files(repository.repo, base_sha, paths)
        except ConflictError as error:
            feedback = str(error)
            continue
        if not selection.paths and not selection.queries:
            feedback = (
                "No additional evidence requested; "
                "choose ready, blocked, or a useful inspection."
            )
            continue
        evidence["files"] = files
        full_paths.update(selection.paths)
        if selection.queries:
            evidence["queries"] = selection.queries
            evidence["search"] = rank_syntax_matches(search, files, selection.queries)
        evidence["gaps"], feedback = selection.gaps, None
    raise ConflictError(
        "Repository discovery budget exhausted; resolve context or narrow the task."
    )
