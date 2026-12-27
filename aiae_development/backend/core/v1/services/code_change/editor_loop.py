"""Alternate observations and decisions inside one approved repository edit.

The agent can read committed dependencies and consult narrow read-only roles.
Only the caller can apply a candidate, after rechecking all source identities.
"""

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import replace
from functools import partial
from pathlib import Path

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.code_change.layout import ABSENT, pending_layout
from core.v1.services.code_change.repository_context import read_context_files
from core.v1.services.code_change.repository_search import (
    repository_inventory,
    search_repository,
)
from core.v1.services.code_change.service_core import _hash_json
from core.v1.services.code_change.working_memory import context_budget, support
from model.api.v1.code_context import RepositorySelection
from model.api.v1.code_edit import CodeAdvice, CodeConsultation, CodeEditProposal
from utils.v1.errors import BadRequestError, ConflictError


def _usage(result: AIResult) -> dict:
    """Record execution costs without duplicating prompts or code."""
    return {
        key: getattr(result, key, None)
        for key in ("model", "input_token_count", "output_token_count", "latency_ms")
    }


async def _consult(
    provider: AIProvider,
    request: AIRequest,
    files: dict[str, str],
    job: CodeConsultation,
) -> tuple[dict, dict]:
    """Restrict a delegate to supplied files, one question and one model decision."""
    selected = {path: files[path] for path in job.paths}
    content = json.dumps(
        dict(question=job.question, files=selected), separators=(",", ":")
    )
    result = await provider.generate(
        replace(
            request,
            system_instruction=render_prompt(
                "build/repository_messages", "investigate", role=job.role
            ),
            messages=(AIMessage("user", content),),
            response_schema=CodeAdvice,
            prompt_version="code-advice-v1",
        )
    )
    advice = CodeAdvice.model_validate(result.output)
    if (
        advice.path not in selected
        or advice.quote not in selected[advice.path]
        or not advice.quote.strip()
    ):
        raise ConflictError("Specialist citation does not match the supplied source.")
    return dict(question=job.question, role=job.role, **advice.model_dump()), dict(
        role=job.role, path=advice.path, **_usage(result)
    )


async def _inspect(
    repo: Path,
    worktree: Path,
    evidence: dict,
    selection: RepositorySelection,
    inventory: set[str],
) -> dict:
    """Add pinned read-only evidence without granting a new edit target."""
    sha = evidence["base_sha"]
    if not set(selection.paths) <= inventory:
        raise BadRequestError("Requested dependency is outside readable scope.")
    # Existing task files include approved edits. Query the working copy, then
    # require every new dependency to match its committed blob.
    hits = await search_repository(
        worktree, sha, sorted(inventory), selection.queries, working=True
    )
    existing = {file["path"] for file in evidence["files"]}
    missing = sorted(
        (set(selection.paths) | {row["path"] for row in hits["matches"]}) - existing
    )
    if hits["truncated"] or len(existing) + len(missing) > 50:
        return dict(feedback="Narrow the query or request a specific path.")
    added = await read_context_files(repo, sha, missing)
    if sum(len(f["content"].encode()) for f in evidence["files"] + added) > 200_000:
        return dict(feedback="The evidence would exceed 200 KB. Narrow the query.")
    evidence["files"].extend(added)
    return dict(read=missing, search=hits, queries=selection.queries)


def _anchor_error(proposal: CodeEditProposal, files: dict[str, dict]) -> str | None:
    """Validate replacements against the exact snapshot sent to the editor."""
    seen = set()
    for edit in proposal.edits:
        if edit.path not in files:
            raise BadRequestError("Editor proposed a file outside the approved plan.")
        if edit.path in seen:
            return "Combine changes into a single exact edit per file."
        seen.add(edit.path)
        file = files[edit.path]
        if edit.expected_sha256 != file["sha256"]:
            return "Copy the exact current SHA-256 from the selected file."
        if edit.expected_sha256 == ABSENT and edit.old_text:
            return "Use an empty anchor for a new file."
        if file["content"].count(edit.old_text) != 1:
            return "Choose a verbatim source anchor that appears exactly once."
    return None


def _candidate_hash(proposal: CodeEditProposal, files: dict[str, dict]) -> str:
    """Identify the entire proposed result regardless of replacement boundaries."""
    hashes = {path: row["sha256"] for path, row in files.items()}
    for edit in proposal.edits:
        content = files[edit.path]["content"].replace(edit.old_text, edit.new_text, 1)
        hashes[edit.path] = hashlib.sha256(content.encode()).hexdigest()
    return _hash_json(hashes)


async def propose(
    provider: AIProvider,
    request: AIRequest,
    prompt: dict,
    evidence: dict,
    repo: Path,
    worktree: Path,
    recheck: Callable[[], Awaitable[None]],
    diagnostics: Callable[[list[str]], Awaitable[list[dict]]],
    previous: set[str],
) -> tuple[CodeEditProposal, dict]:
    """Run a bounded decision loop and stop on repeated work or missing authority."""
    editable = {file["path"]: file for file in prompt["files"]}
    pending = pending_layout(prompt["plan"], editable)
    creates = {op["path"] for op in pending if op["kind"] == "create"}
    reserved = {op["path"] for op in pending if op["kind"] != "create"}
    if prompt["plan"].get("operations"):
        prompt["pending_operations"] = pending
    history = []
    attempts = set()
    candidate = None
    inventory = None
    expanded = set()
    limit = context_budget(CodeChangeConfig(), len(editable), len(previous))
    for turn in range(limit):
        if turn:
            await recheck()
        prompt["repository_context"]["files"], compact = support(
            evidence["files"], editable, expanded
        )
        result = await provider.generate(
            replace(
                request,
                messages=(
                    AIMessage("user", json.dumps(prompt, separators=(",", ":"))),
                ),
            )
        )
        proposal = CodeEditProposal.model_validate(result.output)
        record = dict(decision=proposal.decision, **_usage(result))
        history.append(record)
        if proposal.decision == "blocked":
            break
        if proposal.decision in {"edit", "apply_layout"}:
            if proposal.decision == "apply_layout" and (not pending or creates):
                raise BadRequestError("No standalone structural change was approved.")
            proposed = {edit.path for edit in proposal.edits}
            if not creates <= proposed or proposed.intersection(reserved):
                raise BadRequestError(
                    "Edit must implement exactly the approved file operations."
                )
            if any(
                editable.get(p, {}).get("absent") and p not in creates for p in proposed
            ):
                raise BadRequestError(
                    "Cannot edit an absent file without a create grant."
                )
            error = _anchor_error(proposal, editable)
            if not error:
                candidate = _candidate_hash(proposal, editable)
                if candidate not in previous:
                    break
                candidate = None
                error = (
                    "This exact candidate was already tried. Use the check evidence."
                )
                if ("invalid_edit", error) in attempts or turn + 1 == limit:
                    proposal = CodeEditProposal(decision="blocked", rationale=error)
                    break
            identity = ("invalid_edit", error)
            if identity in attempts or turn + 1 == limit:
                raise ConflictError("PATCH_CONTEXT_MISMATCH: " + error)
            attempts.add(identity)
            prompt["correction"] = error
            continue
        if proposal.decision == "run_tools":
            names = list(dict.fromkeys(proposal.tools))
            if turn + 1 == limit or any(("tool", n) in attempts for n in names):
                proposal = CodeEditProposal(
                    decision="blocked",
                    rationale="No new diagnostic evidence requested.",
                )
                break
            attempts.update(("tool", n) for n in names)
            await recheck()
            results = await diagnostics(names)
            record["tools"] = names
            record["observation_sha256"] = _hash_json(results)
            prompt["diagnostics"] = results
            continue
        if proposal.decision == "needs_context":
            selection = proposal.context_request
            assert selection is not None
            identity = (
                "read",
                tuple(sorted(selection.paths)),
                tuple(sorted(selection.queries)),
            )
            if (
                selection.status == "blocked"
                or not (selection.paths or selection.queries)
                or turn + 1 == limit
                or identity in attempts
            ):
                break
            attempts.add(identity)
            requested = set(selection.paths)
            if requested & compact:
                expanded.update(requested & compact)
                record["expanded"] = sorted(requested & compact)
            if (
                not selection.queries
                and not requested & compact
                and requested <= {f["path"] for f in evidence["files"]}
            ):
                break
            if not selection.queries and requested <= compact:
                continue
            expanded.update(selection.paths)
            # Exact reads use immutable Git blobs only. The next turn checks
            # authority and worktree hashes before exposing any new evidence.
            if selection.queries:
                await recheck()
                if inventory is None:
                    inventory = {
                        row["path"]
                        for row in await repository_inventory(
                            repo, evidence["base_sha"]
                        )
                    }
            readable = inventory
            if readable is None:
                readable = {
                    row["path"]
                    for row in await repository_inventory(
                        repo, evidence["base_sha"], paths=selection.paths
                    )
                }
            observation = await _inspect(repo, worktree, evidence, selection, readable)
            record["paths"] = observation.get("read", [])
            record["query_count"] = len(selection.queries)
            prompt["inspection"] = observation
            continue
        jobs = {job.model_dump_json(): job for job in proposal.consultations}
        jobs = {k: v for k, v in jobs.items() if ("consult", k) not in attempts}
        if (
            not jobs
            or turn + 1 == limit
            or len(prompt.get("advice", [])) + len(jobs) > 6
        ):
            proposal = CodeEditProposal(
                decision="blocked", rationale="No progress after specialist delegation."
            )
            break
        files = {f["path"]: f["content"] for f in evidence["files"]}
        attempts.update(("consult", k) for k in jobs)
        if any(not set(job.paths) <= files.keys() for job in jobs.values()):
            raise BadRequestError("Consultations require already inspected source.")
        await recheck()
        replies = await run_independent(
            partial(_consult, provider, request, files, job) for job in jobs.values()
        )
        prompt.setdefault("advice", []).extend(reply for reply, _ in replies)
        record["delegates"] = [usage for _, usage in replies]
    return proposal, dict(
        model=result.model,
        prompt_version=request.prompt_version,
        prompt_sha256=hashlib.sha256(request.system_instruction.encode()).hexdigest(),
        turns=history,
        candidate_hash=candidate,
    )
