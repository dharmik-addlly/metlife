"""Deliver the newest qualified source through a feature pull request.

Require checks and approved scope before merging development.
"""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.integrations.github.client import GitHubClient, GitHubUnavailableError
from core.v1.services.build.reader import BuildReader
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import files_hash
from core.v1.services.github.access import access, audit, connection
from core.v1.services.github.delivery_git import publish_snapshot
from core.v1.services.github.delivery_naming import commit_message, delivery_names
from core.v1.services.github.pat import stored_token
from core.v1.services.github.task_delivery import (
    aggregate_task_receipts,
    delivery_receipt,
    qualified_task_build,
)
from core.v1.services.lifecycle.decision_records import (
    latest_artifact,
    require_fresh,
)
from core.v1.services.lifecycle.evidence_queries import require_approved_artifacts
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Artifact, Execution, GitHubDelivery
from utils.v1.enum import LifecycleStage
from utils.v1.errors import ConflictError, DomainError


async def approved_build(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    *,
    write: bool = True,
    verified_cache: Path | None = None,
) -> BuildBundle:
    """Reuse current-version locks and input-fingerprint gates before any write."""
    bundle = await BuildReader.bundle(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        verified_cache=verified_cache,
    )
    latest = await lock_current_build(
        session, principal, system_id, artifact_id, write=write
    )
    version_id = latest.introduced_in_version_id
    require_passing_build(bundle)
    try:
        approvals = await require_approved_artifacts(
            session, system_id, version_id, [latest]
        )
    except ConflictError as error:
        raise ConflictError(_APPROVAL_ERROR) from error
    execution = await session.scalar(
        select(Execution).where(
            Execution.system_id == system_id,
            Execution.output_artifact_id == artifact_id,
        )
    )
    if execution is None:
        raise ConflictError("Build execution identity is missing.")
    await require_fresh(
        session, latest, approvals[latest.id], UUID(execution.thread_id)
    )
    return bundle


_APPROVAL_ERROR = "Only the newest passing, fully approved build may be delivered."


async def lock_current_build(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    *,
    write: bool,
) -> Artifact:
    """Check access and pin the latest build under version and project locks."""
    scope = await access(session, principal, system_id, write=write)
    version_id = scope.system.working_version_id
    await session.commit()
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    scope = await access(session, principal, system_id, write=write, lock=True)
    latest = await latest_artifact(session, system_id, version_id, "build_candidate")
    if (
        scope.system.working_version_id != version_id
        or latest is None
        or latest.id != artifact_id
        or scope.system.current_stage != LifecycleStage.TEST
    ):
        raise ConflictError(_APPROVAL_ERROR)
    return latest


def require_passing_build(bundle: BuildBundle) -> None:
    """Check source, suite and native execution before delivery."""
    if (
        bundle.status != "checks_passed"
        or bundle.task_execution is not None
        or not bundle.checks[-1].passed
        or bundle.checks[-1].project_sha256 != files_hash(bundle.project.files)
        or bundle.checks[-1].verification_sha256
        != files_hash(bundle.verification.files)
        or bundle.checks[-1].executed_test_ids is not None
        and set(bundle.checks[-1].executed_test_ids)
        != {case.test_id for case in bundle.verification.cases}
    ):
        raise ConflictError(_APPROVAL_ERROR)


async def _prior_merged_removals(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    repository_id: int,
    artifact_id: UUID,
    expected_base: str | None,
    project_paths: set[str],
    storage: ArtifactStorage,
) -> frozenset[str]:
    """Allow deletions only for files verified in the merged snapshot at base SHA."""
    if not expected_base:
        return frozenset()
    prior_rows = list(
        await session.scalars(
            select(GitHubDelivery)
            .where(
                GitHubDelivery.system_id == system_id,
                GitHubDelivery.repository_id == repository_id,
                GitHubDelivery.artifact_id != artifact_id,
            )
            .order_by(GitHubDelivery.created_at.desc())
        )
    )
    prior = next(
        (
            row
            for row in prior_rows
            if row.receipt.get("status") == "merged"
            and row.receipt.get("merge_sha") == expected_base
        ),
        None,
    )
    if prior is None:
        return frozenset()
    try:
        prior_bundle = await BuildReader.bundle(
            session, principal, system_id, prior.artifact_id, storage
        )
    except DomainError, OSError:
        return frozenset()
    if files_hash(prior_bundle.project.files) != prior.source_sha256:
        return frozenset()
    return frozenset(file.path for file in prior_bundle.project.files) - project_paths


async def deliver_build(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    client: GitHubClient,
    correlation_id: UUID,
    *,
    task: bool = False,
    automated_delivery: bool = False,
) -> dict:
    """Retry transient GitHub failures from the committed receipt and recheck scope."""
    for delay in (1, 2, None):
        receipt = await _deliver_build_once(
            session,
            principal,
            system_id,
            artifact_id,
            storage,
            client,
            correlation_id,
            task=task,
            automated_delivery=automated_delivery,
        )
        if receipt.get("status") != "pending" or delay is None:
            return receipt
        await asyncio.sleep(delay)
    raise AssertionError("Unreachable GitHub delivery retry")


async def _deliver_build_once(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    client: GitHubClient,
    correlation_id: UUID,
    *,
    task: bool,
    automated_delivery: bool,
) -> dict:
    """Publish tested bytes and reconcile or merge only the exact PR head."""
    bundle = await (
        qualified_task_build(
            session,
            principal,
            system_id,
            artifact_id,
            storage,
            write=not automated_delivery,
        )
        if task
        else approved_build(
            session,
            principal,
            system_id,
            artifact_id,
            storage,
            write=not automated_delivery,
        )
    )
    bound = await connection(session, system_id, lock=True)
    if (
        bound.status != "connected"
        or not bound.repository_id
        or bound.repository_id not in bound.authorized_repository_ids
        or not bound.repository_full_name
        or bound.base_branch != "development"
    ):
        raise ConflictError("Bind a repository with the development base branch first.")
    baseline = bundle.repository_baseline or {}
    replacement = baseline.get("mode") == "approved_replacement"
    if replacement and task:
        raise ConflictError(
            "Replacement is delivered after the complete Build is approved."
        )
    receipt = await session.scalar(
        select(GitHubDelivery)
        .where(
            GitHubDelivery.artifact_id == artifact_id,
            GitHubDelivery.repository_id == bound.repository_id,
        )
        .with_for_update()
    )
    source_hash = files_hash(bundle.project.files)
    if receipt is None:
        receipt = GitHubDelivery(
            id=uuid4(),
            system_id=system_id,
            artifact_id=artifact_id,
            connection_id=bound.id,
            repository_id=bound.repository_id,
            source_sha256=source_hash,
            receipt={},
        )
        session.add(receipt)
    if receipt.source_sha256 != source_hash or receipt.connection_id != bound.id:
        raise ConflictError(
            "Delivery receipt differs from the approved build or binding."
        )
    if receipt.receipt.get("status") == "merged":
        return delivery_receipt(receipt.receipt)
    data = dict(receipt.receipt)
    branch, subject, _ = delivery_names(bundle, str(artifact_id))
    name = bound.repository_full_name
    path = "/repos/" + name
    try:
        if bound.auth_type == "pat":
            token = stored_token(bound, client.settings)
        else:
            installed = await client.installation(bound.installation_id)
            if installed.get("app_id") != bound.app_id:
                raise ConflictError("GitHub installation changed; reconnect.")
            token = await client.installation_token(
                bound.installation_id, bound.repository_id, write=True
            )
        repo = await client.request("GET", path, token)
        if (
            repo.get("id") != bound.repository_id
            or repo.get("archived")
            or repo.get("disabled")
        ):
            raise ConflictError("Repository identity or availability changed.")
        if bundle.task_results and not replacement:
            data = await aggregate_task_receipts(
                session, system_id, bound.repository_id, bundle
            )
            current = await client.request("GET", path + "/branches/development", token)
            if current.get("commit", {}).get("sha") != data["merge_sha"]:
                raise ConflictError(
                    "Development changed after task QA; integrate and retest."
                )
            data.update(
                artifact_id=str(artifact_id),
                case_results={
                    case.test_id: {
                        "capability": case.capability,
                        "status": "passed",
                        "source_sha256": source_hash,
                        "head_sha": data["head_sha"],
                        "merge_sha": data["merge_sha"],
                    }
                    for case in bundle.verification.platform_cases
                    if (
                        case.capability == "git.tests_required"
                        and data["tests_gate_passed"]
                    )
                    or (
                        case.capability == "git.source_policy"
                        and data["source_policy_passed"]
                    )
                    or (
                        case.capability == "git.development_only"
                        and data["other_refs_unchanged"]
                    )
                },
            )
            receipt.receipt = data
            await session.commit()
            return data
        expected_base = data.get("base_sha") or (
            bundle.task_execution.base_sha if task else bound.base_sha
        )
        replace_base = bool(
            replacement
            and expected_base
            and expected_base == baseline.get("base_sha")
            and getattr(client.settings, "GITHUB_REPLACE_DEVELOPMENT_BASES", {}).get(
                f"{system_id}/{name}"
            )
            == expected_base
        )
        if replacement and not replace_base:
            raise ConflictError(
                "The exact development replacement approval is unavailable."
            )
        number = data.get("pull_request")
        if number is None:
            allowed_removals = (
                await _prior_merged_removals(
                    session,
                    principal,
                    system_id,
                    bound.repository_id,
                    artifact_id,
                    expected_base,
                    {file.path for file in bundle.project.files},
                    storage,
                )
                if task and not replacement
                else frozenset()
            )
            published = await publish_snapshot(
                bundle.project,
                name,
                branch,
                token,
                expected_base,
                repo.get("default_branch"),
                commit_text=commit_message(
                    subject,
                    str(artifact_id),
                    source_hash,
                    bundle.task_execution.task_id if task else None,
                    bundle.task_execution.requirement_ids
                    if task
                    else [
                        r for item in bundle.project.tasks for r in item.requirement_ids
                    ],
                ),
                **({"replace_base": True} if replace_base else {}),
                **(
                    {"allowed_removals": allowed_removals}
                    if allowed_removals
                    else {}
                ),
            )
            data.update(
                published,
                status="pushed",
                feature_branch=branch,
                repository=name,
                artifact_id=str(artifact_id),
                base_branch="development",
                tests_gate_passed=bundle.checks[-1].passed,
                tests_gate_source_sha256=bundle.checks[-1].project_sha256,
            )
            receipt.receipt = dict(data)
            pulls = await client.request(
                "GET",
                path + "/pulls",
                token,
                expected_type=list,
                params={
                    "state": "all",
                    "head": name.split("/")[0] + ":" + branch,
                    "base": "development",
                    "per_page": 100,
                },
            )
            if not isinstance(pulls, list) or len(pulls) > 1:
                raise ConflictError("Ambiguous existing delivery pull requests.")
            pull = (
                pulls[0]
                if pulls
                else await client.request(
                    "POST",
                    path + "/pulls",
                    token,
                    json={
                        "title": subject,
                        "head": branch,
                        "base": "development",
                        "body": "Generated from approved AIAE requirements and plan. "
                        "Container acceptance checks passed.\n\n"
                        + "Build artifact: "
                        + str(artifact_id)
                        + "\nSource SHA-256: "
                        + source_hash,
                    },
                )
            )
            number = pull.get("number")
        elif (
            data.get("repository") != name
            or data.get("feature_branch") != branch
            or data.get("base_branch") != "development"
            or data.get("source_sha256") != source_hash
            or data.get("tests_gate_source_sha256") != source_hash
            or data.get("tests_gate_passed") is not True
            or not re.fullmatch(
                r"[0-9a-f]{40}|[0-9a-f]{64}", str(data.get("head_sha", ""))
            )
        ):
            raise ConflictError(
                "The recorded pull request differs from the tested source."
            )
        if type(number) is not int or number <= 0:
            raise ConflictError("GitHub returned an invalid pull-request identity.")
        pull = await client.request("GET", path + f"/pulls/{number}", token)
        if (
            pull.get("head", {}).get("sha") != data["head_sha"]
            or pull.get("base", {}).get("ref") != "development"
            or pull.get("head", {}).get("ref") != branch
            or pull.get("base", {}).get("repo", {}).get("id") != bound.repository_id
            or pull.get("head", {}).get("repo", {}).get("id") != bound.repository_id
        ):
            raise ConflictError("Pull-request source or target changed.")
        data.update(
            pull_request=number,
            pull_request_url=f"https://github.com/{name}/pull/{number}",
            status="pr_open",
        )
        receipt.receipt = dict(data)
        if pull.get("merged"):
            merged = {"merged": True, "sha": pull.get("merge_commit_sha")}
        else:
            if pull.get("state") != "open":
                raise ConflictError(
                    "The delivery pull request was closed without merge."
                )
            current = await client.request("GET", path + "/branches/development", token)
            if current.get("commit", {}).get("sha") != data["base_sha"]:
                raise ConflictError(
                    "Development moved; integrate and retest before merging."
                )
            merged = await client.request(
                "PUT",
                path + f"/pulls/{number}/merge",
                token,
                json={"sha": data["head_sha"], "merge_method": "squash"},
            )
        if merged.get("merged") is not True or not re.fullmatch(
            r"[0-9a-f]{40}|[0-9a-f]{64}", str(merged.get("sha", ""))
        ):
            raise ConflictError(
                "GitHub did not confirm the merge; required checks may be pending."
            )
        data.pop("message", None)
        data.update(status="merged", merge_sha=merged["sha"])
        facts = {
            "delivery.handover": False,
            "git.tests_required": data.get("tests_gate_passed") is True
            and data.get("tests_gate_source_sha256") == source_hash,
            "git.source_policy": data.get("source_policy_passed") is True,
            "git.development_only": data.get("other_refs_unchanged") is True
            and data["base_branch"] == "development"
            and data["feature_branch"] == branch,
        }
        data["case_results"] = {
            row.test_id: {
                "capability": row.capability,
                "status": "passed" if facts[row.capability] else "not_run",
                "source_sha256": source_hash,
                "head_sha": data["head_sha"],
                "merge_sha": data["merge_sha"],
            }
            for row in bundle.verification.platform_cases
        }
        bound.base_sha = merged["sha"]
        bound.updated_at = datetime.now(UTC)
        audit(
            session,
            principal,
            system_id,
            receipt.id,
            "github_build_delivered",
            correlation_id,
        )
    except DomainError as error:
        if isinstance(error, GitHubUnavailableError) and error.retryable_delivery:
            data.update(
                status="pending",
                message="Delivery pending. GitHub did not confirm delivery. "
                "The passing build is saved and delivery can be retried.",
            )
        else:
            data.update(status="blocked", message=error.message)
    receipt.receipt = data
    receipt.updated_at = datetime.now(UTC)
    await session.commit()
    return data


async def delivery_status(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
) -> dict:
    """Expose safe delivery metadata under the same project visibility boundary."""
    await access(session, principal, system_id, write=False)
    rows = list(
        await session.scalars(
            select(GitHubDelivery)
            .where(
                GitHubDelivery.system_id == system_id,
                GitHubDelivery.artifact_id == artifact_id,
            )
            .order_by(GitHubDelivery.created_at.desc())
        )
    )
    return delivery_receipt(rows[0].receipt) if rows else {"status": "not_started"}
