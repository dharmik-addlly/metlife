"""Verify code edits using real repository commands.

Keep model review findings separate from executed test and build evidence.
"""

import shlex
from pathlib import Path

from defusedxml.ElementTree import fromstring
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from model.api.v1.code_change import CodePlan
from model.api.v1.code_verification import CodeCheckProfile
from model.database.v1 import CodeRun, CodeRunEvent
from utils.v1.errors import BadRequestError, ConflictError


def offered_profiles(commands: list[list[str]]) -> dict[str, CodeCheckProfile]:
    """Offer provisioned tools, respecting an explicit caller-supplied command scope."""
    profiles = CodeChangeConfig().AIAE_CODE_CHECK_PROFILES
    if commands:
        profiles = {
            key: value for key, value in profiles.items() if value.argv in commands
        }
        if any(
            command not in [profile.argv for profile in profiles.values()]
            for command in commands
        ):
            raise BadRequestError("Requested verification command is not provisioned.")
    if not profiles or not any(profile.kind == "test" for profile in profiles.values()):
        raise ConflictError(
            "Provision project test commands with JUnit reports before planning."
        )
    return profiles


def freeze_profiles(
    plan: CodePlan,
    offered: dict[str, CodeCheckProfile],
    required: list[list[str]],
) -> dict[str, dict]:
    """Bind the approved plan to exact commands and require behavioral verification."""
    ids = plan.verification_profile_ids
    if len(ids) != len(set(ids)) or not ids or any(key not in offered for key in ids):
        raise BadRequestError(
            "Plan must select distinct offered verification profile IDs."
        )
    selected = {key: offered[key] for key in ids}
    commands = [profile.argv for profile in selected.values()]
    if not any(profile.kind == "test" for profile in selected.values()):
        raise BadRequestError(
            "Quality checks alone cannot establish application behavior."
        )
    if required and commands != required:
        raise BadRequestError(
            "Plan must preserve the requested verification command sequence."
        )
    plan.checks = [shlex.join(command) for command in commands]
    return {key: profile.model_dump(mode="json") for key, profile in selected.items()}


async def approved_profiles(
    session: AsyncSession, run: CodeRun
) -> list[CodeCheckProfile]:
    """Reject changed provisioning or missing verification contracts after approval."""
    event = await session.scalar(
        select(CodeRunEvent)
        .where(
            CodeRunEvent.run_id == run.id,
            CodeRunEvent.event_type == "PlanProposed",
        )
        .order_by(CodeRunEvent.sequence.desc())
        .limit(1)
    )
    frozen = event.payload.get("verification_profiles", {}) if event else {}
    settings = CodeChangeConfig()
    current = settings.AIAE_CODE_CHECK_PROFILES
    if run.plan.get("docker_contexts", []) != getattr(
        settings, "AIAE_CODE_DOCKER_CONTEXTS", []
    ) or (
        "check_image" in run.plan
        and run.plan["check_image"] != settings.AIAE_CODE_CHECK_IMAGE
    ):
        raise ConflictError("Sandbox configuration changed. Approve a new plan.")
    if not frozen or any(
        key not in current or current[key].model_dump(mode="json") != value
        for key, value in frozen.items()
    ):
        raise ConflictError(
            "Verification provisioning changed or is missing; approve a new plan."
        )
    ids = run.plan.get("verification_profile_ids", [])
    if len(ids) != len(set(ids)) or set(ids) != set(frozen):
        raise ConflictError("Verification selection does not match the approved plan.")
    profiles = [CodeCheckProfile.model_validate(frozen[key]) for key in ids]
    if [profile.argv for profile in profiles] != run.check_commands or not any(
        profile.kind == "test" for profile in profiles
    ):
        raise ConflictError(
            "Verification commands differ from the approved test contract."
        )
    return profiles


def test_report(path: Path) -> dict[str, int]:
    """Require executed JUnit cases to support behavioral test evidence."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("Required JUnit test report is missing.")
    with path.open("rb") as source:
        raw = source.read(120_001)
    if len(raw) > 120_000:
        raise ValueError("Test report exceeds the evidence limit.")
    tree = fromstring(raw)
    if tree.tag not in {"testsuite", "testsuites"}:
        raise ValueError("Expected a JUnit testsuite/testsuites report.")
    cases = list(tree.iter("testcase"))
    result = {
        "tests": len(cases),
        "skipped": sum(case.find("skipped") is not None for case in cases),
        "failures": sum(1 for _ in tree.iter("failure")),
        "errors": sum(1 for _ in tree.iter("error")),
    }
    if not cases or result["tests"] == result["skipped"]:
        raise ValueError("Test report proves zero executed behavioral cases.")
    if result["failures"] or result["errors"]:
        raise ValueError("Test report contains failures or errors.")
    if any(
        int(node.get(key, "0")) != 0
        for node in tree.iter()
        if node.tag in {"testsuite", "testsuites"}
        for key in ("failures", "errors")
    ):
        raise ValueError("JUnit summary reports failures or errors.")
    return result


def require_test_evidence(checks: list, profiles: list[CodeCheckProfile]) -> None:
    """Prevent old or incomplete check rows from qualifying for functional review."""
    if len(checks) != len(profiles):
        raise ConflictError(
            "Every approved verification command must have current evidence."
        )
    for check, profile in zip(checks, profiles, strict=True):
        detail = check.details or {}
        if check.status != "passed" or detail.get("profile_argv") != profile.argv:
            raise ConflictError("Check evidence does not match its approved command.")
        if profile.kind == "test":
            report = detail.get("test_report", {})
            if (
                report.get("tests", 0) <= report.get("skipped", 0)
                or report.get("errors")
                or report.get("failures")
            ):
                raise ConflictError(
                    "Executed behavioral test evidence is required for review."
                )
