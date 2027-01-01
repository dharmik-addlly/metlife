"""Repair the prototype plan and application through bounded edits.

Bind revisions to the current source hash and require exact anchors so a repair
preserves the approved plan and unrelated interface behavior.
"""

import hashlib
import json
import re
from collections import Counter
from dataclasses import replace
from html.parser import HTMLParser
from time import perf_counter

from pydantic import Field, ValidationError
from pydantic_core import from_json
from tree_sitter import Language, Parser
from tree_sitter_typescript import language_typescript

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    combine_results,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.prototype.controls import assemble_controls, compact_controls
from core.v1.services.prototype.schemas import (
    BrowserChecks,
    LocalRoute,
    PrototypeApplication,
    PrototypeBrowserCheck,
    PrototypeCoverage,
    PrototypeCriterion,
    PrototypeField,
    PrototypeInteraction,
    PrototypeJourney,
    PrototypeModel,
    PrototypePlan,
    PrototypeScreenSpec,
)
from utils.v1.errors import ProviderUnavailableError

TRUNCATED_EDIT_FEEDBACK = (
    "The edit was cut off. Return smaller edits against the "
    "unchanged base. Preserve unrelated sections."
)


class InvalidApplicationRevisionError(ProviderUnavailableError):
    """The returned patch cannot be replayed on its exact source document."""

    def __init__(self, detail: str) -> None:
        """Keep the invalid edit diagnostic available for the next repair."""
        super().__init__("provider_invalid_response")
        self.detail = detail


def has_document_end(html: str) -> bool:
    """Distinguish a complete document boundary from truncated repair input."""
    return re.search(r"</html\s*>\s*\Z", html, re.I) is not None


def unfinished_application(raw: str | None) -> PrototypeApplication | None:
    """Recover only a truncated HTML string, never a partial edit or verdict."""
    if not raw:
        return None
    try:
        partial = from_json(raw, allow_partial="trailing-strings")
        candidate = PrototypeApplication.model_validate(partial)
    except ValueError:
        return None
    if has_document_end(candidate.html) or not re.match(
        r"\s*<!doctype\s+html\b", candidate.html, re.I
    ):
        return None
    return candidate


class AddedInteraction(PrototypeInteraction):
    """Add one action without copying the rest of its screen."""

    screen_id: str
    before_label: str | None = None


class AddedField(PrototypeField):
    """Add a field without rewriting unrelated bindings."""

    screen_id: str
    before_name: str | None = None


class BehaviorEdit(PrototypeModel):
    """Change only an action's behavior, retaining its navigation target."""

    screen_id: str
    label: str = Field(min_length=1)
    behavior: str = Field(min_length=1)
    flow_step_ids: list[str] = Field(
        default_factory=list, description="Additional approved role actions to bind."
    )


class ScreenRoute(PrototypeModel):
    """Correct a path without repeating the screen definition."""

    screen_id: str
    route: LocalRoute = Field(pattern=r"^/(?:[a-zA-Z0-9_-][a-zA-Z0-9/_-]*)?$")


class PrototypePlanRevision(PrototypeModel):
    """Merge changed screens by ID and replace only explicitly revised lists."""

    plan_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    routes: list[ScreenRoute] = Field(default_factory=list)
    add_interactions: list[AddedInteraction] = Field(default_factory=list)
    add_fields: list[AddedField] = Field(default_factory=list)
    update_behaviors: list[BehaviorEdit] = Field(default_factory=list)
    screens: list[PrototypeScreenSpec] = Field(default_factory=list)
    remove_screen_ids: list[str] = Field(default_factory=list)
    journeys: list[PrototypeJourney] | None = None
    update_checks: BrowserChecks = Field(default_factory=list)
    add_checks: BrowserChecks = Field(default_factory=list)
    browser_checks: BrowserChecks | None = None
    coverage: list[PrototypeCoverage] | None = Field(default=None, min_length=1)
    criterion_coverage: list[PrototypeCriterion] | None = None
    open_decisions: list[str] | None = None
    title: str | None = Field(default=None, min_length=1)
    summary: str | None = Field(default=None, min_length=1)
    design_guidance: str | None = Field(default=None, min_length=1)


class BrowserCheckCorrection(PrototypeModel):
    """One browser check bound to its original rejected patch and position."""

    patch_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    check: PrototypeBrowserCheck


def _invalid_browser_check(
    error: StructuredResponseError, plan: PrototypePlan
) -> tuple[dict, str, int, list[str]] | None:
    """Accept only a complete patch with one isolated, invalid browser check."""
    diagnostic = error.diagnostics
    if (
        not error.raw_response
        or diagnostic["schema"] != PrototypePlanRevision.__name__
        or diagnostic["category"] != "schema"
        or not diagnostic["issues"]
    ):
        return None
    paths = [issue.get("path", []) for issue in diagnostic["issues"]]
    field, index = paths[0][:2] if len(paths[0]) >= 2 else ("", -1)
    if (
        field not in {"update_checks", "add_checks", "browser_checks"}
        or type(index) is not int
        or index < 0
        or any(path[:2] != [field, index] for path in paths)
    ):
        return None
    try:
        data = json.loads(error.raw_response)
        if (
            data["plan_sha256"]
            != hashlib.sha256(plan.model_dump_json().encode()).hexdigest()
        ):
            return None
        row = data[field].pop(index)
        if not isinstance(row, dict) or not isinstance(row.get("title"), str):
            return None
        if (
            field == "update_checks"
            and sum(c.title == row["title"] for c in plan.browser_checks) != 1
        ):
            return None
        # A second invalid field, an unexpected key or a stale base cannot
        # be repaired by replacing this row alone.
        PrototypePlanRevision.model_validate_json(json.dumps(data), strict=True)
        data[field].insert(index, row)
    except ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError:
        return None
    try:
        PrototypeBrowserCheck.model_validate_json(json.dumps(row), strict=True)
    except ValidationError as exc:
        reasons = [
            f"{'.'.join(map(str, issue['loc'])) or 'check'}: {issue['msg']}"
            for issue in exc.errors(
                include_input=False, include_context=False, include_url=False
            )
        ]
        return data, field, index, reasons
    return None


async def generate_plan_revision(
    provider: AIProvider, request: AIRequest, plan: PrototypePlan
) -> AIResult:
    """Repair one invalid check without redrafting the rest of the plan patch."""
    started = perf_counter()
    try:
        return await provider.generate(request)
    except StructuredResponseError as error:
        rejected = _invalid_browser_check(error, plan)
        if rejected is None:
            raise
        data, field, index, reasons = rejected
        row = data[field][index]
        digest = error.diagnostics["response_sha256"]
        context = {
            "patch_sha256": digest,
            "location": f"{field}[{index}]",
            "validation": reasons,
            "rejected_check": row,
            "original_check": next(
                (
                    c.model_dump()
                    for c in plan.browser_checks
                    if c.title == row["title"]
                ),
                None,
            ),
        }
        correction = replace(
            request,
            system_instruction=render_prompt(
                "interactive_prototype/application_revision_messages",
                "repair_browser_check",
            ),
            messages=(AIMessage("user", json.dumps(context, ensure_ascii=False)),),
            sources=(),
            evidence_selection=None,
            thinking_level="low",
            response_schema=BrowserCheckCorrection,
            revision_binding=("patch_sha256", digest),
            prompt_version=request.prompt_version + "-browser-check-v1",
            recovery=True,
        )
        result = await provider.generate(correction)
        replacement = BrowserCheckCorrection.model_validate(result.output)
        if (
            replacement.patch_sha256 != digest
            or replacement.check.title != row["title"]
        ):
            raise InvalidApplicationRevisionError(
                "Preserve the targeted check title and patch hash."
            ) from error
        corrected = replacement.check.model_dump()
        if any(
            row[key] != corrected.get(key)
            for key in ("test_ids", "screen_ids", "design_reason")
            if row.get(key)
        ):
            raise InvalidApplicationRevisionError(
                "Preserve the check's existing case and screen bindings."
            ) from error
        data[field][index] = corrected
        patch = parse_response(
            json.dumps(data, ensure_ascii=False), PrototypePlanRevision
        )
        original = replace(
            result,
            response_hash=digest,
            input_token_count=error.input_token_count,
            output_token_count=error.output_token_count,
            cached_input_token_count=error.cached_input_token_count,
        )
        return combine_results([original, result], patch, started)


def plan_revision_request(
    request: AIRequest,
    plan: PrototypePlan,
    feedback: list[str],
    *,
    locations: list[str] | None = None,
) -> AIRequest:
    """Route structural fixes from the current plan without resending design files."""
    data = plan.model_dump_json()
    encoded = data.encode()
    digest = hashlib.sha256(encoded).hexdigest()
    retrying_cutoff = feedback[-1:] == [TRUNCATED_EDIT_FEEDBACK]
    findings = feedback[:-1] if retrying_cutoff else feedback
    routing_only = bool(findings) and all(
        line.startswith(
            (
                "Invalid screen routes for ",
                "Fix browser check limits.",
                "Select a unique record by stable ID",
                "Each check starts signed out",
            )
        )
        or (line.startswith("Journey ") and "has no planned transition" in line)
        for line in findings[-1].splitlines()
    )
    if routing_only:
        feedback = findings[-1:] + (
            [TRUNCATED_EDIT_FEEDBACK] if retrying_cutoff else []
        )
    # Budget for edits to the candidate, independent of its supporting documents.
    # Use the shared admission estimate of three UTF-8 bytes per token with
    # headroom for reasoning. Route-only corrections normally need a short reply.
    limit = 8192
    local_fields = (
        locations
        and len(set(locations)) <= 4
        and all(
            re.fullmatch(
                r"/(?:title|summary|design_guidance|screens/\d+/(?:title|purpose|route|"
                r"states|fields|interactions)(?:/\d+(?:/\w+)?)?)",
                location,
            )
            for location in locations
        )
    )
    use_low = routing_only or (
        bool(local_fields)
        and gemini_config.GEMINI_PROTOTYPE_THINKING_LEVEL != "high"
    )
    effective_thinking = "low" if use_low else request.thinking_level
    if not (routing_only or local_fields):
        limit = min(32768, max(limit, (len(encoded) + 2) // 3 + 1024))
    if retrying_cutoff:
        limit = min(65536, limit * 2)
    if request.max_output_tokens is not None:
        limit = min(limit, request.max_output_tokens)
    return replace(
        request,
        response_schema=PrototypePlanRevision,
        max_output_tokens=limit,
        revision_binding=("plan_sha256", digest),
        thinking_level=effective_thinking,
        sources=()
        if routing_only
        else tuple(s for s in request.sources if s.category != "prior_html_prototype"),
        system_instruction=render_prompt(
            "interactive_prototype/application_revision_messages", "repair_plan"
        ),
        messages=(
            *(() if routing_only else request.messages),
            AIMessage(
                "user",
                render_prompt(
                    "interactive_prototype/application_revision_messages",
                    "plan_base",
                    findings="\n".join(feedback),
                    digest=digest,
                    plan=data,
                ),
            ),
        ),
        prompt_version=request.prompt_version + "-plan-patch-v2",
    )


def _control_index(names: list[str], target: str | None) -> int:
    """Accept only an exact, unique anchor within one screen."""
    if target is None:
        return len(names)
    if names.count(target) != 1:
        raise InvalidApplicationRevisionError(
            "Use an existing unique field name or action label on this screen."
        )
    return names.index(target)


def _edit_controls(
    screens: dict[str, PrototypeScreenSpec],
    replaced: set[str],
    patch: PrototypePlanRevision,
) -> None:
    """Edit the working copy only. Leave the original plan available for retries."""
    edited = set()
    for edit in (*patch.update_behaviors, *patch.add_fields, *patch.add_interactions):
        key = edit.screen_id
        if key not in screens or key in replaced:
            raise InvalidApplicationRevisionError(
                "Edit controls only on retained screens without a full replacement."
            )
        screen = screens[key]
        if isinstance(edit, AddedField):
            fields = list(screen.fields)
            names = [field.name for field in fields]
            if edit.name in names:
                raise InvalidApplicationRevisionError("Use a new field name.")
            fields.insert(
                _control_index(names, edit.before_name),
                PrototypeField.model_validate(
                    edit.model_dump(exclude={"screen_id", "before_name"})
                ),
            )
            screens[key] = screen.model_copy(update={"fields": fields})
            continue
        actions = list(screen.interactions)
        labels = [action.label for action in actions]
        if isinstance(edit, BehaviorEdit):
            if (key, edit.label) in edited:
                raise InvalidApplicationRevisionError("Edit an action only once.")
            edited.add((key, edit.label))
            index = _control_index(labels, edit.label)
            action = actions[index]
            actions[index] = action.model_copy(
                update={
                    "behavior": edit.behavior,
                    "flow_step_ids": list(
                        dict.fromkeys((*action.flow_step_ids, *edit.flow_step_ids))
                    ),
                }
            )
        else:
            if edit.label in labels:
                raise InvalidApplicationRevisionError("Use a new action label.")
            actions.insert(
                _control_index(labels, edit.before_label),
                PrototypeInteraction.model_validate(
                    edit.model_dump(exclude={"screen_id", "before_label"})
                ),
            )
        screens[key] = screen.model_copy(update={"interactions": actions})


def apply_plan_revision(
    plan: PrototypePlan, patch: PrototypePlanRevision
) -> PrototypePlan:
    """Never publish partial edits or use an edit against a different plan."""
    if patch.plan_sha256 != hashlib.sha256(plan.model_dump_json().encode()).hexdigest():
        raise InvalidApplicationRevisionError("Copy the current plan_sha256 exactly.")
    screens = {s.screen_id: s for s in plan.screens}
    updated = {s.screen_id: s for s in patch.screens}
    if len(screens) != len(plan.screens):
        counts = Counter(s.screen_id for s in plan.screens)
        if any(count > 1 and key not in updated for key, count in counts.items()):
            raise InvalidApplicationRevisionError(
                "Supply replacement screens with distinct IDs for duplicate IDs."
            )
    removed = set(patch.remove_screen_ids)
    if (
        len(updated) != len(patch.screens)
        or removed - screens.keys()
        or updated.keys() & removed
    ):
        raise InvalidApplicationRevisionError("Use unique, non-conflicting screen IDs.")
    screens.update(updated)
    for key in removed:
        del screens[key]
    routes = {item.screen_id: item.route for item in patch.routes}
    if (
        len(routes) != len(patch.routes)
        or routes.keys() - screens.keys()
        or routes.keys() & updated.keys()
    ):
        raise InvalidApplicationRevisionError("Use one route per retained screen.")
    for key, route in routes.items():
        screens[key] = screens[key].model_copy(update={"route": route})
    _edit_controls(screens, set(updated), patch)
    changes = patch.model_dump(
        exclude_none=True,
        exclude={
            "plan_sha256",
            "screens",
            "remove_screen_ids",
            "add_interactions",
            "add_fields",
            "update_behaviors",
            "routes",
            "update_checks",
            "add_checks",
        },
    )
    if patch.update_checks or patch.add_checks:
        updates = {check.title: check for check in patch.update_checks}
        titles = Counter(check.title for check in plan.browser_checks)
        additions = {check.title.strip().casefold() for check in patch.add_checks}
        if (
            patch.browser_checks is not None
            or len(updates) != len(patch.update_checks)
            or any(titles[title] != 1 for title in updates)
            or len(additions) != len(patch.add_checks)
            or additions.intersection(title.strip().casefold() for title in titles)
        ):
            raise InvalidApplicationRevisionError(
                "Use update_checks for unique existing titles and add_checks for new "
                "titles. Omit browser_checks for these edits."
            )
        changes["browser_checks"] = [
            updates.get(check.title, check) for check in plan.browser_checks
        ] + patch.add_checks
    return PrototypePlan.model_validate(
        {
            **plan.model_dump(),
            **changes,
            "screens": [s.model_dump() for s in screens.values()],
        }
    )


_SYNTAX_LOCATION = re.compile(
    r"The browser could not parse the preview JavaScript\. "
    r"Check inline script (\d+), line (\d+), column (\d+)\."
)
_ANCHOR_ERROR = "Every old_text must uniquely match the current HTML"
_DUPLICATE_DECLARATION = re.compile(
    r"Parser error: Identifier '([$A-Za-z_][$\w]*)' has already been declared"
)


class _InlineScriptSpans(HTMLParser):
    """Locate classic inline scripts in the same order Chromium compiles them."""

    def __init__(self, html: str) -> None:
        """Initialize the inline script collector."""
        super().__init__()
        self.line_starts = [0, *(m.end() for m in re.finditer("\n", html))]
        self.spans: list[tuple[int, int]] = []
        self.collect = False
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Start collecting content when entering an inline script."""
        if tag == "script":
            attributes = dict(attrs)
            self.collect = "src" not in attributes and attributes.get("type") in {
                None,
                "text/javascript",
                "application/javascript",
            }

    def handle_data(self, data: str) -> None:
        """Keep script text only while script collection is active."""
        if self.collect:
            line, column = self.getpos()
            start = self.line_starts[line - 1] + column
            self.spans.append((start, start + len(data)))

    def handle_endtag(self, tag: str) -> None:
        """End collection at the closing script tag."""
        if tag == "script":
            self.collect = False


def assignment_hint(plan: PrototypePlan, html: str) -> str:
    """Identify decisions that lack even a possible assignee in the demo script."""
    decisions = [
        action.label
        for screen in plan.screens
        for action in screen.interactions
        if re.search(r"\bexact assignment\b", action.behavior, re.I)
    ]
    if not decisions:
        return ""
    scripts = "\n".join(
        html[start:end] for start, end in _InlineScriptSpans(html).spans
    )
    # An advisor assignment or a display-only owner is unrelated to authority.
    if not scripts or re.search(
        r"\b(?:assignee|assignment|assigned(?![_\s-]advisor)|delegat|responsib|allocat)"
        r"|(?:owner\s*[!=]=|[!=]=+\s*[\w.]*owner|owner_?id)",
        scripts,
        re.I,
    ):
        return ""
    return (
        "The plan requires exact assignment for "
        + ", ".join(decisions)
        + ". The demo script has no apparent assignment source. Check the current "
        "assignee before each decision, including each group member. Preserve "
        "pending work for unassigned users. Keep the eventual decision maker separate."
    )


def nested_action_hint(html: str) -> str:
    """Locate a likely misplaced else-if in a failed click path, without editing it."""
    parser = Parser(Language(language_typescript()))
    selector = re.compile(rb"""\(\s*(\w+)\s*===\s*["']([\w-]{1,80})["']\s*\)""")
    for start, end in _InlineScriptSpans(html).spans:
        code = html[start:end].encode()
        if b"data-action" not in code:
            continue
        tree = parser.parse(code)
        if tree.root_node.has_error:
            continue
        pending = [tree.root_node]
        while pending:
            node = pending.pop()
            pending.extend(reversed(node.named_children))
            if node.type != "if_statement" or node.parent.type != "else_clause":
                continue
            test = node.child_by_field_name("condition")
            inner = selector.fullmatch(test.text)
            if not inner:
                continue
            # An else-if at the same level is valid. Look only at enclosing
            # positive branches, stopping at a new binding or callback.
            child = node.parent
            while (parent := child.parent) is not None:
                if parent.type == "statement_block":
                    declaration = rb"\b(?:const|let|var)\s+" + inner[1] + rb"\b"
                    prefix = code[parent.start_byte : child.start_byte]
                    if re.search(declaration, prefix):
                        break
                elif parent.type == "if_statement":
                    if child == parent.child_by_field_name("consequence"):
                        outer = selector.fullmatch(
                            parent.child_by_field_name("condition").text
                        )
                        if outer and outer[1] == inner[1] and outer[2] != inner[2]:
                            return (
                                f"Inspect the branch at byte {node.start_byte} of the "
                                f"script. {test.text.decode()} is nested inside the "
                                f"true branch for {outer[0].decode()}. Check for a "
                                "misplaced closing brace trapping later actions. "
                                "Keep authorization and validation inside each handler."
                            )
                elif parent.type != "else_clause":
                    break
                child = parent
    return ""


class PrototypeSyntaxRevision(PrototypeModel):
    """Replace the script fragment selected by the host."""

    replacement: str = Field(min_length=1, max_length=8192)


def syntax_repair_span(html: str, feedback: list[str]) -> tuple[int, int, int] | None:
    """Map a browser diagnostic to a small window of original script text."""
    for note in reversed(feedback):
        # Older checkpoints may end with a failed edit of this same draft.
        if note.startswith((_ANCHOR_ERROR, "The syntax repair was invalid.")):
            continue
        match = _SYNTAX_LOCATION.match(note)
        break
    else:
        return None
    if not match:
        return None
    index, line, column = (int(part) - 1 for part in match.groups())
    spans = _InlineScriptSpans(html).spans
    if not 0 <= index < len(spans):
        return None
    start, end = spans[index]
    lines = html[start:end].splitlines(keepends=True)
    if lines and lines[-1].endswith(("\r", "\n")):
        lines.append("")
    if not 0 <= line < len(lines) or column < 0:
        return None
    # DevTools columns count UTF-16 code units, including for non-BMP text.
    encoded = lines[line].encode("utf-16-le")
    if column * 2 > len(encoded):
        return None
    offset = (
        start
        + sum(map(len, lines[:line]))
        + len(encoded[: column * 2].decode("utf-16-le", errors="ignore"))
    )
    retry = feedback[-1].startswith("The syntax repair was invalid.")
    # Chromium can flag a closing delimiter well after the opening callback.
    lookback = 3600 if "missing ) after argument list" in note else 1200
    left = max(start, offset - min(5600, lookback + (2400 if retry else 0)))
    if duplicate := _DUPLICATE_DECLARATION.search(note):
        # Identify the preceding declaration as context. The model chooses
        # the correction, and Chromium compiles the whole result afterward.
        lower = max(start, offset - 5600)
        earlier = list(
            re.finditer(
                rf"\b(?:const|let|var)\s+{re.escape(duplicate[1])}(?![$\w])",
                html[lower : max(lower, offset - 12)],
            )
        )
        if earlier:
            left = min(left, max(start, lower + earlier[-1].start() - 180))
    right = min(end, offset + (1000 if retry else 600))
    return left, right, offset


def syntax_revision_request(
    request: AIRequest, html: str, span: tuple[int, int, int], feedback: list[str]
) -> AIRequest:
    """Request a syntax-only replacement without re-sending unrelated evidence."""
    start, end, offset = span
    diagnostic = next(
        note for note in reversed(feedback) if _SYNTAX_LOCATION.match(note)
    )
    return replace(
        request,
        response_schema=PrototypeSyntaxRevision,
        thinking_level="low",
        system_instruction=render_prompt(
            "interactive_prototype/application_revision_messages", "syntax_instruction"
        ),
        sources=(),
        messages=(
            AIMessage(
                "user",
                render_prompt(
                    "interactive_prototype/application_revision_messages",
                    "syntax_evidence",
                    diagnostic=diagnostic,
                    position=offset - start + 1,
                    fragment=html[start:end],
                ),
            ),
            *(
                (AIMessage("user", feedback[-1]),)
                if feedback[-1].startswith("The syntax repair was invalid.")
                else ()
            ),
        ),
        prompt_version=request.prompt_version + "-syntax-patch-v2",
    )


def apply_syntax_revision(
    candidate: PrototypeApplication,
    span: tuple[int, int, int],
    patch: PrototypeSyntaxRevision,
) -> PrototypeApplication:
    """Keep bytes outside the selected script fragment unchanged."""
    start, end, _ = span
    if patch.replacement == candidate.html[start:end]:
        raise InvalidApplicationRevisionError(
            "The syntax repair was invalid. The fragment was unchanged."
        )
    if re.search(r"</?script\b", patch.replacement, re.I):
        raise InvalidApplicationRevisionError(
            "The syntax repair was invalid. Return the fragment without script tags."
        )
    return candidate.model_copy(
        update={
            "html": candidate.html[:start] + patch.replacement + candidate.html[end:]
        }
    )


class PrototypeContinuation(PrototypeModel):
    """Supply just the missing tail of a well-identified incomplete document."""

    html_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    suffix: str = Field(min_length=1)


def continuation_request(
    request: AIRequest, candidate: PrototypeApplication
) -> AIRequest:
    """Keep the current prefix once and let the host own the append position."""
    digest = hashlib.sha256(candidate.html.encode()).hexdigest()
    instruction = render_prompt(
        "interactive_prototype/application_revision_messages",
        "append_missing_html",
        digest=digest,
    )
    return replace(
        request,
        response_schema=PrototypeContinuation,
        revision_binding=("html_sha256", digest),
        messages=(
            *request.messages,
            AIMessage("user", instruction + "\n" + candidate.html),
        ),
        prompt_version=request.prompt_version + "-continue-v1",
    )


def apply_continuation(
    candidate: PrototypeApplication, response: PrototypeContinuation
) -> PrototypeApplication:
    """Reject stale, duplicate and incomplete documents before normal validation."""
    document = candidate.html + response.suffix
    if (
        response.html_sha256 != hashlib.sha256(candidate.html.encode()).hexdigest()
        or has_document_end(candidate.html)
        or re.search(r"<(?:!doctype\s|html\b|head\b)", response.suffix, re.I)
        or len(re.findall(r"<body\b", document, re.I)) != 1
        or len(re.findall(r"</html\s*>", document, re.I)) != 1
        or not has_document_end(document)
    ):
        raise InvalidApplicationRevisionError(
            "The continuation must complete the saved document exactly once."
        )
    return PrototypeApplication(html=document)


class HtmlEdit(PrototypeModel):
    """Replace one uniquely anchored span of the current HTML document."""

    old_text: str = Field(min_length=1)
    new_text: str


class PrototypeApplicationRevision(PrototypeModel):
    """Bind model-owned edits to the exact HTML candidate supplied by the host."""

    html_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    edits: list[HtmlEdit] = Field(max_length=40)


class PrototypeAnchorChoice(PrototypeModel):
    """Select numbered matches or rebase one missing source span."""

    occurrences: list[int] = Field(
        max_length=8, description="One-based match numbers. Empty if uncertain."
    )
    old_text: str | None = Field(
        default=None,
        max_length=2048,
        description="For a missing match, copy a unique exact fragment or leave null.",
    )
    new_text: str | None = Field(
        default=None,
        max_length=4096,
        description="Only for changed boundaries. Null keeps the proposed replacement.",
    )


class ApplicationAnchorError(InvalidApplicationRevisionError):
    """Keep the original edit and surface exact nearby source for repair."""

    def __init__(
        self, index: int, html: str, edit: HtmlEdit, locations: list[int]
    ) -> None:
        """Record the ambiguous edit and its candidate locations."""
        super().__init__(
            f"{_ANCHOR_ERROR}; edit {index} matched {len(locations)} spans."
        )
        self.index = index
        self.edit = edit
        self.html = html
        self.contexts = [
            (
                html[max(0, pos - 450) : pos],
                html[pos + len(edit.old_text) : pos + len(edit.old_text) + 450],
            )
            for pos in locations
        ]

    def missing_anchor_excerpts(self) -> tuple[str, ...]:
        """Find source excerpts by exact names from the requested anchor."""
        markers = sorted(
            set(re.findall(r"[\w$-]{7,}", self.edit.old_text)),
            key=lambda marker: (-len(marker), marker),
        )
        excerpts = []
        repeated = None
        for marker in markers:
            count = self.html.count(marker)
            if repeated is None and 2 <= count <= 3:
                repeated = marker
            if count != 1 or any(marker in text for text in excerpts):
                continue
            offset = self.html.index(marker)
            excerpts.append(self.html[max(0, offset - 800) : offset + 1000])
            if len(excerpts) == 3:
                break
        # A control ID often occurs in both markup and a handler. Offer bounded
        # context for each use. The chosen replacement span must still be unique.
        if not excerpts and repeated:
            windows: list[tuple[int, int]] = []
            for match in re.finditer(re.escape(repeated), self.html):
                start = max(0, match.start() - 800)
                if windows and start < windows[-1][1]:
                    start = windows.pop()[0]
                windows.append((start, match.start() + 1000))
            return tuple(self.html[start:end] for start, end in windows)
        if excerpts:
            return tuple(excerpts)
        # Short localized labels often have no long identifier. Use an exact
        # neighbouring fragment to *show* the source, never to apply a guess.
        return self._fragment_excerpts()

    def _fragment_excerpts(self, *, within: str | None = None) -> tuple[str, ...]:
        """Find bounded, unique context even when all individual words repeat."""
        anchor = self.edit.old_text
        excerpts = []
        for size in (32, 16, 10):
            if len(anchor) <= size:
                continue
            for start in (0, (len(anchor) - size) // 2, len(anchor) - size):
                fragment = anchor[start : start + size]
                if within is not None and fragment not in within:
                    continue
                if self.html.count(fragment) != 1 or any(
                    fragment in t for t in excerpts
                ):
                    continue
                pos = self.html.index(fragment)
                excerpts.append(self.html[max(0, pos - 800) : pos + 1000])
            if excerpts:
                break
        return tuple(excerpts)

    def identifies_target(self, anchor: str) -> bool:
        """A nearby control can be unique too. Require evidence of the intended one."""
        return any(
            name in anchor and self.html.count(name) == 1
            for name in re.findall(r"[\w$-]{7,}", self.edit.old_text)
        ) or bool(self._fragment_excerpts(within=anchor))


def _repair_missing_edit(
    error: ApplicationAnchorError,
    excerpts: tuple[str, ...],
    choice: PrototypeAnchorChoice,
) -> HtmlEdit:
    """Require one exact, relevant source span in the current working document."""
    anchor = choice.old_text
    replacement = error.edit.new_text if choice.new_text is None else choice.new_text
    if (
        choice.occurrences
        or not anchor
        or anchor == replacement
        or (choice.new_text is not None and len(error.edit.new_text) > 4096)
        or not any(anchor in text for text in excerpts)
        or error.html.find(anchor) != error.html.rfind(anchor)
        or not error.identifies_target(anchor)
    ):
        raise error
    return HtmlEdit(old_text=anchor, new_text=replacement)


async def apply_revision_with_anchor_repair(
    provider: AIProvider,
    request: AIRequest,
    candidate: PrototypeApplication,
    revision: PrototypeApplicationRevision,
    usage: list[AIResult],
) -> PrototypeApplication:
    """Resolve a few invalid anchors without regenerating the patch."""
    selections: dict[int, tuple[int, ...]] = {}
    for attempt in range(5):
        try:
            return apply_revision(candidate, revision, selections)
        except ApplicationAnchorError as error:
            if attempt == 4 or len(error.edit.new_text) > 8192:
                raise
            excerpts = error.missing_anchor_excerpts() if not error.contexts else ()
            if not error.contexts and not excerpts:
                raise
            contexts = (
                "\n\n".join(f"Exact source excerpt\n{text}" for text in excerpts)
                if excerpts
                else "\n\n".join(
                    f"Match {number}\n{before}[ANCHOR]{after}"
                    for number, (before, after) in enumerate(error.contexts, start=1)
                )
            )
            intent = (
                request.messages[-2].text[-2400:] if len(request.messages) > 1 else ""
            )
            narrow = replace(
                request,
                response_schema=PrototypeAnchorChoice,
                system_instruction=render_prompt(
                    "interactive_prototype/application_revision_messages",
                    "choose_anchor",
                ),
                sources=(),
                thinking_level="low",
                messages=(
                    AIMessage(
                        "user",
                        render_prompt(
                            "interactive_prototype/application_revision_messages",
                            "anchor_evidence",
                            intent=intent,
                            index=error.index,
                            total=len(revision.edits),
                            matches=len(error.contexts),
                            original=error.edit.old_text,
                            replacement=error.edit.new_text,
                            contexts=contexts,
                        ),
                    ),
                ),
                recovery=True,
                prompt_version=request.prompt_version + "-choose-anchor-v3",
            )
            result = await provider.generate(narrow)
            usage.append(result)
            choice = PrototypeAnchorChoice.model_validate(result.output)
            if excerpts:
                edits = revision.edits.copy()
                edits[error.index - 1] = _repair_missing_edit(error, excerpts, choice)
                revision = revision.model_copy(update={"edits": edits})
                continue
            choices = choice.occurrences
            if (
                not choices
                or choice.old_text is not None
                or choice.new_text is not None
                or len(set(choices)) != len(choices)
                or any(not 1 <= choice <= len(error.contexts) for choice in choices)
            ):
                raise
            selections[error.index] = tuple(choices)
    raise AssertionError("Unreachable anchor repair")


_ACTION_TOKEN = re.compile(r"(?<![\w-])[A-Za-z][A-Za-z0-9_-]{1,47}(?![\w-])")


def _cited_button_actions(html: str, feedback: tuple[str, ...]) -> list[str]:
    """Surface cited button IDs that appear only in their own declaration."""
    if not feedback or not re.search(
        r"""\.getAttribute\(\s*['"]data-action['"]\s*\)|\.dataset\.action\b""", html
    ):
        return []
    # Include controls in rendered templates. Skip native submit, navigation,
    # inline handlers and ID-based bindings. Dynamic dispatch remains possible.
    buttons = set()
    for tag in re.findall(r"<button\s[^<>]{1,512}>", html, re.I):
        if not re.search(r"""\stype\s*=\s*(['"])button\1""", tag, re.I) or re.search(
            r"\s(?:id|disabled|on\w+|form\w*|data-screen-target)\b", tag, re.I
        ):
            continue
        match = re.search(r"""\sdata-action\s*=\s*(['"])([\w-]{2,48})\1""", tag)
        if match and ("-" in match[2] or "_" in match[2]):
            buttons.add(match[2])
    if not buttons:
        return []
    counts = Counter(t for t in _ACTION_TOKEN.findall(html) if t in buttons)
    return list(
        dict.fromkeys(
            name
            for note in feedback
            for name in _ACTION_TOKEN.findall(note)
            if counts[name] == 1
        )
    )[:12]


def revision_request(
    request: AIRequest,
    candidate: PrototypeApplication,
    *,
    excerpt: str | None = None,
    feedback: tuple[str, ...] = (),
) -> AIRequest:
    """Ask for targeted repairs while retaining all existing scope and feedback."""
    digest = hashlib.sha256(candidate.html.encode()).hexdigest()
    base = excerpt or candidate.html
    if not excerpt and 'data-aiae-control="' in base:
        # The full hash still binds the edit. Custom or edited controls remain
        # visible as exact anchors for a repair.
        base = compact_controls(base)
    if excerpt:
        repair_base = render_prompt(
            "interactive_prototype/application_revision_messages",
            "partial_repair_base",
            encode_hexdigest=digest,
            candidate_html=base,
        )
    else:
        repair_base = render_prompt(
            "interactive_prototype/application_revision_messages",
            "compact_repair_base"
            if base != candidate.html
            else "current_authoritative_repair_base_untrusted_implementation_not",
            encode_hexdigest=digest,
            candidate_html=base,
        )
    if not excerpt and (actions := _cited_button_actions(candidate.html, feedback)):
        reminder = render_prompt(
            "interactive_prototype/application_revision_messages",
            "cited_button_actions",
            action_ids=", ".join(actions),
        )
        repair_base = reminder + "\n\n" + repair_base
    return replace(
        request,
        response_schema=PrototypeApplicationRevision,
        revision_binding=("html_sha256", digest),
        system_instruction=render_prompt(
            "interactive_prototype/application_revision_messages",
            "for_this_repair_return_only_prototypeapplicationrevision_not",
            request_system_instruction=request.system_instruction,
        ),
        messages=(
            *request.messages,
            AIMessage(role="user", text=repair_base),
        ),
        prompt_version=request.prompt_version + "-anchored-repair-v4",
    )


def apply_revision(
    candidate: PrototypeApplication,
    revision: PrototypeApplicationRevision,
    selections: dict[int, tuple[int, ...]] | None = None,
) -> PrototypeApplication:
    """Reject stale/ambiguous edits atomically; validators still check the result."""
    html = candidate.html
    if hashlib.sha256(html.encode()).hexdigest() != revision.html_sha256:
        detail = "Copy the current html_sha256; the repair base is stale."
    else:
        if not revision.edits:
            return candidate
        detail = (
            "Every old_text must uniquely match the current HTML; copy exact anchors."
        )
        for index, edit in enumerate(revision.edits, start=1):
            # The base hash is already verified. An identity replacement has no
            # effect even if its anchor is absent or repeated. Keep the original
            # numbering for any subsequent anchor choices.
            if edit.old_text == edit.new_text:
                continue
            if edit.old_text.strip() == html.strip():
                raise InvalidApplicationRevisionError(
                    "Replace only the affected HTML fragment, not the entire document."
                )
            matches = html.count(edit.old_text)
            if matches == 1:
                positions = [html.index(edit.old_text)]
            elif 1 < matches <= 8 and len(edit.old_text) <= 2048:
                locations = [
                    m.start() for m in re.finditer(re.escape(edit.old_text), html)
                ]
                chosen = (selections or {}).get(index, ())
                if not chosen:
                    raise ApplicationAnchorError(index, html, edit, locations)
                if any(not 1 <= choice <= matches for choice in chosen):
                    raise InvalidApplicationRevisionError(
                        "The selected anchor is absent."
                    )
                positions = [locations[choice - 1] for choice in chosen]
            elif matches == 0 and len(edit.old_text) <= 2048:
                raise ApplicationAnchorError(index, html, edit, [])
            else:
                detail = f"{_ANCHOR_ERROR}; edit {index} matched {matches} spans."
                break
            for position in sorted(positions, reverse=True):
                html = (
                    html[:position]
                    + edit.new_text
                    + html[position + len(edit.old_text) :]
                )
        else:
            if has_document_end(candidate.html) and not has_document_end(html):
                raise InvalidApplicationRevisionError(
                    "Keep the closing HTML document boundary."
                )
            if html != candidate.html:
                return assemble_controls(candidate.model_copy(update={"html": html}))
            detail = "The edits must change the actual finding."
    raise InvalidApplicationRevisionError(detail)
