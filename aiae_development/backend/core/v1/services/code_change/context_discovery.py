"""Discover repository evidence for a requested change.

Bound reads and searches while preserving source identities for later review.
"""

import asyncio
import hashlib
import json
from pathlib import PurePosixPath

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
    inventory_view,
    repository_inventory,
    search_repository,
)
from core.v1.services.code_change.repository_syntax import (
    discovery_view,
    rank_syntax_matches,
)
from core.v1.services.code_change.service_core import _hash_json
from core.v1.services.code_change.working_memory import context_budget
from model.api.v1.code_context import RepositorySelection
from utils.v1.errors import BadRequestError, ConflictError

_PROMPT_VERSION = "code-context-v4"


def _compact_inventory(rows: list[dict]) -> dict[str, dict[str, int]]:
    """Factor directory prefixes without discarding any visible filenames or sizes."""
    grouped = {}
    for row in rows:
        parent, slash, name = row["path"].rpartition("/")
        grouped.setdefault(parent + slash, {})[name] = row["bytes"]
    return grouped


def _with_instructions(paths: list[str], safe: set[str]) -> list[str]:
    """Include applicable nested guidance even for automatically located files."""
    selected = dict.fromkeys(paths)
    for path in paths or ["root"]:
        for parent in PurePosixPath(path).parents:
            instruction = str(parent / "AGENTS.md")
            if instruction in safe:
                selected[instruction] = None
    return list(selected)


async def discover_context(
    repository: LocalRepository,
    base_sha: str,
    intent: str,
    allowed_paths: list[str],
    approved_context: str,
    provider: AIProvider,
    targets: list[str] | None = None,
) -> tuple[dict, dict]:
    """Read dependencies until ready, blocked, or the round budget expires."""
    inventory = await repository_inventory(repository.repo, base_sha)
    safe = {item["path"] for item in inventory}
    visible = await asyncio.to_thread(inventory_view, inventory, intent, allowed_paths)
    if not set(allowed_paths) <= safe:
        raise BadRequestError(
            "Edit files must be regular nonsensitive committed files."
        )
    targets = targets or []
    initial = [
        p for p in _with_instructions(allowed_paths + targets, safe) if p not in targets
    ]
    if len(initial) + len(targets) > 50:
        raise ConflictError("Too many applicable instructions. Narrow the plan.")
    evidence = {
        "base_sha": base_sha,
        "queries": [],
        "gaps": [],
        "inventory_sha256": await asyncio.to_thread(_hash_json, inventory),
        "files": await read_context_files(repository.repo, base_sha, initial),
        "search": {"matches": [], "truncated": False},
    }
    packed = _compact_inventory(visible)
    instruction = load_agent_prompt(AgentPromptName.CODE_CONTEXT)
    full_paths = set(initial)
    calls, feedback = [], None
    for _ in range(
        context_budget(CodeChangeConfig(), len(allowed_paths) + len(targets))
    ):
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
                                "inventory": packed,
                                "inventory_total": len(inventory),
                                "inventory_partial": len(visible) < len(inventory),
                                "editable_paths": allowed_paths,
                                "planned_destinations": targets,
                                "propose_scope": not allowed_paths,
                                "observed_context": observed_context,
                                "retrieval_feedback": feedback,
                            },
                            separators=(",", ":"),
                            ensure_ascii=False,
                        ),
                    ),
                ),
                sources=(),
                response_schema=RepositorySelection,
                model=gemini_config.GEMINI_MODEL,
                prompt_version=_PROMPT_VERSION,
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
                if (
                    not allowed_paths
                    and not targets
                    and not any(
                        PurePosixPath(path).name != "AGENTS.md" for path in read_paths
                    )
                ):
                    feedback = (
                        "Inspect the proposed target files before declaring readiness."
                    )
                    continue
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
        if not allowed_paths:
            paths = _with_instructions(paths, safe)
        if search["truncated"] or len(paths) + len(targets) > 50:
            feedback = (
                "Search exceeds the evidence budget. "
                "Select narrower literal queries or paths."
            )
            continue
        try:
            retained = evidence["files"]
            seen = {row["path"] for row in retained}
            files = retained + await read_context_files(
                repository.repo, base_sha, [p for p in paths if p not in seen]
            )
            if sum(len(row["content"].encode()) for row in files) > 200_000:
                raise ConflictError("Selected repository context exceeds 200 KB.")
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
