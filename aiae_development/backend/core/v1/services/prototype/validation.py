"""Validate prototype traceability and preview containment before persistence.

Business screen choices remain model judgments. Python enforces complete requirement
accounting, valid links and self-contained documents; sandbox/CSP enforce isolation.
"""

import hashlib
import json
import re
from html.parser import HTMLParser
from itertools import pairwise
from typing import TYPE_CHECKING, Never

from core.v1.services.agents.prompts import render_prompt

if TYPE_CHECKING:
    from core.v1.services.planning.schemas import TaskPlan

from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypePlan,
    PrototypeScreen,
)
from utils.v1.errors import ProviderUnavailableError

STATES = {"normal", "empty", "loading", "invalid", "success", "error", "denied"}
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


def invalid(detail: str) -> Never:
    """Return actionable validation feedback to the bounded generation repair loop."""
    error = ProviderUnavailableError("provider_invalid_response")
    error.detail = detail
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


def validate_plan(
    plan: PrototypePlan, requirement_ids: set[str], tasks: TaskPlan | None = None
) -> None:
    """Reject missing, duplicate, invented or inconsistently mapped requirements."""
    screen_ids = {item.screen_id for item in plan.screens}
    if len(screen_ids) != len(plan.screens) or len(
        {s.route for s in plan.screens}
    ) != len(plan.screens):
        invalid("Screen IDs and routes must be unique.")
    covered = [item.requirement_id for item in plan.coverage]
    if len(covered) != len(set(covered)) or set(covered) != requirement_ids:
        invalid(
            f"Account for every requirement exactly once: {sorted(requirement_ids)}"
        )
    for screen in plan.screens:
        if not set(screen.requirement_ids) <= requirement_ids:
            invalid(f"{screen.screen_id} contains unknown requirement IDs.")
        if "normal" not in screen.states or len(screen.states) != len(
            set(screen.states)
        ):
            invalid(f"{screen.screen_id}: include normal and unique applicable states.")
        for action in screen.interactions:
            if action.target_screen_id and action.target_screen_id not in screen_ids:
                invalid(f"{screen.screen_id} links to an unknown screen.")
    _validate_journeys(plan)
    if not plan.screens and plan.browser_checks:
        invalid("A plan without screens cannot include browser interactions.")
    for item in plan.coverage:
        mapped = {
            s.screen_id
            for s in plan.screens
            if item.requirement_id in s.requirement_ids
        }
        if item.disposition == "screens":
            if not item.screen_ids or set(item.screen_ids) != mapped:
                invalid(
                    render_prompt(
                        "interactive_prototype/validation_messages",
                        "coverage_screen_ids_must_equal_the_inventory",
                        requirement_id=f"{item.requirement_id}",
                        sorted=f"{sorted(mapped)}",
                    )
                )
        elif item.screen_ids or mapped:
            invalid(
                render_prompt(
                    "interactive_prototype/validation_messages",
                    "disposition",
                    requirement_id=f"{item.requirement_id}",
                    disposition=f"{item.disposition}",
                    sorted=f"{sorted(mapped)}",
                )
            )
    if tasks is not None:
        validate_criterion_coverage(plan, tasks)
        by_id = {task.task_id: task for task in tasks.tasks}
        linked = set()
        for screen in plan.screens:
            if not screen.task_ids or not set(screen.task_ids) <= by_id.keys():
                invalid(
                    f"{screen.screen_id} must cite approved implementation task IDs."
                )
            for task_id in screen.task_ids:
                if not set(by_id[task_id].requirement_ids) & set(
                    screen.requirement_ids
                ):
                    invalid(
                        f"{screen.screen_id} has inconsistent task/requirement links."
                    )
            covered_requirements = {
                r for key in screen.task_ids for r in by_id[key].requirement_ids
            }
            if not set(screen.requirement_ids) <= covered_requirements:
                invalid(f"{screen.screen_id} requirements lack approved task links.")
            linked.update(screen.task_ids)
        required = {t.task_id for t in tasks.tasks if t.ui_impact == "screens"}
        if not required <= linked:
            invalid(f"Missing UI implementation tasks: {sorted(required - linked)}")


def _validate_journeys(plan: PrototypePlan) -> None:
    """Connect each screen to a user's goal and an actual planned navigation path."""
    if bool(plan.screens) != bool(plan.journeys):
        invalid(
            "Include user journeys for visual plans. Leave journeys empty for no UI."
        )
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
    if problems:
        invalid("\n".join(problems))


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
        """Initialize document structure, preview state and navigation observations."""
        super().__init__()
        self.issues: list[str] = []
        self.tags: set[str] = set()
        self.states: set[str] = set()
        self.targets: set[str] = set()
        self.screen_targets: dict[str, set[str]] = {}
        self.has_submit_navigation = False
        self.elements: list[tuple[str, str | None]] = []
        self.screen_ids: list[str] = []
        self.initial_screen_ids: list[str] = []
        self.review_hidden = False
        self.scripts: list[str] = []
        self.in_script = False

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
                del self.elements[index:]
                break

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Reject embeds and external resources while collecting preview links."""
        self.tags.add(tag)
        if tag == "script":
            self.in_script = True
        values = dict(attrs)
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
        if "data-preview-tools" in values and "hidden" in values:
            self.review_hidden = True
        screen = values.get("data-screen-id")
        parent_screen = self.elements[-1][1] if self.elements else None
        if screen:
            if parent_screen or tag in _VOID_ELEMENTS:
                self.issues.append(f"Use a non-nested content container for {screen}.")
            self.screen_ids.append(screen)
            if "hidden" not in values:
                self.initial_screen_ids.append(screen)
        owner = screen or parent_screen
        if tag not in _VOID_ELEMENTS:
            self.elements.append((tag, owner))
        if value := values.get("data-preview-state"):
            self.states.add(value)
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


def _inspect_document(html: str, *, require_review_controls: bool) -> PreviewDocument:
    """Collect markup checks without running any generated JavaScript."""
    if len(html.encode()) > 500_000:
        invalid("The HTML document exceeds the 500 KB preview limit.")
    parser = PreviewDocument()
    parser.feed(html)
    if re.search(
        r"\b(?:localStorage|sessionStorage|indexedDB)\s*[.\[]"
        r"|\b(?:window|self|globalThis)\s*\[\s*['\"]"
        r"(?:localStorage|sessionStorage|indexedDB)['\"]\s*\]"
        r"|\bdocument\s*(?:\.\s*cookie\b|\[\s*['\"]cookie['\"]\s*\])",
        "\n".join(parser.scripts),
    ):
        parser.issues.append(
            render_prompt(
                "interactive_prototype/validation_messages",
                "browser_storage_and_cookies_are_unavailable_in",
            )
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
            "The HTML document is incomplete. Return every planned screen and its "
            "working interactions in one complete document ending with </html>."
        )
    if not re.search(r"</html\s*>\s*\Z", html, re.I):
        parser.issues.append(
            render_prompt(
                "interactive_prototype/validation_messages",
                "end_at_the_closing_html_tag_no",
                html__120=f"{html[-120:]!r}",
            )
        )
    if re.search(r"\b(?:alert|confirm|prompt)\s*\(", html):
        parser.issues.append(
            render_prompt(
                "interactive_prototype/validation_messages",
                "browser_alert_confirm_prompt_calls_are_unavailable",
            )
        )
    if require_review_controls and parser.states != STATES:
        parser.issues.append(
            render_prompt(
                "interactive_prototype/validation_messages",
                "initial_html_must_contain_literal_data_preview",
                states=f"{sorted(STATES - parser.states)}",
                unexpected_states=f"{sorted(parser.states - STATES)}",
                supported_states=", ".join(sorted(STATES)),
            )
        )
    return parser


def validate_document(
    html: str, *, require_review_controls: bool = True
) -> PreviewDocument:
    """Validate self-contained markup and return its declared UI controls."""
    parser = _inspect_document(html, require_review_controls=require_review_controls)
    if parser.issues:
        invalid("\n".join(dict.fromkeys(parser.issues)))
    return parser


def validate_screen(screen: PrototypeScreen, plan: PrototypePlan) -> None:
    """Check complete documents, state controls and valid cross-screen targets."""
    known = {item.screen_id for item in plan.screens}
    if screen.screen_id not in known:
        invalid("HTML screen ID does not belong to the inventory.")
    parser = validate_document(screen.html)
    if not parser.targets <= known:
        invalid(
            f"Unknown screen links: {sorted(parser.targets - known)}. "
            f"Valid targets: {sorted(known)}"
        )
    missing_controls = [
        f"{spec.screen_id} ({spec.title}), action {action.label!r}: "
        f'data-screen-target="{action.target_screen_id}"'
        for spec in plan.screens
        if spec.screen_id == screen.screen_id
        for action in spec.interactions
        if action.target_screen_id and action.target_screen_id not in parser.targets
    ]
    if missing_controls:
        invalid(
            render_prompt(
                "interactive_prototype/validation_messages",
                "implement_every_planned_cross_screen_navigation_control",
                join_missing_controls="\n".join(missing_controls),
            )
        )


def validate_application(
    application: PrototypeApplication,
    plan: PrototypePlan,
    *,
    defer_rendered_navigation: bool = False,
) -> list[tuple[str, str]]:
    """Validate markup and return any transitions that still need a browser check."""
    parser = _inspect_document(application.html, require_review_controls=False)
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
        (spec, action.label, action.target_screen_id)
        for spec in plan.screens
        for action in spec.interactions
        if action.target_screen_id
        and action.target_screen_id not in parser.screen_targets.get(spec.screen_id, ())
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
        for spec, label, target in unverified
        if target not in rendered_targets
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
    return sorted({(spec.screen_id, target) for spec, _, target in unverified})
