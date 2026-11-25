"""Derive readable feature branches and conventional commit messages.

Keep names bounded and isolate development from protected branches.
"""

import re

from core.v1.services.build.schemas import BuildBundle


def delivery_names(bundle: BuildBundle, artifact_id: str) -> tuple[str, str, str]:
    """Keep branch names safe and commits traceable to tested source."""
    task = bundle.task_execution
    scope = task.task_id.lower() if task else "build"
    title = task.title if task else bundle.project.title
    slug = (
        re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60].rstrip("-")
        or "implementation"
    )
    branch = f"feature/{scope}-{slug}-{artifact_id[:8]}"
    subject = (
        f"{task.commit_type if task else 'feat'}({scope}): {' '.join(title.split())}"
    )
    subject = subject[:72].rstrip()
    return branch, subject, scope


def commit_message(
    subject: str,
    artifact_id: str,
    source_hash: str,
    task_id: str | None,
    requirements: list[str],
) -> str:
    """Keep machine identities out of the readable subject line."""
    return (
        subject
        + "\n\nAIAE-Artifact: "
        + artifact_id
        + ("\nAIAE-Task: " + task_id if task_id else "")
        + "\nRequirements: "
        + ", ".join(sorted(set(requirements)))
        + "\nSource-SHA256: "
        + source_hash
        + "\n"
    )
