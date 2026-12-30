"""Bind screen actions to explicit role permissions in the approved flow.

Check that the planned actor can follow the approved journey to the screen,
reach its control and exercise the corresponding data-flow step.
"""

import json
import re
from dataclasses import dataclass

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.prototype.schemas import PrototypePlan
from core.v1.services.prototype.validation import invalid
from core.v1.services.requirements.baseline_contract import case_on_hold, saved_cases


@dataclass(frozen=True)
class RoleAction:
    """One evidenced action assigned to an actor and requirement set."""

    step: str
    role: str
    name: str
    requirements: frozenset[str]
    evidence: str


def role_actions(sources: tuple[AISource, ...]) -> tuple[RoleAction, ...]:
    """Find approved grants and actions performed in runnable business tests."""
    by_kind = {s.category: s.content for s in sources if isinstance(s.content, str)}
    if "data_flow_design" not in by_kind:
        return ()
    try:
        flow = json.loads(by_kind["data_flow_design"])
    except ValueError:
        return ()
    if not isinstance(flow, dict) or not isinstance(flow.get("steps"), list):
        return ()
    all_cases = saved_cases(by_kind.get("test_case_baseline", "")).values()
    optional = {sid for c in all_cases for sid in c.scenario_ids} - {
        sid
        for c in all_cases
        if c.mandatory and not case_on_hold(c)
        for sid in c.scenario_ids
    }
    cases = [
        c for c in all_cases if c.business_uat and c.mandatory and not case_on_hold(c)
    ]
    actions = []
    for row in flow["steps"]:
        if not isinstance(row, dict) or row.get("kind") != "action":
            continue
        role, name, step = (row.get(k) for k in ("actor", "name", "step_id"))
        if not all(isinstance(v, str) and v.strip() for v in (role, name, step)):
            continue
        requirements = frozenset(row.get("requirement_ids", ()))
        if not requirements or not re.fullmatch(r"STEP-\d{3}", step):
            continue
        verb = re.escape(name.split()[0])
        actor = re.escape(role)
        grant = re.compile(rf"\bpermission\s*·\s*{actor}\s*·\s*{verb}\b", re.I)
        locators = [
            e["locator"]
            for e in row.get("evidence", ())
            if isinstance(e, dict) and isinstance(e.get("locator"), str)
        ]
        scenario_ids = set(re.findall(r"\bREQ-\d+-SC-\d+\b", " ".join(locators)))
        if scenario_ids and scenario_ids <= optional:
            continue
        proof = next(
            (locator for locator in locators if grant.search(locator)),
            None,
        )
        if not proof:
            performs = re.compile(
                rf"\b(?:as|have)\s+(?:(?:the|an?)\s+)?{actor}\s*,?\s+{verb}\b", re.I
            )
            proof = next(
                (
                    line
                    for case in cases
                    if requirements.intersection(case.requirement_ids)
                    if not scenario_ids or scenario_ids.intersection(case.scenario_ids)
                    for line in case.business_uat.steps
                    if performs.search(line)
                ),
                None,
            )
        if proof:
            actions.append(RoleAction(step, role, name, requirements, proof))
    return tuple(actions)


def check_role_actions(plan: PrototypePlan, actions: tuple[RoleAction, ...]) -> None:
    """Catch missing or misassigned interactions before paying for semantic review."""
    missing = []
    journeys: dict[str, set[str]] = {}
    for journey in plan.journeys:
        journeys.setdefault(journey.actor.casefold(), set()).update(journey.screen_ids)
    for action in actions:
        candidates = [
            screen
            for screen in plan.screens
            if action.role.casefold() in {role.casefold() for role in screen.roles}
            and action.requirements.intersection(screen.requirement_ids)
        ]
        if any(
            action.step in item.flow_step_ids and not item.shared_navigation
            for screen in candidates
            if screen.screen_id in journeys.get(action.role.casefold(), ())
            for item in screen.interactions
        ):
            continue
        locations = ", ".join(s.screen_id for s in candidates) or "the owning screen"
        missing.append(
            f"{action.step} · {action.role} · {action.name} ({locations}). "
            f"{action.evidence}"
        )
    if missing:
        invalid(
            "Patch the missing role actions on their owning screens. Bind each "
            "flow_step_ids entry to its control. Identify the record, required "
            "inputs and visible result. Update the affected journey.\n"
            + "\n".join(missing)
        )
