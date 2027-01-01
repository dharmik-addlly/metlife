"""Locate affected screens, journeys and shared markup so targeted prototype

edits preserve content and behavior outside the requested change.
"""

import re
from html.parser import HTMLParser
from itertools import pairwise

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.prototype.schemas import PrototypePlan
from core.v1.services.prototype.validation import _VOID_ELEMENTS, invalid

_TARGET = re.compile(r"^(SCR-\d{3,}) · ")
_EXPLICIT_TARGET = re.compile(r"\bonly\b[^.!?\n]*?\b(?:in|on|for) (SCR-\d{3,})\b")


def _comment_text(message: AIMessage) -> str:
    """Remove only the host's review envelope before parsing a requested scope."""
    body = message.text
    header = re.match(r"^REVIEW COMMENT \[([^\n]+)\]\n", body)
    if not header:
        return body
    prefix = render_prompt(
        "shared/evidence_service_messages", "review_comment", id=header[1], body=""
    )
    return (
        body.removeprefix(prefix) if body.startswith(prefix) else body[header.end() :]
    )


def keep_screen_plan(messages: tuple[AIMessage, ...]) -> bool:
    """Validate the existing plan first for explicit HTML-only edits."""
    for message in messages:
        if (
            message.role != "user"
            or message.questions_with_replies
            or message.decision_records
        ):
            return False
        body = _comment_text(message).strip()
        directive = re.match(
            r"^(?:html only|keep the (?:reviewed )?screen plan unchanged)[.:\n]",
            body,
            re.IGNORECASE,
        )
        # Mixed instructions need the full plan reviewer. A scope label
        # alone cannot settle a request about inventory or business rules.
        if not directive or re.search(
            r"\b(?:screens?|pages?|views?|routes?|journeys?|navigation|menus?|"
            r"plans?|workflows?|requirements?|rules?|permissions?|roles?|"
            r"acceptance|scenarios?|decisions?|SCR-\d+|REQ-\d+|TC-\d+)\b",
            body[directive.end() :],
            re.IGNORECASE,
        ):
            return False
    return bool(messages)


def affected_screens(
    messages: tuple[AIMessage, ...], previous: PrototypePlan
) -> set[str] | None:
    """A whole-prototype review has no screen restriction."""
    if not messages:
        return None
    known = {screen.screen_id for screen in previous.screens}
    selected = set()
    for message in messages:
        body = _comment_text(message)
        match = _TARGET.match(body)
        if not match:
            match = _EXPLICIT_TARGET.search(body)
            if match and set(re.findall(r"\bSCR-\d{3,}\b", body)) != {match[1]}:
                return None
        if not match:
            return None
        if match[1] not in known:
            invalid(
                f"The requested screen {match[1]} is not in the previous prototype."
            )
        selected.add(match[1])
    related = {
        endpoint
        for screen in previous.screens
        for action in screen.interactions
        if action.target_screen_id
        and {screen.screen_id, action.target_screen_id} & selected
        for endpoint in (screen.screen_id, action.target_screen_id)
    }
    return selected | related


def validate_plan_scope(
    previous: PrototypePlan, current: PrototypePlan, affected: set[str]
) -> None:
    """Preserve the inventory and unrelated screens during a targeted edit."""
    old = {item.screen_id: item for item in previous.screens}
    new = {item.screen_id: item for item in current.screens}
    if old.keys() != new.keys():
        invalid(
            "A screen-specific revision must retain the screen inventory. "
            "Request changes to the prototype to add or remove screens."
        )
    changed = sorted(key for key in old.keys() - affected if old[key] != new[key])
    if changed:
        invalid(
            f"Preserve the existing plan for unrelated screens: {', '.join(changed)}."
        )

    def untouched(plan: PrototypePlan) -> list:
        """Keep journeys that do not reference any affected screen."""
        return [
            journey
            for journey in plan.journeys
            if not affected.intersection(journey.screen_ids)
        ]

    if untouched(previous) != untouched(current):
        invalid("Preserve journeys that do not include affected screens.")


class _ScreenMarkup(HTMLParser):
    """Capture literal screen containers without executing their JavaScript."""

    def __init__(self, html: str) -> None:
        """Index the shared and screen-specific portions of the supplied markup."""
        super().__init__()
        self.html = html
        self.lines = [0, *(match.end() for match in re.finditer(r"\n", html))]
        self.stack: list[tuple[str, str | None, int]] = []
        self.screens: dict[str, str] = {}
        self.spans: list[tuple[int, int]] = []
        self.executable: list[str] = []
        self.bindings: list[tuple[str, str, str | None]] = []
        self.feed(html)

    def _index(self) -> int:
        """Convert the parser position to an absolute offset in the original HTML."""
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Track the opening offset of each non-void element."""
        self.bindings.extend(
            (tag, key, value)
            for key, value in attrs
            if key in {"id", "data-screen-target", "href", "form"}
        )
        if tag not in _VOID_ELEMENTS:
            self.stack.append((tag, dict(attrs).get("data-screen-id"), self._index()))

    def handle_endtag(self, tag: str) -> None:
        """Close the matching element and record its exact source range."""
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] != tag:
                continue
            _, screen, start = self.stack[i]
            del self.stack[i:]
            end = self.html.index(">", self._index()) + 1
            if tag in {"script", "style"}:
                self.executable.append(self.html[start:end])
            if screen:
                self.spans.append((start, end))
                self.screens[screen] = self.html[start:end]
            break

    def shared_content(self) -> tuple[list[str], list[str]]:
        """Return markup outside protected screens and executable sections."""
        outside = []
        cursor = 0
        for start, end in self.spans:
            outside.append(self.html[cursor:start])
            cursor = end
        outside.append(self.html[cursor:])
        return outside, self.executable


def retain_protected_markup(previous: str, current: str, protected: set[str]) -> str:
    """Carry protected containers forward exactly before validating a scoped draft."""
    if not protected or previous == current:
        return current
    old, new = _ScreenMarkup(previous), _ScreenMarkup(current)
    if (
        not protected <= old.screens.keys() & new.screens.keys()
        or len(new.spans) != len(new.screens)
        or len(old.spans) != len(old.screens)
    ):
        return current
    # Nested or repeated containers have no safe independent splice. The
    # normal structural checks handle them without changing the candidate.
    if any(a[1] > b[0] for a, b in pairwise(new.spans)):
        return current
    for key, (start, end) in reversed(list(zip(new.screens, new.spans, strict=True))):
        if key in protected and old.screens[key] != new.screens[key]:
            current = current[:start] + old.screens[key] + current[end:]
    return current


def validate_markup_scope(previous: str, current: str, unaffected: set[str]) -> bool:
    """Check protected containers and report whether shared code needs a browser run."""
    if not unaffected or previous == current:
        return False
    old, new = _ScreenMarkup(previous), _ScreenMarkup(current)
    changed = sorted(
        key
        for key in unaffected
        if key not in old.screens or old.screens[key] != new.screens.get(key)
    )
    if changed:
        invalid(
            "Preserve the exact HTML containers for unrelated screens: "
            + ", ".join(changed)
            + "."
        )
    return old.shared_content() != new.shared_content()


# Only paint, typography and spacing declarations may vary in an appearance
# edit. Layout/visibility controls and every executable byte stay comparable.
_PAINT_PROPERTY = re.compile(
    r"(?:color|background-color|font-(?:family|size|weight|style)|line-height|"
    r"letter-spacing|text-align|border(?:-(?:top|right|bottom|left))?"
    r"(?:-(?:color|width|style|radius))?|border-radius|box-shadow|"
    r"(?:padding|margin)(?:-(?:top|right|bottom|left))?|(?:row-|column-)?gap)"
)
_TONE_PROPERTY = re.compile(r"--tone-(?:success|warning|danger|neutral)-(?:ink|bg)")
_ATTRIBUTE = re.compile(
    r"""\s+([^\s"'<>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?"""
)


def _paint_signature(tag: str) -> str:
    """Remove only unambiguous inline decorative declarations from a start tag."""
    start = re.match(r"<[^\s/>]+", tag)
    if not start:
        return tag
    pos = start.end()
    pieces = [tag[:pos]]
    seen = False
    while attr := _ATTRIBUTE.match(tag, pos):
        pos = attr.end()
        if attr[1].lower() != "style":
            pieces.append(attr[0])
            continue
        if seen or attr[2] is None and attr[3] is None:
            return tag
        seen = True
        style = attr[2] or attr[3] or ""
        # Embedded CSS strings, escapes, entities and comments can change the
        # meaning of a delimiter. Keep the entire attribute literal in that case.
        if re.search(r"""['"\\&{}<>@]|/\*""", style):
            return tag
        kept = []
        for declaration in style.split(";"):
            if not declaration.strip():
                continue
            name, _, value = declaration.partition(":")
            if _TONE_PROPERTY.fullmatch(name.strip()) and re.fullmatch(
                r"#(?:[a-fA-F0-9]{3}|[a-fA-F0-9]{6})", value.strip()
            ):
                continue
            if not (
                _PAINT_PROPERTY.fullmatch(name.strip().lower())
                and re.fullmatch(r"""[\w\s.#,%()/'"+-]+""", value, re.ASCII)
                and not re.search(r"(?:url|expression)\s*\(", value, re.I)
            ):
                kept.append(declaration)
        if kept:
            pieces.append(' style="' + ";".join(kept) + '"')
    return "".join(pieces) + tag[pos:] if re.fullmatch(r"\s*/?>", tag[pos:]) else tag


class _AppearanceMarkup(_ScreenMarkup):
    """Compare approved behavior while allowing paint edits on one screen."""

    def __init__(self, html: str, screen_id: str) -> None:
        """Collect bounded tag spans in the selected screen only."""
        self.screen_id = screen_id
        self.paint_tags: list[tuple[int, int, str]] = []
        super().__init__(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Collect the selected element and its non-executable descendants."""
        selected = dict(attrs).get("data-screen-id", "")
        if tag not in {"script", "style", "template"} and (
            selected == self.screen_id
            or any(screen == self.screen_id for _, screen, _ in self.stack)
        ):
            raw = self.get_starttag_text()
            pos = self._index()
            self.paint_tags.append((pos, pos + len(raw), _paint_signature(raw)))
        super().handle_starttag(tag, attrs)

    def signature(self) -> str | None:
        """Return unchanged behavior bytes when screen boundaries are unambiguous."""
        if self.screen_id not in self.screens or len(self.screens) != len(self.spans):
            return None
        # Nested screen containers cannot be edited independently.
        if any(a[1] > b[0] for a, b in pairwise(sorted(self.spans))):
            return None
        pieces = []
        cursor = 0
        for start, end, signature in self.paint_tags:
            pieces.extend((self.html[cursor:start], signature))
            cursor = end
        return "".join((*pieces, self.html[cursor:]))


def appearance_screen(html: str, screen_id: str) -> str | None:
    """Return the exact editable container when it is uniquely addressable."""
    parsed = _AppearanceMarkup(html, screen_id)
    return parsed.screens.get(screen_id) if parsed.signature() is not None else None


def validate_appearance(previous: str, current: str, screen_id: str) -> None:
    """Reject changes to text, bindings, shared CSS or other screens before review."""
    before = _AppearanceMarkup(previous, screen_id).signature()
    if before is None or before != _AppearanceMarkup(current, screen_id).signature():
        invalid(
            f"Change only inline colors, fonts, borders or spacing inside {screen_id}. "
            "Preserve all other markup, text, attributes, stylesheets and scripts."
        )
