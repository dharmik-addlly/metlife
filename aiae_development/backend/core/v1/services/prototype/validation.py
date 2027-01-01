"""Validate prototype traceability and preview containment before persistence.

Business screen choices remain model judgments. Python enforces complete requirement
accounting, valid links and self-contained documents; sandbox/CSP enforce isolation.
"""

import hashlib
import json
import re
from collections import defaultdict
from html.parser import HTMLParser
from itertools import pairwise
from typing import TYPE_CHECKING, Never

from core.v1.services.agents.prompts import render_prompt

if TYPE_CHECKING:
    from core.v1.services.planning.schemas import TaskPlan

from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypePlan,
)
from utils.v1.errors import ProviderUnavailableError

_VOID_ELEMENTS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
PREVIEW_CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "img-src data:; font-src 'none'; connect-src 'none'; frame-src 'none'; "
    "object-src 'none'; base-uri 'none'; form-action 'none'"
)


def invalid(detail: str, *, browser_check: bool = False) -> Never:
    """Return actionable validation feedback to the bounded generation repair loop."""
    message = None
    if browser_check:
        message = "The prototype did not pass browser verification."
        # Keep selectors, form values and generated text in the private repair detail.
        match = re.search(
            r"(?m)^Business interaction failed\. Check ([0-9]{1,3}): [^\n]*?, "
            r"step ([0-9]{1,3}) \((click|fill|select|check|text|item_text|count|"
            r"value|visible|idle_seconds) at ",
            detail,
        )
        if match:
            message = (
                f"Prototype browser check {match[1]} failed at step {match[2]} "
                f"({match[3]})."
            )
        elif route := re.search(
            r"visible results\. (SCR-[0-9]{3,8}) to (SCR-[0-9]{3,8}) — ", detail
        ):
            message = f"Prototype navigation failed from {route[1]} to {route[2]}."
    error = ProviderUnavailableError("provider_invalid_response", message=message)
    error.detail = detail
    if browser_check:
        error.browser_check = True
        error.validation_locations = ["prototype.browser_checks"]
    raise error


def criterion_task_links(tasks: TaskPlan) -> dict[tuple[str, str, str], set[str]]:
    """Derive task identities from the approved exact acceptance outcomes."""
    expected: dict[tuple[str, str, str], set[str]] = {}
    for task in tasks.tasks:
        for criterion in task.source_criteria:
            for outcome in criterion.acceptance_criteria:
                expected.setdefault(
                    (criterion.requirement_id, criterion.source_quote, outcome), set()
                ).add(task.task_id)
    return expected


def criterion_catalog(tasks: TaskPlan) -> dict[str, tuple[str, str, str]]:
    """Identify approved obligations without asking a model to recopy their text."""
    return {
        "CRIT-" + hashlib.sha256(json.dumps(key).encode()).hexdigest()[:16]: key
        for key in criterion_task_links(tasks)
    }


def bind_criterion_tasks(plan: PrototypePlan, tasks: TaskPlan | None) -> None:
    """Bind approved task identities while preserving AI criterion/view decisions."""
    if tasks is None:
        return
    by_id = {task.task_id: task for task in tasks.tasks}
    canonical = criterion_task_links(tasks)
    catalog = criterion_catalog(tasks)
    for item in plan.criterion_coverage:
        if item.criterion_id is not None:
            if item.criterion_id not in catalog:
                invalid("Unknown approved criterion_id: " + item.criterion_id)
            requirement_id, quote, outcome = catalog[item.criterion_id]
            if item.requirement_id != requirement_id:
                invalid("Criterion identity belongs to a different requirement.")
            if (item.source_quote and item.source_quote != quote) or (
                item.acceptance_criterion and item.acceptance_criterion != outcome
            ):
                invalid(
                    "Omit copied text when using criterion_id; "
                    "the host binds the exact approved text."
                )
            item.source_quote, item.acceptance_criterion = quote, outcome
        key = (item.requirement_id, item.source_quote, item.acceptance_criterion)
        if key in canonical:
            item.task_ids = sorted(canonical[key])
        linked = {
            key
            for key in item.task_ids
            if key in by_id
            and by_id[key].ui_impact == "screens"
            and item.requirement_id in by_id[key].requirement_ids
        }
        for screen in plan.screens:
            if (
                screen.screen_id in item.screen_ids
                and item.requirement_id in screen.requirement_ids
            ):
                screen.task_ids = sorted(set(screen.task_ids) | linked)


_SCOPED_ACTION = re.compile(
    r"""\[data-screen-id\s*=\s*(['"]?)(SCR-\d+)\1\s*\]"""
    r"""(?:\s*>\s*|\s+)(?:button|a)?"""
    r"""\[data-action\s*=\s*(['"]?)([\w-]+)\3\s*\]"""
)
_SCREEN_SELECTOR = re.compile(
    r"""^\[data-screen-id\s*=\s*(['"]?)(SCR-\d+)\1\s*\](?=$|\s|>)"""
)


def scoped_actions(plan: PrototypePlan) -> dict[tuple[str, str, str], set[str]]:
    """Bind explicit click selectors to matching actions and their identical peers."""
    selectors = {
        (match[2], match[4])
        for check in plan.browser_checks
        for step in check.steps
        if step.action == "click"
        and (match := _SCOPED_ACTION.fullmatch(step.selector.strip()))
    }
    groups = defaultdict(set)
    scoped = set()
    for screen in plan.screens:
        for action in screen.interactions:
            if not action.target_screen_id:
                continue
            name = "-".join(action.label.casefold().split())
            key = (name, action.target_screen_id, action.behavior)
            groups[key].add(screen.screen_id)
            if (screen.screen_id, name) in selectors:
                scoped.add(key)
    return {key: groups[key] for key in scoped}


def bind_shared_navigation(plan: PrototypePlan) -> None:
    """Reuse an explicit shared section link between sibling screens only."""
    screens = {screen.screen_id: screen for screen in plan.screens}
    if plan.open_decisions or len(screens) != len(plan.screens):
        return
    entries = {journey.screen_ids[0] for journey in plan.journeys}
    entries.update(
        screen.screen_id
        for screen in plan.screens
        if any("password" in field.name.casefold() for field in screen.fields)
    )
    actions = [a for screen in plan.screens for a in screen.interactions]
    # A control required inside a screen cannot live exclusively in a global nav.
    # Keep the exact approved selector and apply the same placement to its peers.
    local = scoped_actions(plan)
    for action in actions:
        name = "-".join(action.label.casefold().split())
        if (name, action.target_screen_id, action.behavior) in local:
            action.shared_navigation = False
    links = {}
    for journey in plan.journeys:
        path = journey.screen_ids
        if any(
            key not in screens or journey.actor not in screens[key].roles
            for key in path
        ):
            return
        for i in range(2, len(path)):
            parent, source, target = (screens[key] for key in path[i - 2 : i + 1])
            if any(a.target_screen_id == target.screen_id for a in source.interactions):
                continue
            # A local action or sign-in transition cannot establish a shared
            # menu. Require both siblings to be explicitly listed together.
            if (
                len(set(path[i - 2 : i + 1])) != 3
                or entries.intersection(path[i - 2 : i + 1])
                or parent.roles != source.roles
                or source.roles != target.roles
                or any(s.open_decisions for s in (parent, source, target))
            ):
                return
            shared = [a for a in parent.interactions if a.shared_navigation]
            if not any(
                a.target_screen_id == source.screen_id and a.label == source.title
                for a in shared
            ):
                return
            matches = [
                a
                for a in actions
                if a.target_screen_id == target.screen_id
                or a.label.strip().casefold() == target.title.strip().casefold()
            ]
            if len(matches) != 1:
                return
            link = matches[0]
            if (
                link not in shared
                or link.label != target.title
                or link.target_screen_id != target.screen_id
            ):
                return
            links[source.screen_id, target.screen_id] = link
    for (source_id, _), link in links.items():
        screens[source_id].interactions.append(link.model_copy())


def bind_screen_coverage(plan: PrototypePlan) -> None:
    """Derive the review index from the inventory's requirement links."""
    screens_by_requirement: dict[str, list[str]] = {}
    for screen in plan.screens:
        for requirement_id in dict.fromkeys(screen.requirement_ids):
            screens_by_requirement.setdefault(requirement_id, []).append(
                screen.screen_id
            )
    for item in plan.coverage:
        item.screen_ids = screens_by_requirement.get(item.requirement_id, [])


_RECORD_ID = re.compile(r"""\[data-record-id\s*=\s*(['"]?)([\w.:-]+)\1\s*\]""")
_ROW_ACTION = re.compile(
    r"""\[data-(?!screen-)[\w-]+-id\s*=\s*(['"]?)[\w.:-]+\1\s*\]\s+\[data-action="""
)


def browser_outcome_hints(plan: PrototypePlan) -> str:
    """Point reviewers to ambiguous final assertions without deciding user intent."""
    hints = []
    for index, check in enumerate(plan.browser_checks):
        action, result = check.steps[-2:]
        if action.action != "click":
            continue  # Multiple final assertions may already prove the outcome.
        if (
            result.action == "visible"
            and re.fullmatch(r"\[data-toast(?:=[^\]]+)?\]", result.selector.strip())
            and _ROW_ACTION.search(action.selector)
        ):
            hints.append(f"/browser_checks/{index} (only a notification is visible)")
            continue
        target = _RECORD_ID.search(action.selector)
        if not target:
            continue
        observed = _RECORD_ID.search(result.selector)
        if observed and target[2] != observed[2]:
            reason = "different record"
        elif result.action == "visible" and (
            _RECORD_ID.fullmatch(result.selector.strip())
            or action.selector == result.selector
        ):
            reason = "only the clicked record or control is visible"
        elif result in check.steps[:-2]:
            reason = "same assertion before and after"
        else:
            continue
        hints.append(f"/browser_checks/{index} ({reason})")
    return "\nCheck intended effects for " + ", ".join(hints) + "." if hints else ""


_MUTATING_ACTIONS = {"click", "fill", "select", "check", "idle_seconds", "reload"}
_ERROR_SELECTOR = re.compile(r"\[\s*data-error(?:\s*=|\])", re.I)
_SUCCESS_SELECTOR = re.compile(r"\[\s*data-(?:action|status)(?:\s*=|\])", re.I)
_ERROR_STATUS = re.compile(
    r"""\[\s*data-status\s*=\s*['"]?[^'"\]]*(?:error|fail|denied|block|invalid|reject)""",
    re.I,
)
_VALUE_ASSERTIONS = {"text", "item_text", "count", "value"}


def _normalize_selector(selector: str) -> str:
    """Normalize harmless CSS whitespace and attribute quote differences."""
    return " ".join(selector.split()).replace("'", '"')


def _conflicting_browser_checks(plan: PrototypePlan) -> list[str]:
    """Detect checks with identical fresh actions expecting opposite results."""
    states: dict[
        tuple[tuple[str, str, str], ...],
        list[tuple[int, bool, str | None, bool, dict[tuple[str, str], str]]],
    ] = defaultdict(list)
    for index, check in enumerate(plan.browser_checks, 1):
        prefix: list[tuple[str, str, str]] = []
        grouped: dict[
            tuple[tuple[str, str, str], ...],
            tuple[bool, str | None, bool, dict[tuple[str, str], str]],
        ] = {}
        for step in check.steps:
            selector = _normalize_selector(step.selector)
            value = (step.value or "").strip()
            if step.action in _MUTATING_ACTIONS:
                prefix.append((step.action, selector, value))
                continue
            key = tuple(prefix)
            has_error, error_sel, has_success, exact = grouped.get(
                key, (False, None, False, {})
            )
            if _ERROR_SELECTOR.search(selector) and (
                step.action in {"visible", "text", "item_text"}
                or (step.action == "count" and int(value) > 0)
            ):
                has_error = True
                error_sel = error_sel or step.selector.strip()
            elif (
                _SUCCESS_SELECTOR.search(selector)
                and not _ERROR_STATUS.search(selector)
                and (
                    step.action == "visible"
                    or (step.action == "count" and int(value) > 0)
                )
            ):
                has_success = True
            if step.action in _VALUE_ASSERTIONS:
                exact[(step.action, selector)] = value
            grouped[key] = (has_error, error_sel, has_success, exact)
        for key, obs in grouped.items():
            if key:
                states[key].append((index, *obs))

    problems = []
    reported: set[tuple[int, int]] = set()
    for prefix, observations in states.items():
        if len(observations) < 2:
            continue
        last_action = f"{prefix[-1][0]} {prefix[-1][1]}"
        for pos, (idx_a, err_a, sel_a, suc_a, vals_a) in enumerate(observations):
            for idx_b, err_b, sel_b, suc_b, vals_b in observations[pos + 1 :]:
                pair = (idx_a, idx_b)
                if pair in reported:
                    continue
                if err_a and not err_b and suc_b:
                    problems.append(
                        f"Check {idx_a} expects error {sel_a} while Check {idx_b} "
                        f"expects a successful control or status after the exact same "
                        f"{len(prefix)} setup/action steps ending at {last_action}."
                    )
                    reported.add(pair)
                elif err_b and not err_a and suc_a:
                    problems.append(
                        f"Check {idx_b} expects error {sel_b} while Check {idx_a} "
                        f"expects a successful control or status after the exact same "
                        f"{len(prefix)} setup/action steps ending at {last_action}."
                    )
                    reported.add(pair)
                else:
                    for (act, sel), val_a in vals_a.items():
                        val_b = vals_b.get((act, sel))
                        if val_b is not None and val_b != val_a:
                            problems.append(
                                f"Check {idx_a} expects {act} {sel}={val_a!r} while "
                                f"Check {idx_b} expects {val_b!r} after the exact same "
                                f"{len(prefix)} setup/action steps ending at "
                                f"{last_action}."
                            )
                            reported.add(pair)
                            break
    if not problems:
        return []
    return [
        "Fix contradictory browser_checks before rendering. Every check runs in an "
        "isolated fresh browser, so identical action prefixes must produce identical "
        "results. Give the negative/error check a distinct setup step (such as a "
        "different demo account, revoking access first, or targeting a different "
        "record): " + " ".join(problems)
    ]


def _browser_check_issues(plan: PrototypePlan) -> list[str]:
    """Collect check limits and ambiguous table assertions in one repair."""
    problems = []
    if issues := plan.browser_check_issues():
        problems.append(
            "Fix browser check limits. "
            + " ".join(issues)
            + " Preserve every mandatory outcome. Shorten titles or remove redundant "
            "actions, using a separate check for independent behaviour."
        )
    problems.extend(_conflicting_browser_checks(plan))
    screens = {s.screen_id for s in plan.screens}
    issues = []
    for check in plan.browser_checks:
        tables = {
            match[1].strip()
            for step in check.steps
            if step.action == "count" and int(step.value) > 0
            if (match := re.fullmatch(r"(.+?)(?:\s*>\s*|\s+)tr", step.selector.strip()))
        }
        for index, step in enumerate(check.steps, 1):
            selector = step.selector.strip()
            if (
                (match := _SCREEN_SELECTOR.match(selector))
                and match[2] not in screens
                and "," not in selector
                and not (step.action == "count" and step.value == "0")
            ):
                problems.append(
                    f"{check.title}, step {index} references unknown screen "
                    f"{match[2]}. Use the actual screen ID and keep the assertion."
                )
            if step.action == "text" and step.selector.strip() in tables:
                issues.append(f"{check.title}, step {index} ({step.selector})")
    if issues:
        problems.append(
            "Patch browser_checks before rendering. Target the exact cell in the "
            "counted rows instead of their container. Keep the row count and "
            "verify the expected record qualifies from a fresh start. Include "
            "any prerequisite actions in this check. Preserve the approved "
            "filter thresholds. " + "; ".join(issues)
        )
    return problems


def validate_plan(
    plan: PrototypePlan,
    requirement_ids: set[str],
    tasks: TaskPlan | None = None,
    *,
    reload_cases: set[str] | None = None,
) -> None:
    """Reject missing, duplicate, invented or inconsistently mapped requirements."""
    problems = []
    if broken := plan.invalid_routes():
        problems.append(
            f"Invalid screen routes for {', '.join(broken)}. Use unique local paths "
            "like /items/detail with letters, digits, /, - and _ only."
        )
    screen_ids = {item.screen_id for item in plan.screens}
    if len(screen_ids) != len(plan.screens) or len(
        {s.route for s in plan.screens}
    ) != len(plan.screens):
        problems.append("Screen IDs and routes must be unique.")
    covered = {item.requirement_id for item in plan.coverage}
    if len(covered) != len(plan.coverage) or covered != requirement_ids:
        problems.append(
            f"Account for every requirement exactly once: {sorted(requirement_ids)}"
        )
    screens_by_requirement: dict[str, set[str]] = defaultdict(set)
    for screen in plan.screens:
        if not set(screen.requirement_ids) <= requirement_ids:
            problems.append(f"{screen.screen_id} contains unknown requirement IDs.")
        if "normal" not in screen.states or len(screen.states) != len(
            set(screen.states)
        ):
            problems.append(
                f"{screen.screen_id}: include normal and unique applicable states."
            )
        for action in screen.interactions:
            if action.shared_navigation and not action.target_screen_id:
                problems.append(f"{screen.screen_id}: shared links need a destination.")
            if action.target_screen_id and action.target_screen_id not in screen_ids:
                problems.append(f"{screen.screen_id} links to an unknown screen.")
        for requirement in screen.requirement_ids:
            screens_by_requirement[requirement].add(screen.screen_id)
    problems.extend(_journey_issues(plan))
    if not plan.screens and plan.browser_checks:
        problems.append("A plan without screens cannot include browser interactions.")
    problems.extend(_browser_check_issues(plan))
    # Missing reloads are independent of broken routes. Report both before
    # asking for a revision so the writer also receives the linked cases.
    if reload_cases and plan.screens:
        verified_reload = {
            key
            for check in plan.browser_checks
            if any(step.action == "reload" for step in check.steps)
            for key in check.test_ids
        }
        if missing := reload_cases - verified_reload:
            problems.append(
                "Add an actual browser reload and assert the approved result for "
                + ", ".join(sorted(missing))
                + "."
            )
    for item in plan.coverage:
        mapped = screens_by_requirement[item.requirement_id]
        if item.disposition == "screens":
            if not item.screen_ids or set(item.screen_ids) != mapped:
                problems.append(
                    render_prompt(
                        "interactive_prototype/validation_messages",
                        "coverage_screen_ids_must_equal_the_inventory",
                        requirement_id=f"{item.requirement_id}",
                        sorted=f"{sorted(mapped)}",
                    )
                )
        elif item.screen_ids or mapped:
            problems.append(
                render_prompt(
                    "interactive_prototype/validation_messages",
                    "disposition",
                    requirement_id=f"{item.requirement_id}",
                    disposition=f"{item.disposition}",
                    sorted=f"{sorted(mapped)}",
                )
            )
    if problems:
        invalid("\n".join(dict.fromkeys(problems)))
    if tasks is not None:
        validate_criterion_coverage(plan, tasks)
        by_id = {task.task_id: task for task in tasks.tasks}
        linked = set()
        for screen in plan.screens:
            screen_requirements = set(screen.requirement_ids)
            if not screen.task_ids or not set(screen.task_ids) <= by_id.keys():
                invalid(
                    f"{screen.screen_id} must cite approved implementation task IDs."
                )
            for task_id in screen.task_ids:
                if not screen_requirements.intersection(by_id[task_id].requirement_ids):
                    invalid(
                        f"{screen.screen_id} has inconsistent task/requirement links."
                    )
            covered_requirements = {
                r for key in screen.task_ids for r in by_id[key].requirement_ids
            }
            if not screen_requirements <= covered_requirements:
                invalid(f"{screen.screen_id} requirements lack approved task links.")
            linked.update(screen.task_ids)
        required = {t.task_id for t in tasks.tasks if t.ui_impact == "screens"}
        if not required <= linked:
            invalid(f"Missing UI implementation tasks: {sorted(required - linked)}")


def _journey_issues(plan: PrototypePlan) -> list[str]:
    """Connect each screen to a user's goal and an actual planned navigation path."""
    if bool(plan.screens) != bool(plan.journeys):
        return [
            "Include user journeys for visual plans. Leave journeys empty for no UI."
        ]
    screens = {screen.screen_id: screen for screen in plan.screens}
    covered = set()
    problems = []
    for journey in plan.journeys:
        unknown = set(journey.screen_ids) - screens.keys()
        if unknown:
            problems.append(
                f"Journey {journey.goal!r} cites unknown screens {sorted(unknown)}."
            )
            continue
        entry = screens[journey.screen_ids[0]]
        if journey.actor.casefold() not in {r.strip().casefold() for r in entry.roles}:
            problems.append(
                render_prompt(
                    "interactive_prototype/validation_messages",
                    "journey",
                    goal=f"{journey.goal!r}",
                    screen_id=f"{entry.screen_id}",
                    roles=", ".join(entry.roles),
                )
            )
        for source, target in pairwise(journey.screen_ids):
            if source == target or target not in {
                action.target_screen_id for action in screens[source].interactions
            }:
                problems.append(
                    f"Journey {journey.goal!r} has no planned transition "
                    f"from {source} to {target}. Link the action or fix the path."
                )
        covered.update(journey.screen_ids)
    if missing := screens.keys() - covered:
        problems.append(
            f"Connect these planned screens to a user journey: {sorted(missing)}."
        )
    return problems


def validate_criterion_coverage(plan: PrototypePlan, tasks: TaskPlan) -> None:
    """Carry every quoted planning obligation into explicit screen or no-UI coverage."""
    expected = criterion_task_links(tasks)
    if not expected:  # Previously saved planning versions remain readable.
        return
    actual = [
        (c.requirement_id, c.source_quote, c.acceptance_criterion)
        for c in plan.criterion_coverage
    ]
    if len(actual) != len(set(actual)) or set(actual) != expected.keys():
        invalid(
            "Account for every exact planning acceptance outcome once "
            "in criterion_coverage. Copy exact strings; do not merge outcomes. "
            + json.dumps(
                {
                    "missing": sorted(expected.keys() - set(actual)),
                    "unexpected": sorted(set(actual) - expected.keys()),
                    "duplicates": sorted(
                        {key for key in actual if actual.count(key) > 1}
                    ),
                }
            )
        )
    screens = {screen.screen_id: screen for screen in plan.screens}
    for item in plan.criterion_coverage:
        if (
            set(item.task_ids)
            != expected[
                (item.requirement_id, item.source_quote, item.acceptance_criterion)
            ]
        ):
            invalid(
                f"{item.requirement_id}: criterion task links must match "
                "the approved plan: "
                + json.dumps(
                    {
                        "acceptance_criterion": item.acceptance_criterion,
                        "expected_task_ids": sorted(
                            expected[
                                (
                                    item.requirement_id,
                                    item.source_quote,
                                    item.acceptance_criterion,
                                )
                            ]
                        ),
                        "actual_task_ids": item.task_ids,
                    }
                )
            )
        if not set(item.screen_ids) <= screens.keys():
            invalid("Criterion coverage references an unknown screen.")
        if item.disposition == "screens":
            if not item.screen_ids:
                invalid(f"{item.requirement_id}: visual criterion needs screen_ids.")
            for key in item.screen_ids:
                if item.requirement_id not in screens[key].requirement_ids or not set(
                    item.task_ids
                ) & set(screens[key].task_ids):
                    invalid(
                        render_prompt(
                            "interactive_prototype/validation_messages",
                            "criterion_for",
                            requirement_id=f"{item.requirement_id}",
                            task_ids=f"{item.task_ids}",
                            key=f"{key}",
                            requirement_ids=f"{screens[key].requirement_ids}",
                            task_ids_2=f"{screens[key].task_ids}",
                        )
                    )
        elif item.screen_ids:
            invalid("Nonvisual or blocked criterion coverage cannot cite screens.")


class PreviewDocument(HTMLParser):
    """Inspect generated markup without interpreting or executing its JavaScript."""

    def __init__(self) -> None:
        """Initialize document structure and navigation observations."""
        super().__init__()
        self.issues: list[str] = []
        self.tags: set[str] = set()
        self.targets: set[str] = set()
        self.screen_targets: dict[str, set[str]] = {}
        self.sidebar_targets: set[str] = set()
        self.sidebar_depth = 0
        self.has_submit_navigation = False
        self.login_screens: set[str] = set()
        self.demo_screens: set[str] = set()
        self.elements: list[tuple[str, str | None]] = []
        self.screen_ids: list[str] = []
        self.initial_screen_ids: list[str] = []
        self.scripts: list[str] = []
        self.in_script = False
        self.decision_helper = False
        self.dialog_controls: dict[
            str, list[tuple[str | None, str | None, str | None]]
        ] = defaultdict(list)

    def handle_data(self, data: str) -> None:
        """Collect inline script text for unsupported browser API checks."""
        if self.in_script:
            self.scripts.append(data)

    def handle_endtag(self, tag: str) -> None:
        """Stop collecting script text when its element closes."""
        if tag == "script":
            self.in_script = False
        for index in range(len(self.elements) - 1, -1, -1):
            if self.elements[index][0] == tag:
                if self.sidebar_depth > index:
                    self.sidebar_depth = 0
                del self.elements[index:]
                break

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Reject embeds and external resources while collecting preview links."""
        self.tags.add(tag)
        if tag == "script":
            self.in_script = True
        values = dict(attrs)
        if tag == "script" and values.get("data-aiae-control") == "decision":
            self.decision_helper = True
        if (
            tag == "button"
            and (action := values.get("data-action"))
            and any(name == "dialog" for name, _ in self.elements)
            and any(name == "form" for name, _ in self.elements)
        ):
            self.dialog_controls[action].append(
                (self.elements[-1][1], values.get("value"), values.get("type"))
            )
        if tag in {"iframe", "frame", "frameset", "object", "embed", "base", "link"}:
            self.issues.append(f"Preview cannot contain {tag}.")
        if tag == "meta" and (values.get("http-equiv") or "").lower() in {
            "refresh",
            "content-security-policy",
        }:
            self.issues.append("The preview host owns navigation and security policy.")
        for key, value in attrs:
            if key.startswith("on"):
                self.issues.append(
                    "Use addEventListener inside the application IIFE, not inline "
                    "event attributes that depend on unavailable global handlers."
                )
            if (
                key
                in {
                    "src",
                    "href",
                    "action",
                    "formaction",
                    "poster",
                    "srcset",
                    "xlink:href",
                }
                and value
                and not value.startswith("#")
                and not (
                    tag == "img" and key == "src" and value.startswith("data:image/")
                )
            ):
                self.issues.append(
                    "Preview resources and links must be self-contained."
                )
        screen = values.get("data-screen-id")
        parent_screen = self.elements[-1][1] if self.elements else None
        if screen:
            if parent_screen or tag in _VOID_ELEMENTS:
                self.issues.append(f"Use a non-nested content container for {screen}.")
            self.screen_ids.append(screen)
            if "hidden" not in values:
                self.initial_screen_ids.append(screen)
        owner = screen or parent_screen
        if (
            owner
            and tag == "input"
            and (values.get("type") or "").lower() == "password"
            and (values.get("autocomplete") or "").lower() != "new-password"
        ):
            self.login_screens.add(owner)
        if (
            owner
            and tag == "select"
            and (
                "data-demo-account" in values
                or any(
                    (values.get(key) or "").lower()
                    in {"account", "account_id", "account-select", "demo-account"}
                    for key in ("id", "name")
                )
            )
        ):
            self.login_screens.add(owner)
        if owner and tag == "button" and "data-demo-account" in values:
            self.demo_screens.add(owner)
        if tag not in _VOID_ELEMENTS:
            self.elements.append((tag, owner))
            if tag == "nav" and "data-primary-nav" in values and not owner:
                self.sidebar_depth = len(self.elements)
        if value := values.get("data-screen-target"):
            if tag not in {"button", "a"} or (tag == "a" and not values.get("href")):
                self.issues.append(
                    render_prompt(
                        "interactive_prototype/validation_messages",
                        "data_screen_target",
                        value=f"{value!r}",
                        tag=f"{tag}",
                    )
                )
            self.targets.add(value)
            if (
                tag == "button"
                and (values.get("type") or "submit").lower() == "submit"
                and (
                    values.get("form")
                    or any(name == "form" for name, _ in self.elements)
                )
            ):
                self.has_submit_navigation = True
            if owner:
                self.screen_targets.setdefault(owner, set()).add(value)
            elif self.sidebar_depth:
                self.sidebar_targets.add(value)


class _LocalControls(PreviewDocument):
    """Locate plain delegated buttons and screen headings in the original HTML."""

    def __init__(self, html: str) -> None:
        """Index source offsets for the original delegated controls and headings."""
        super().__init__()
        self.html = html
        self.lines = [0, *(m.end() for m in re.finditer("\n", html))]
        self.buttons = defaultdict(list)
        self.headings = defaultdict(list)
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Record unambiguous button labels and targets by owning screen."""
        super().handle_starttag(tag, attrs)
        if tag != "button" or any(
            t in {"form", "dialog", "template"} for t, _ in self.elements
        ):
            return
        owner = self.elements[-1][1]
        values = dict(attrs)
        if (
            not owner
            or values.get("type") != "button"
            or not values.get("data-action")
            or not values.get("data-screen-target")
            or len(attrs) != len(values)
            or values.keys() - {"type", "class", "data-action", "data-screen-target"}
        ):
            return
        line, column = self.getpos()
        start = self.lines[line - 1] + column
        body = self.html[start + len(self.get_starttag_text()) :]
        if match := re.match(r"([^<>]+)</button>", body):
            label = "-".join(match[1].casefold().split())
            if label == values["data-action"]:
                self.buttons[label, values["data-screen-target"]].append(
                    (owner, self.get_starttag_text() + match[0])
                )

    def handle_endtag(self, tag: str) -> None:
        """Remember the exact insertion point after each screen heading."""
        if tag == "h1" and self.elements and self.elements[-1][0] == "h1":
            line, column = self.getpos()
            offset = self.lines[line - 1] + column
            if self.html.startswith("</h1>", offset):
                self.headings[self.elements[-1][1]].append(offset + len("</h1>"))
        super().handle_endtag(tag)


def complete_scoped_actions(plan: PrototypePlan, html: str) -> str:
    """Reuse a matching delegated control only for an explicitly planned sibling."""
    groups = {
        key: origins
        for key, origins in scoped_actions(plan).items()
        if len(origins) > 1
    }
    if not groups:
        return html
    doc = _LocalControls(html)
    additions = []
    for (name, target, _), origins in groups.items():
        buttons = doc.buttons[name, target]
        if (
            len(buttons) != 1
            or buttons[0][0] not in origins
            or target in doc.sidebar_targets
        ):
            continue
        owner, button = buttons[0]
        for origin in sorted(origins - {owner}):
            if (
                target in doc.screen_targets.get(origin, ())
                or len(doc.headings[origin]) != 1
            ):
                continue
            additions.append((doc.headings[origin][0], button))
    for offset, button in sorted(additions, reverse=True):
        html = html[:offset] + button + html[offset:]
    return html


def _inspect_document(html: str) -> PreviewDocument:
    """Collect markup checks without running any generated JavaScript."""
    if len(html.encode()) > 500_000:
        invalid("The HTML document exceeds the 500 KB preview limit.")
    parser = PreviewDocument()
    parser.feed(html)
    storage_pattern = re.compile(
        r"\b(?:localStorage|sessionStorage|indexedDB)\s*[.\[]"
        r"|\b(?:window|self|globalThis)\s*\[\s*['\"]"
        r"(?:localStorage|sessionStorage|indexedDB)['\"]\s*\]"
        r"|\bdocument\s*(?:\.\s*cookie\b|\[\s*['\"]cookie['\"]\s*\])"
    )
    script_text = "\n".join(parser.scripts)
    storage_hits = [
        line.strip()[:140]
        for line in script_text.splitlines()
        if storage_pattern.search(line)
    ]
    if storage_hits:
        message = render_prompt(
            "interactive_prototype/validation_messages",
            "browser_storage_and_cookies_are_unavailable_in",
        )
        samples = "; ".join(dict.fromkeys(storage_hits[:4]))
        parser.issues.append(
            f"{message}\nRemove these forbidden storage/cookie lines: {samples}"
        )
    missing_tags = {"html", "head", "body", "style", "title"} - parser.tags
    if missing_tags:
        parser.issues.append(
            render_prompt(
                "interactive_prototype/validation_messages",
                "return_a_complete_styled_html_document_with",
                sorted_missing_tags=", ".join(sorted(missing_tags)),
            )
        )
    if not re.match(r"\s*<!doctype\s+html\b", html, re.I):
        parser.issues.append(
            render_prompt(
                "interactive_prototype/validation_messages",
                "start_with_the_html_doctype_no_preceding",
            )
        )
    if not re.search(r"</html\s*>", html, re.I):
        parser.issues.append(
            "The HTML document is incomplete. Continue the unfinished section, "
            "preserving existing screens and interactions. End with </html>."
        )
    if not re.search(r"</html\s*>\s*\Z", html, re.I):
        parser.issues.append(
            render_prompt(
                "interactive_prototype/validation_messages",
                "end_at_the_closing_html_tag_no",
                html__120=f"{html[-120:]!r}",
            )
        )
    dialog_pattern = re.compile(r"\b(?:alert|confirm|prompt)\s*\(")
    dialog_hits = [
        line.strip()[:140]
        for line in html.splitlines()
        if dialog_pattern.search(line)
    ]
    if dialog_hits:
        message = render_prompt(
            "interactive_prototype/validation_messages",
            "browser_alert_confirm_prompt_calls_are_unavailable",
        )
        samples = "; ".join(dict.fromkeys(dialog_hits[:4]))
        parser.issues.append(
            f"{message}\nRemove these dialog calls: {samples}"
        )
    return parser


def _dialog_issues(parser: PreviewDocument, plan: PrototypePlan) -> list[str]:
    """Check literal buttons used by the host's native decision helper."""
    if not parser.decision_helper or any(
        ".close(" in script and "window.previewDecision =" not in script
        for script in parser.scripts
    ):
        return []
    issues = []
    for check in plan.browser_checks:
        for step in check.steps:
            selector = step.selector.strip()
            screen = _SCREEN_SELECTOR.match(selector)
            if screen:
                selector = selector[screen.end() :].strip()
            match = re.fullmatch(
                r"""(?:dialog\s+)?(?:button)?\[data-action\s*=\s*(['"]?)([\w-]+)\1\s*\]""",
                selector,
            )
            if step.action != "click" or not match:
                continue
            controls = parser.dialog_controls.get(match[2], [])
            if len(controls) != 1:
                continue
            owner, value, kind = controls[0]
            if screen and owner != screen[2]:
                issues.append(
                    f"{check.title}: {step.selector} names a dialog button outside "
                    f"{screen[2]}. Preserve the selector and its owning screen."
                )
                continue
            if (
                value not in {"cancel", "accept"}
                or (kind or "submit").lower() != "submit"
            ):
                issues.append(
                    f"{check.title}: {step.selector} must submit the dialog form "
                    'with value="cancel" or value="accept" for previewDecision. '
                    "Preserve the selector and intended action."
                )
    return issues


def validate_navigation(
    application: PrototypeApplication,
    plan: PrototypePlan,
    *,
    defer_rendered_navigation: bool,
) -> tuple[list[tuple[str, str]], bool]:
    """Recognize demo login from validated entry markup."""
    parser = _inspect_document(application.html)
    parser.issues.extend(_dialog_issues(parser, plan))
    # A shared click router can swallow the native submit before validation runs.
    if parser.has_submit_navigation and any(
        re.search(
            r"""\b(?:const|let|var)\s+(\w+)\s*=\s*(\w+)\.target\.closest\(\s*['"]"""
            r"""\[data-screen-target\]['"]\s*\)\s*;?\s*if\s*\(\s*\1\s*\)\s*"""
            r"""\{\s*\2\.preventDefault\(\s*\)""",
            script,
        )
        for script in parser.scripts
    ):
        parser.issues.append(
            "The navigation click handler cancels form submissions. Skip form submit "
            "buttons in that handler and navigate from the form after validation."
        )
    known = {item.screen_id for item in plan.screens}
    if set(parser.screen_ids) != known or len(parser.screen_ids) != len(known):
        parser.issues.append(
            "Include exactly one data-screen-id content element for every planned "
            f"screen, and no other screen IDs: {sorted(known)}"
        )
    if plan.journeys:
        entry = plan.journeys[0].screen_ids[0]
        if parser.initial_screen_ids != [entry]:
            parser.issues.append(
                f"Show the primary journey's entry screen {entry} in the initial HTML. "
                f"Use the hidden attribute on every other screen. "
                f"Initially visible: {parser.initial_screen_ids}."
            )
    if not parser.targets <= known:
        parser.issues.append("Application navigation points to an unknown screen.")
    unverified = [
        (spec, action.label, action.target_screen_id, action.shared_navigation)
        for spec in plan.screens
        for action in spec.interactions
        if action.target_screen_id
        and (
            action.shared_navigation
            or action.target_screen_id
            not in parser.screen_targets.get(spec.screen_id, ())
        )
    ]
    scripts = "\n".join(parser.scripts)
    rendered_targets = (
        set(
            re.findall(r"""data-screen-target\s*=\s*['"](SCR-[0-9]{3,})['"]""", scripts)
        )
        if defer_rendered_navigation and unverified
        else set()
    )
    missing_controls = [
        f"{spec.screen_id} ({spec.title}), action {label!r}: "
        f'data-screen-target="{target}"'
        for spec, label, target, shared in unverified
        if target not in rendered_targets
        and not (
            defer_rendered_navigation and shared and target in parser.sidebar_targets
        )
    ]
    if missing_controls:
        parser.issues.append(
            render_prompt(
                "interactive_prototype/validation_messages",
                "add_the_missing_literal_data_screen_target",
                join_missing_controls="\n".join(missing_controls),
            )
        )
    if "prototypePreview" not in application.html:
        parser.issues.append(
            "Expose prototypePreview.navigate; the host owns inspection APIs."
        )
    if parser.issues:
        invalid("\n".join(dict.fromkeys(parser.issues)))
    login = bool(
        plan.journeys
        and plan.journeys[0].screen_ids[0] in parser.login_screens & parser.demo_screens
    )
    return sorted(
        {(spec.screen_id, target) for spec, _, target, _ in unverified}
    ), login
