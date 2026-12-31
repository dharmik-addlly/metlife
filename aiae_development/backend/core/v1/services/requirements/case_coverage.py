"""Explain whether the saved test plan is reviewable and which cases must wait.

An optional deferred test stays in the plan. It never supplies evidence of a
successful run. Explicitly mandatory scenarios still need a runnable test.
"""

import re
from collections import defaultdict
from collections.abc import Iterable

from core.v1.services.agents.runtime.schemas import TestCaseOutput
from core.v1.services.requirements.baseline_contract import approved_optional_scenarios


def assess_test_coverage(
    approved: str, scenarios: set[str], cases: Iterable[TestCaseOutput]
) -> dict[str, list[dict]]:
    """Describe missing mandatory coverage and list optional deferred tests once."""
    by_scenario = defaultdict(list)
    deferred = []
    blocked = []
    for case in cases:
        reasons = [
            p.strip()
            for p in case.preconditions
            if p.lstrip().lower().startswith(("blocked until:", "post-deployment:"))
        ]
        item = dict(case_id=case.case_id, title=case.title, reasons=reasons)
        if reasons and not case.mandatory:
            deferred.append({**item, "scenario_ids": case.scenario_ids})
        for key in case.scenario_ids:
            by_scenario[key].append((case.mandatory, item))
    sections = {
        match[1]: section
        for section in re.split(r"(?m)(?=^#{2,3} )", approved)
        if (match := re.match(r"### (REQ-\d+-SC-\d+)\b", section))
    }
    for key in sorted(scenarios - approved_optional_scenarios(approved)):
        entries = by_scenario[key]
        if any(mandatory and not item["reasons"] for mandatory, item in entries):
            continue
        section = sections.get(key, "")
        mandatory_scenario = re.search(
            r"(?im)^- \*\*(?:Mandatory:\*\* Yes|Test obligation:\*\* "
            r"(?:required|mandatory)|Coverage status:\*\* decision_required)\s*$",
            section,
        )
        if (
            section
            and not mandatory_scenario
            and entries
            and all(not mandatory and item["reasons"] for mandatory, item in entries)
        ):
            continue
        blocked.append(dict(scenario_id=key, cases=[item for _, item in entries]))
    return {"blocked": blocked, "deferred": deferred}
