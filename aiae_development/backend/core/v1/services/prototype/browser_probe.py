"""Run browser behavior checks inside the disposable preview worker. Read

prototype revisions from stdin and return diagnostic outcomes through stdout.
"""

import base64
import json
import re
import sys
from collections.abc import Callable
from html.parser import HTMLParser
from itertools import pairwise

from playwright.sync_api import (
    Browser,
    BrowserType,
    Error,
    Frame,
    Locator,
    Page,
    expect,
    sync_playwright,
)
from playwright.sync_api import TimeoutError as PlaywrightTimeout

CONTROLS = "button,input:not([type=hidden]),select,textarea,a[href],[role=button]"


class TransitionSetupError(Error):
    """The browser could not reach the action with its intended prerequisites."""


class InlineScripts(HTMLParser):
    """Collect executable inline scripts in document order."""

    def __init__(self) -> None:
        """Initialize the ordered list of executable script contents."""
        super().__init__()
        self.scripts: list[str] = []
        self.collect = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Recognize inline classic JavaScript and ignore external scripts."""
        if tag == "script":
            attributes = dict(attrs)
            self.collect = "src" not in attributes and attributes.get("type") in {
                None,
                "text/javascript",
                "application/javascript",
            }

    def handle_data(self, data: str) -> None:
        """Append the source of the current inline script."""
        if self.collect:
            self.scripts.append(data)

    def handle_endtag(self, tag: str) -> None:
        """Stop collecting source when the script element ends."""
        if tag == "script":
            self.collect = False


def check_inline_syntax(page: Page, html: str) -> str | None:
    """Ask Chromium for an exact source location without running candidate scripts."""
    scripts = InlineScripts()
    scripts.feed(html)
    session = page.context.new_cdp_session(page)
    try:
        session.send("Runtime.enable")
        for index, script in enumerate(scripts.scripts, start=1):
            result = session.send(
                "Runtime.compileScript",
                {"expression": script, "sourceURL": "", "persistScript": False},
            )
            if detail := result.get("exceptionDetails"):
                line = detail["lineNumber"]
                column = detail["columnNumber"]
                description = detail.get("exception", {}).get("description", "")
                reason = description.partition("\n")[0].removeprefix("SyntaxError: ")
                lines = script.splitlines()
                edge = ""
                if 0 <= line < len(lines):
                    before = lines[line][:column].rstrip()
                    after = re.match(r"(?:var|let|const)\b", lines[line][column:])
                    if before.endswith(")") and after:
                        edge = f" Check the statement separator before {after[0]}."
                return (
                    "The browser could not parse the preview JavaScript. "
                    f"Check inline script {index}, line {line + 1}, "
                    f"column {column + 1}."
                    + (f" Parser error: {reason[:180]}" if reason else "")
                    + edge
                )
    finally:
        session.detach()
    return None


def script_failure(errors: list[Error]) -> str:
    """Report known script failures without returning raw page data or stacks."""
    messages = [str(error).strip() for error in errors]
    diagnostics = []
    for message in messages:
        if re.match(
            r"(?:TypeError: )?Cannot (?:set|read) properties of null "
            r"\((?:setting|reading) "
            r"'(?:textContent|innerHTML|hidden|value|style|classList)'",
            message,
        ):
            diagnostics.append(
                "A missing element caused a render failure. Check the selector "
                "and whether a prior update replaced its parent content."
            )
            break
        match = re.fullmatch(
            r"(?:ReferenceError: )?([a-zA-Z_$][a-zA-Z0-9_$]{0,60}) is not defined",
            message,
        )
        if match:
            diagnostics.append(
                f"The preview references undefined JavaScript name {match[1]}."
            )
            break
    if any(
        re.search(r"unexpected (?:token|identifier)|unterminated string", message, re.I)
        for message in messages
    ):
        diagnostics.append(
            "The browser could not parse the preview JavaScript. Check missing "
            "statement separators after function calls and verify matching braces, "
            "parentheses and string delimiters. Escape line breaks in quoted text."
        )
    if any(
        "content security policy" in message.lower() and "unsafe-eval" in message
        for message in messages
    ):
        diagnostics.append(
            "The preview sandbox blocked dynamic JavaScript evaluation. Replace "
            "eval, new Function, or string-based timers with ordinary functions "
            "and event handlers. Keep the sandbox policy intact."
        )
    return " ".join(diagnostics) or "The preview raised a JavaScript error."


def preview_frame(page: Page, html: str) -> Frame:
    """Load the same opaque-origin preview used in the workspace."""
    page.set_content(
        "<style>body{margin:0}iframe{display:block}</style>"
        '<iframe sandbox="allow-scripts allow-forms" '
        'style="border:0;width:100vw;height:100vh"></iframe>'
    )
    page.locator("iframe").evaluate("(frame, html) => frame.srcdoc = html", html)
    frame = page.locator("iframe").element_handle().content_frame()
    assert frame is not None
    if "<iframe data-aiae-fixture-host" in html:
        host = frame.locator("iframe[data-aiae-fixture-host]").element_handle()
        frame = host.content_frame()
        assert frame is not None
    frame.wait_for_function("typeof window.prototypePreview?.navigate === 'function'")
    return frame


def translation_issues(frame: Frame) -> list[str]:
    """Verify declared DOM keys in flat locale dictionaries inside the sandbox."""
    gaps = frame.evaluate("""() => {
        const labels = document.querySelectorAll('[data-i18n]');
        if (!labels.length || typeof I18N !== 'object' || !I18N) return [];
        const locales = Object.keys(I18N).filter(code =>
            /^[a-z]{2,3}(-[a-zA-Z]+)*$/.test(code) && I18N[code] &&
            typeof I18N[code] === 'object' && !Array.isArray(I18N[code]));
        if (locales.length < 2) return [];
        const keys = new Set(Array.from(labels, el => el.dataset.i18n));
        const gaps = [];
        for (const key of keys) {
            if (!/^[a-zA-Z0-9_.-]{1,80}$/.test(key)) continue;
            const values = locales.map(code => I18N[code][key]);
            if (!values.some(v => typeof v === 'string') ||
                values.some(v => v != null && typeof v !== 'string')) continue;
            const missing = locales.filter((_,i) => !values[i]?.trim());
            if (missing.length) gaps.push(key + ' (' + missing.join(', ') + ')');
            if (gaps.length === 24) break;
        }
        return gaps;
    }""")
    if not gaps:
        return []
    return ["Missing UI translations for data-i18n keys: " + ", ".join(gaps)]


def capture_view(
    page: Page, screen: str | None, views: dict[str, str], width: int
) -> None:
    """Sample a desktop/phone pair and one more desktop destination in this pass."""
    if width not in (1440, 390) or len(views) >= 3:
        return
    try:
        if not isinstance(screen, str) or not re.fullmatch(r"SCR-\d{3,8}", screen):
            return
        key = f"{screen}-{width}"
        if key in views or (width == 390 and any(k.endswith("-390") for k in views)):
            return
        image = page.screenshot(type="jpeg", quality=55, timeout=900)
        # Leave room for progress and diagnostics in the bounded container output.
        if len(image) <= 84_000:
            views[key] = base64.b64encode(image).decode("ascii")
    except Error:
        # A missing optional image must never turn into a failed business check.
        return


def viewport_issues(
    page: Page,
    frame: Frame,
    views: dict | None = None,
    *,
    signals: dict | None = None,
    outcome: str | None = None,
    status_screens: tuple[str, ...] = (),
) -> list[str]:
    """Check page overflow on the open screen without replaying its journey."""
    issues = []
    desktop_actions: dict[str, set[int]] = {}
    check_narrow = False
    try:
        for width in (1440, 768, 390, 320):
            if width == 320 and not check_narrow:
                break
            if width != 1440:
                page.set_viewport_size({"width": width, "height": 850})
            # Read the same layout snapshot for all checks, including the
            # password exclusion. Do not return control text or input values.
            layout = frame.evaluate(
                """audit => {
                const visible = el => el.checkVisibility({visibilityProperty:true});
                const screen = [...document.querySelectorAll('[data-screen-id]')]
                    .find(visible);
                const nav = document.querySelector('nav[data-primary-nav]');
                const phone = innerWidth <= 390;
                const closed = phone && !!nav?.offsetWidth &&
                    getComputedStyle(nav).visibility === 'hidden' &&
                    !!screen && screen.offsetWidth < innerWidth / 2 &&
                    screen.getBoundingClientRect().left >= innerWidth / 2;
                const actions = [...document.querySelectorAll(
                    'button, a[href], [role=button]'
                )].filter(visible);
                // A hidden column removes its controls from the visible geometry
                // check. Compare only row positions. A replacement mobile view,
                // disclosure or equivalent action must remain a valid design.
                const activeRows = [], lostRows = [];
                if (screen && innerWidth !== 768) {
                    const rows = screen.querySelectorAll('tr');
                    const replacements = phone ? new Set(actions.filter(
                        el => screen.contains(el)
                    ).map(el => el.dataset.action)) : null;
                    rows.forEach((row, index) => {
                        if (!visible(row)) return;
                        const controls = [...row.querySelectorAll(
                            'button,a[href],[role=button],summary,select,[tabindex]'
                        )];
                        if (!phone) {
                            if (controls.some(el => el.dataset.action && visible(el)))
                                activeRows.push(index);
                        } else if (!row.matches('[tabindex],[role=button]') &&
                            !controls.some(visible) && controls.some(el =>
                                el.dataset.action &&
                                !replacements.has(el.dataset.action)
                                && el.closest('td') && !visible(el.closest('td'))))
                            lostRows.push(index);
                    });
                }
                const offscreen = phone && actions.some(el => {
                    if (!el.closest('tr')) return false;
                    const box = el.getBoundingClientRect();
                    return box.left < -1 || box.right > innerWidth + 1;
                });
                const clipped = actions.some(el => {
                    // Only literal text buttons. Ignore ellipses, scrollable
                    // areas, decorative icon spans and visually hidden labels.
                    if (!el.matches('button') || el.childElementCount ||
                        !el.textContent.trim() || !el.clientWidth ||
                        el.scrollWidth <= el.clientWidth + 2) return false;
                    const css = getComputedStyle(el);
                    return ['clip', 'hidden'].includes(css.overflowX) &&
                        css.textOverflow === 'clip' && css.fontSize !== '0px' &&
                        css.textIndent === '0px';
                });
                // Count candidates in the same read. The existing reviewer
                // must confirm them against source before requesting a patch.
                const hints = [];
                if (audit && screen) {
                    const primary = [...screen.querySelectorAll('[data-aiae-primary]')]
                        .filter(el => visible(el) && el.getClientRects().length);
                    if (primary.length && primary.every(el =>
                        el.getBoundingClientRect().top >= innerHeight)) {
                        hints.push('primary_below_fold');
                        // A metrics panel and the primary action can be in
                        // different sections. Identify what was measured
                        // without capturing labels, IDs or field values.
                        const first = primary.reduce((a, b) =>
                            a.getBoundingClientRect().top <=
                            b.getBoundingClientRect().top ? a : b);
                        const metrics = [...screen.querySelectorAll(
                            '[data-aiae-metrics]'
                        )].find(el => visible(el) && el.getClientRects().length)
                            ?.getBoundingClientRect();
                        hints.push({
                            primary_tag: first.tagName,
                            top_px: Math.floor(first.getBoundingClientRect().top),
                            viewport_px: innerHeight,
                            ...(metrics ? {
                                metrics_top_px: Math.floor(metrics.top),
                                metrics_bottom_px: Math.ceil(metrics.bottom)
                            } : {})
                        });
                    }
                    if (!phone && [...screen.querySelectorAll('input,select,textarea')]
                        .some(el => visible(el) && !el.disabled && !el.labels?.length &&
                            !['hidden','submit','reset','button','image']
                                .includes(el.type) &&
                            !['aria-label','aria-labelledby','title'].some(k =>
                                el.getAttribute(k)?.trim()))) hints.push('field_name');
                    if (nav?.hidden && visible(nav)) hints.push('hidden_nav');
                    // Only compare opaque sRGB text and its own flat fill.
                    // Inherited backgrounds and images need visual review.
                    const luminance = color => {
                        if (!color.startsWith('rgb(')) return null;
                        const [r,g,b] = color.slice(4,-1).split(',').map(v => {
                            const x = Number(v)/255;
                            return x <= 0.04045 ? x/12.92 : ((x+0.055)/1.055)**2.4;
                        });
                        return 0.2126*r + 0.7152*g + 0.0722*b;
                    };
                    if (!phone && [...screen.querySelectorAll(
                        'button, [role=button], [data-tone], [class*="badge"]'
                    )].some(el => {
                        // Decorative SVGs share the label's ink. A nested text
                        // element could have a different fill or foreground.
                        if (el.disabled ||
                            el.querySelector(':scope > :not(svg[aria-hidden=true])') ||
                            !el.textContent.trim() || !visible(el)) return false;
                        const css = getComputedStyle(el);
                        if (css.backgroundImage !== 'none') return false;
                        const a = luminance(css.color);
                        const b = luminance(css.backgroundColor);
                        if (a === null || b === null) return false;
                        const large = parseFloat(css.fontSize) >=
                            (Number(css.fontWeight) >= 700 ? 18.667 : 24);
                        const ratio = (Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);
                        return ratio < (large ? 3 : 4.5);
                    })) hints.push('text_contrast');
                    if (phone && actions.some(el => {
                        const box = el.getBoundingClientRect();
                        return box.height > 0 && box.height < 44 &&
                            el.matches('button, [role=button], nav a');
                    })) hints.push('small_target');
                    if (phone && actions.some(el => el.closest('nav') &&
                        el.tabIndex >= 0 && !el.closest('[inert]') &&
                        el.getBoundingClientRect().right <= 0))
                        hints.push('offscreen_nav');
                }
                return {closed, offscreen, clipped, hints, activeRows, lostRows,
                    placeholder:/\blorem ipsum\b/i.test(
                        (screen || document.body).innerText || ''),
                    id:screen?.dataset.screenId,
                    private:[...document.querySelectorAll('input[type=password]')]
                        .some(el => el.checkVisibility()),
                    overflow:document.documentElement.scrollWidth -
                        document.documentElement.clientWidth};
            }""",
                signals is not None and width != 768,
            )
            name = layout.get("id")
            if views is not None and not layout["private"]:
                capture_view(page, name, views, width)
            if not isinstance(name, str) or not re.fullmatch(r"SCR-\d{3,8}", name):
                name = "entry"
            if signals is not None and layout.get("hints"):
                signals[f"{name}-{width}"] = layout["hints"]
            if width == 1440:
                check_narrow = name in status_screens
                desktop_actions[name] = set(layout["activeRows"])
            if (
                width <= 390
                and outcome
                and not frame.locator(f"css={outcome}").filter(visible=True).count()
            ):
                issues.append(
                    f"Phone layout hides the final checked result at {width}px "
                    f"on {name}. Keep {outcome} visible with its record."
                )
            if width <= 390 and desktop_actions.get(name, set()).intersection(
                layout["lostRows"]
            ):
                issues.append(
                    f"At {width}px on {name} a visible table row loses all actions. "
                    "Scope column hiding to that table and preserve its actions."
                )
            if layout["clipped"]:
                issues.append(
                    f"A button label is clipped at {width}px on {name}. "
                    "Allow wrapping or give the action enough width."
                )
            if layout["closed"]:
                issues.append(
                    f"At {width}px the closed navigation leaves less than half the "
                    "viewport for the active screen. Remove its layout space."
                )
            if layout["offscreen"]:
                issues.append(
                    f"Phone layout hides a row action at {width}px on {name}. "
                    "Keep the record identity, status and action in view together."
                )
            if width == 1440 and layout.get("placeholder"):
                issues.append(
                    f"Remove placeholder 'Lorem ipsum' copy from {name} and replace "
                    "it with domain-specific content."
                )
            overflow = layout["overflow"]
            if overflow > 1:
                issues.append(
                    f"Preview overflows by {overflow}px at {width}px on {name}."
                )
    finally:
        page.set_viewport_size({"width": 1440, "height": 850})
    return issues


def select_option(locator: Locator, value: str) -> None:
    """Prefer the displayed label. A stable value can identify a decorated label."""
    options = locator.evaluate(
        """el => Array.from(el.options, o => [o.label, o.value,
            !o.matches(':disabled') && !o.closest('[hidden]') && !!o.label.trim()])"""
    )
    labels = [o for o in options if o[0] == value]
    matches = labels or [o for o in options if o[1] == value]
    if len(matches) > 1:
        raise Error("Multiple options match. Use a unique visible option label.")
    if matches and not matches[0][2]:
        raise Error("The matching option is hidden, blank or disabled.")
    if matches and not labels:
        locator.select_option(value=value)
    else:
        # Keep Playwright's wait for labels populated asynchronously.
        locator.select_option(label=value)


def click_business_target(locator: Locator) -> None:
    """A real row click must avoid independent links and buttons in its cells."""
    cell = locator.evaluate("""target => {
        if (!target.matches('tr')) return null;
        const action = 'a,button,input,label,select,textarea,summary,[role="button"],'
            + '[role="link"],[contenteditable],[data-screen-target],[tabindex]';
        const cells = Array.from(target.cells);
        if (!cells.some(c => c.matches(action) || c.querySelector(action))) return null;
        return cells.findIndex(c => !c.matches(action) && !c.querySelector(action)
            && c.innerText.trim() && c.getClientRects().length
            && c.checkVisibility({opacityProperty:true,visibilityProperty:true}));
    }""")
    if cell == -1:
        raise Error(
            "This row contains only interactive controls. Target the intended "
            "record action explicitly or provide a selectable record cell."
        )
    if cell is not None:
        locator = locator.locator(":scope > :is(td,th)").nth(cell)
    locator.click()


def _record_click_hint(locator: Locator) -> str:
    """Diagnose an ambiguous ancestor lookup without returning DOM data."""
    try:
        duplicate = locator.evaluate_all("""nodes => {
            if (nodes.length !== 1) return false;
            const el = nodes[0];
            return el.getAttributeNames().some(name => {
                if (!/^data-[a-z][a-z0-9-]*-id$/.test(name)) return false;
                const parent = el.parentElement?.closest('[' + name + ']');
                return parent && parent.getAttribute(name) === el.getAttribute(name);
            });
        }""")
    except Error:
        return ""
    if duplicate is not True:
        return ""
    return (
        "Missing field. Button and ancestor share a record ID. closest() on "
        "that attribute matches the button. Start from parentElement.closest() "
        "before reading row fields. Keep IDs, selectors and guards."
    )


def verify_business_check(
    frame: Frame,
    check: dict,
    errors: list[Error],
    *,
    report: Callable[[int], None] | None = None,
) -> None:
    """Use native controls and check visible results without calling app internals."""
    submitted: set[str] = set()
    record: Locator | None = None
    record_list = ""
    for index, step in enumerate(check["steps"], 1):
        if report:
            report(index)
        selector = step["selector"]
        locator = frame.locator(f"css={selector}").filter(visible=True)
        value = step.get("value")
        if step["action"] != "item_text" or selector != record_list:
            record = None
        try:
            match step["action"]:
                case "click":
                    click_business_target(locator)
                case "fill":
                    locator.fill(value)
                    submitted.add(value)
                case "select":
                    select_option(locator, value)
                case "check":
                    locator.check()
                case "value":
                    expect(locator).to_have_value(value, timeout=2500)
                case "reload":
                    expect(locator.first).to_be_visible(timeout=2500)
                    with frame.expect_navigation(wait_until="domcontentloaded"):
                        frame.evaluate("() => location.reload()")
                    frame.wait_for_function(
                        "typeof window.prototypePreview?.navigate === 'function'"
                    )
                case "idle_seconds":
                    expect(locator).to_be_visible(timeout=2500)
                    frame.page.clock.fast_forward(int(value) * 1000)
                case "item_text":
                    # A submitted title identifies the new row. Subsequent fields
                    # must belong to that row even when other rows share a status.
                    if record is not None:
                        locator = record
                    match_item = locator.get_by_text(value, exact=True).filter(
                        visible=True
                    )
                    expect(match_item).to_have_count(1, timeout=2500)
                    if record is None and value in submitted:
                        rows = (
                            "li,tr,article,[role=row],[role=listitem],[data-record-id]"
                        )
                        candidates = locator.locator(rows)
                        anchor = frame.get_by_text(value, exact=True).filter(
                            visible=True
                        )
                        row = candidates.filter(has=anchor)
                        if row.count() == 1:
                            record = row
                            record_list = selector
                    submitted.clear()
                case "text":
                    if (
                        locator.count() == 1
                        and locator.evaluate("el => el.tagName") == "SELECT"
                    ):
                        # A closed select's textContent concatenates every option.
                        # Check availability without changing the user's selection.
                        option = locator.get_by_role(
                            "option", name=value, exact=True
                        ).and_(locator.locator("option:enabled:not([hidden])"))
                        expect(option).to_have_count(1, timeout=2500)
                    else:
                        expect(locator).to_have_text(value, timeout=2500)
                case "count":
                    expect(locator).to_have_count(int(value), timeout=2500)
                case "visible":
                    # Presence can match repeated fields in a list. Actions,
                    # value assertions and exact counts still use the full locator.
                    expect(locator.first).to_be_visible(timeout=2500)
                case _:
                    raise Error("Unsupported browser action.")
            if errors:
                raise Error(script_failure(errors))
        except (Error, AssertionError) as error:
            detail = script_failure(errors) if errors else str(error).partition("\n")[0]
            if (
                errors
                and step["action"] == "click"
                and detail.startswith("A missing element caused")
            ):
                detail = _record_click_hint(locator) or detail
            if not errors and step["action"] == "value" and value == "":
                detail = (
                    "Expected an empty control. Clear prior drafts on identity changes."
                )
            if not errors and step["action"] == "item_text":
                detail = (
                    f"Expected exactly one visible item with text {value!r}. "
                    f"Matches: {match_item.count()}. "
                )
                if locator.count() == 1:
                    observed = " ".join(locator.inner_text().split())[:95]
                    detail += f"Visible list text: {observed!r}."
                else:
                    detail += f"Visible containers: {locator.count()}."
            if not errors and step["action"] == "text" and locator.count() == 1:
                if locator.evaluate("el => el.tagName") == "SELECT":
                    available = locator.locator(
                        "option:enabled:not([hidden])"
                    ).all_text_contents()
                    detail = (
                        f"Expected enabled option {value!r}. "
                        f"Available: {available[:8]!r}."
                    )
                else:
                    observed = locator.inner_text()[:100]
                    detail = f"Expected exact text {value!r}. Observed {observed!r}."
                    steps = check["steps"]
                    if (
                        1 < index <= len(steps) - 2
                        and steps[index - 2]["action"] == "click"
                        and steps[index - 2] == steps[index]
                        and steps[index + 1]["action"] == "text"
                        and steps[index + 1]["selector"] == selector
                        and steps[index + 1]["value"] == observed
                    ):
                        detail += " Check the starting state for this repeated action."
                    # A guard may explain an unchanged field in a separate banner.
                    # Never use page-provided messages as assertion evidence.
                    try:
                        alert = (
                            frame.locator(
                                '[role="alert"],[aria-live="assertive"],[data-tone="danger"]'
                            )
                            .filter(visible=True)
                            .evaluate_all(
                                """nodes => nodes.length === 1
                              ? nodes[0].innerText.trim().slice(0, 96) : ''"""
                            )
                        )
                    except Error:
                        alert = ""
                    if isinstance(alert, str) and alert and alert != observed:
                        detail += f" Untrusted alert: {' '.join(alert.split())[:96]!r}."
            if isinstance(error, PlaywrightTimeout):
                screen = frame.locator("[data-screen-id]:visible").first
                active = (
                    screen.get_attribute("data-screen-id") if screen.count() else None
                )
                if active and re.fullmatch(r"SCR-[0-9]{3,}", active):
                    detail = f"On {active}. {detail}"
                if index > 1:
                    previous = check["steps"][index - 2]
                    detail += f" After {previous['action']} at {previous['selector']}."
            raise Error(
                f"{check['title']}, step {index} ({step['action']} at {selector}): "
                f"{detail[:200]}"
            ) from None


def run_browser_check(
    page: Page,
    html: str,
    check: dict,
    errors: list[Error],
    *,
    report: Callable[[int], None] | None = None,
    views: dict | None = None,
    status_screens: tuple[str, ...] = (),
) -> list[str]:
    """Keep the simulated clock local to its check, including page initialization."""
    timed = any(step["action"] == "idle_seconds" for step in check["steps"])
    target = page
    if timed:
        target = page.context.browser.new_page(
            viewport=page.viewport_size, offline=True, reduced_motion="reduce"
        )
    try:
        if timed:
            target.set_default_timeout(2500)
            target.on("pageerror", lambda error: errors.append(error))
            target.clock.install()
        frame = preview_frame(target, html)
        verify_business_check(frame, check, errors, report=report)
        final = check["steps"][-1]
        outcome = (
            final["selector"]
            if final["action"] in {"visible", "item_text", "text", "value"}
            else None
        )
        return viewport_issues(
            target, frame, views, outcome=outcome, status_screens=status_screens
        ) + translation_issues(frame)
    finally:
        if timed:
            target.close()


def verify_primary_tour(frame: Frame, primary: dict, errors: list[Error]) -> None:
    """Replay the demo independently and require the real journey's final result."""
    result = frame.evaluate("""async () => {
        const steps = window.prototypeTour?.journeys?.[0]?.steps;
        if (!Array.isArray(steps) || !steps.length) return 'Missing primary tour.';
        for (const [i, step] of steps.entries()) {
            let timer;
            try {
                await Promise.race([step.run?.(), new Promise((_, reject) => {
                    timer = setTimeout(reject, 2500);
                })]);
                const target = step.target && document.querySelector(step.target);
                if (!target || !target.checkVisibility())
                    return 'Target is not visible after step ' + (i + 1);
            } catch {
                return 'Cannot run step ' + (i + 1);
            } finally { clearTimeout(timer); }
        }
        return '';
    }""")
    if result:
        raise Error(result)
    verify_business_check(
        frame, {"title": primary["title"], "steps": [primary["steps"][-1]]}, errors
    )


def _role_words(value: str) -> set[str]:
    """Normalize role names for matching planned actors to demo accounts."""
    return set(
        re.findall(r"[a-z0-9]+", value.lower().replace("administrator", "admin"))
    )


def _select_demo_role(screen: Locator, actor: str) -> bool:
    """Select the planned role before using a shared credential-fill button."""
    expected = _role_words(actor)
    matches = []
    for menu in screen.locator("select:visible:enabled").all():
        options = menu.evaluate(
            """el => Array.from(el.options, (o, i) => [i, o.label, o.value,
               !o.matches(':disabled') && !o.closest('[hidden]')])"""
        )
        for index, label, value, enabled in options:
            if not enabled:
                continue
            names = [_role_words(label), _role_words(value)]
            score = max(
                (len(words) for words in names if words and words <= expected),
                default=0,
            )
            if score:
                matches.append((score, menu, index))
    if not matches:
        return False
    best = max(score for score, _, _ in matches)
    selected = [(menu, index) for score, menu, index in matches if score == best]
    if len(selected) != 1:
        raise TransitionSetupError("The planned role matches multiple demo options.")
    menu, index = selected[0]
    menu.select_option(index=index)
    return True


def _choose_account(menu: Locator, actor: str) -> None:
    """Keep a matching demo default or select the unique account for the actor."""
    expected = _role_words(actor)
    options = menu.evaluate(
        """el => Array.from(el.options, (o, i) => [i, o.label, o.value, o.selected,
           !o.matches(':disabled') && !o.closest('[hidden]')])"""
    )
    matches = []
    for index, label, value, selected, enabled in options:
        if not enabled or not value:
            continue
        if expected <= (_role_words(label) | _role_words(value)):
            if selected:
                return
            matches.append(index)
    if len(matches) != 1:
        raise TransitionSetupError("No unique demo account matches the planned role.")
    menu.select_option(index=matches[0])


def demo_account(frame: Frame, entry: str, actor: str) -> None:
    """Use a visible sample account, preferring the planned actor's role."""
    buttons = frame.locator(f'[data-screen-id="{entry}"] button[data-demo-account]')
    visible = [button for button in buttons.all() if button.is_visible()]
    if not visible:
        return

    expected = _role_words(actor)
    if expected and len(visible) == 1:
        screen = frame.locator(f'[data-screen-id="{entry}"]')
        accounts = screen.locator(
            'select:is([data-demo-account],[name="account" i],[id="account" i],'
            '[name="account_id" i],[id="account_id" i],[name="account-select" i],'
            '[id="account-select" i],[name="demo-account" i],'
            '[id="demo-account" i]):visible:enabled'
        )
        if (
            accounts.count() == 1
            and not screen.locator('input[type="password"]').count()
        ):
            # A passwordless demo button can reset the selected user to its default.
            visible[0].click()
            _choose_account(accounts.first, actor)
            return
        if (
            not _select_demo_role(screen, actor)
            and screen.locator(
                "select[data-demo-account]:visible,"
                'select[id*="demo" i]:visible,select[name*="demo" i]:visible'
            ).count()
        ):
            raise TransitionSetupError(
                "No available demo account matches the planned role."
            )
    if expected and len(visible) > 1:

        def score(button: Locator) -> tuple[int, bool, bool]:
            """Prefer an explicit role over equally matching button text."""
            declared = button.get_attribute("data-demo-role")
            role = _role_words(declared or button.inner_text())
            # A role may also have restricted variants. Only an exact account
            # name can break a tie between matching roles.
            account = _role_words(button.get_attribute("data-demo-account") or "")
            return (
                len(expected & role),
                bool(declared) and role == expected,
                account == expected,
            )

        ranked = sorted(
            ((score(b), b) for b in visible), key=lambda row: row[0], reverse=True
        )
        best, button = ranked[0]
        if not best[0] or best == ranked[1][0]:
            raise TransitionSetupError(
                "No unique demo account matches the planned role. Mark the intended "
                "button with data-demo-role equal to the journey actor. For multiple "
                "buttons with the same role, use the actor name as exactly one "
                "data-demo-account value and update its matching selectors."
            )
        button.click()
        return
    visible[0].click()


def route_options(
    journeys: list,
    origin: str,
    target: str,
    *,
    shared: bool = False,
    screen_roles: dict[str, list[str]] | None = None,
) -> list:
    """Prefer a planned path that explicitly exercises this edge."""
    ranked = []
    common = None
    explicit_local = False
    if screen_roles is not None:
        common = {role.strip().casefold() for role in screen_roles.get(origin, [])} & {
            role.strip().casefold() for role in screen_roles.get(target, [])
        }
        # A local action with an explicit journey must be exercised by one
        # of its own actors. Never replace a denied action with a stronger role.
        explicit_local = not shared and any(
            (origin, target) in pairwise(screens) for _, screens in journeys
        )
    for actor, screens in journeys:
        if common is not None and actor.strip().casefold() not in common:
            continue
        # A role-specific section can be reachable from several screens even
        # when the role's own journey only visits it from the dashboard.
        if (
            (shared or (common is not None and not explicit_local))
            and target in screens
            and origin not in screens
        ):
            ranked.append((1, 1, actor, [origin]))
            continue
        if origin not in screens:
            continue
        # A return visit may be the only one that exercises this edge. Keep
        # the actor's real prefix, including any setup for that second visit.
        edge = next(
            (i for i, pair in enumerate(pairwise(screens)) if pair == (origin, target)),
            None,
        )
        if explicit_local and edge is None:
            continue
        index = screens.index(origin) if edge is None else edge
        prefix = screens[: index + 1]
        # The target can precede the origin in the only authorized role's
        # journey. Try that role before filling the bounded list with others.
        priority = 0 if edge is not None else 1 if shared and target in screens else 2
        ranked.append((priority, len(prefix), actor, prefix))
    options = []
    for _, _, actor, prefix in sorted(ranked):
        if (actor, prefix) not in options:
            options.append((actor, prefix))
        if len(options) == 3:
            break
    if common is not None:
        return options
    return options or [("", [origin])]


def verify_transition(
    page: Page,
    html: str,
    origin: str,
    target: str,
    *,
    sign_in: list[str] | None = None,
    actor: str = "",
    path: list[str] | None = None,
    shared_transitions: list[list[str]] | None = None,
) -> Frame:
    """Exercise a user control after establishing its sign-in and record context."""
    try:
        frame = preview_frame(page, html)
        open_journey_screen(
            frame, origin, sign_in, actor, path or [origin], shared_transitions
        )
    except TransitionSetupError:
        raise
    except Error as error:
        raise TransitionSetupError(
            "Could not reach the originating screen with the planned demo role "
            "and prior actions."
        ) from error
    click_transition(
        frame, origin, target, shared=[origin, target] in (shared_transitions or [])
    )
    return frame


def open_journey_screen(
    frame: Frame,
    screen_id: str,
    sign_in: list[str] | None,
    actor: str,
    path: list[str],
    shared_transitions: list[list[str]] | None = None,
) -> Locator:
    """Establish the planned role and record context before opening a screen."""
    if sign_in and screen_id != sign_in[0]:
        entry, landing = sign_in
        if len(path) > 1 and path[0] == entry:
            landing = path[1]
        demo_account(frame, entry, actor)
        click_transition(frame, entry, landing, sign_in=True)
        if path[:2] == [entry, landing]:
            path = path[1:]
    screen = frame.locator(f'[data-screen-id="{screen_id}"]')
    # Sign-in can already land on the requested screen. Navigating there again
    # can consume the very refresh acknowledgement the next click must prove.
    if screen.is_visible():
        return screen
    frame.evaluate("(id) => window.prototypePreview.navigate(id)", screen_id)
    if not screen.is_visible() and len(path) > 1:
        if not frame.locator(f'[data-screen-id="{path[0]}"]').is_visible():
            frame.evaluate("(id) => window.prototypePreview.navigate(id)", path[0])
        for source, destination in pairwise(path):
            click_transition(
                frame,
                source,
                destination,
                setup=True,
                shared=[source, destination] in (shared_transitions or []),
            )
    screen.wait_for(state="visible")
    return screen


# A shared confirmation banner can live outside every screen. Ignore unrelated
# changes in the application shell and announcements that are hidden or cleared.
_VISIBLE_ANNOUNCEMENTS = """() => [...document.querySelectorAll(
    '[role="status"],[role="alert"],[aria-live="polite"],[aria-live="assertive"]'
  )].filter(el => !el.closest('[data-screen-id]') &&
    el.checkVisibility({opacityProperty: true, visibilityProperty: true}))
  .map(el => el.innerText.trim()).filter(Boolean)"""


def click_transition(
    frame: Frame,
    origin: str,
    target: str,
    *,
    allow_form_submit: bool = True,
    setup: bool = False,
    sign_in: bool = False,
    shared: bool = False,
) -> None:
    """Use a visible control and confirm both sides of the navigation."""
    screen = frame.locator(f'[data-screen-id="{origin}"]')
    if not screen.is_visible():
        raise Error("The originating screen could not open with the available setup.")
    container = frame.locator("nav[data-primary-nav]:visible") if shared else screen
    controls = container.locator(
        f'button[data-screen-target="{target}"]:not([data-demo-account]),'
        f'a[href="#"][data-screen-target="{target}"]'
    )
    if sign_in:
        form_submit = screen.locator(
            'form:has(input[type="password"]) button[type="submit"]'
        )
        if form_submit.count():
            controls = form_submit
    try:
        controls.first.wait_for(state="attached", timeout=1500)
    except Error:
        raise Error("No matching button or link was rendered.") from None
    candidates = controls.all()
    if setup and len(candidates) > 1:
        # An empty creation form may offer Save and Back to the same list.
        # Prefer ordinary navigation for setup only. Exercise the actual
        # transition and every scripted submit in their original order.
        submits = controls.evaluate_all(
            "els => els.map(el => Boolean(el.form && el.type === 'submit'))"
        )
        if len(submits) == len(candidates):
            order = sorted(range(len(candidates)), key=submits.__getitem__)
            candidates = [candidates[i] for i in order]
    if not allow_form_submit:
        # The next page may be onboarding or task creation. Do not expect
        # its submit button to work without the required domain inputs.
        candidates = [
            control
            for control in candidates
            if not control.evaluate("(el) => Boolean(el.form && el.type === 'submit')")
        ]
        if not candidates:
            return
    control = next(
        (item for item in candidates if item.is_visible() and item.is_enabled()),
        None,
    )
    if control is None:
        raise Error("No usable action is rendered.")
    if origin == target:
        before = screen.inner_text()
        announcements = frame.evaluate(_VISIBLE_ANNOUNCEMENTS)
        if shared:
            # Sign-in can leave the heading focused. A current-page link must
            # actually return focus to the page when the user activates it.
            control.focus()
    try:
        control.click(timeout=1500)
    except Error:
        raise Error("The action is visible but could not be clicked.") from None
    destination = frame.locator(f'[data-screen-id="{target}"]')
    try:
        destination.wait_for(state="visible")
    except Error:
        raise Error("The action did not open its destination.") from None
    if origin != target:
        try:
            screen.wait_for(state="hidden")
        except Error:
            raise Error("The previous screen stayed open after navigation.") from None
    else:
        try:
            frame.wait_for_function(
                f"""([id, before, previous, shared]) => {{
                  const screen = [...document.querySelectorAll('[data-screen-id]')]
                    .find(el => el.dataset.screenId === id);
                  if (!screen?.checkVisibility()) return false;
                  if (screen.innerText !== before || ({_VISIBLE_ANNOUNCEMENTS})()
                      .some(text => !previous.includes(text))) return true;
                  if (!shared) return false;
                  const heading = screen.querySelector(
                    ':is(h1,h2,[role=heading]):focus'
                  );
                  const current = 'nav[data-primary-nav] [aria-current="page"]';
                  return heading?.checkVisibility({{
                    opacityProperty: true, visibilityProperty: true
                  }}) && [...document.querySelectorAll(current)]
                      .some(link => link.dataset.screenTarget === id);
                }}""",
                arg=[origin, before, announcements, shared],
                timeout=1500,
            )
        except Error:
            raise Error(
                "The action stayed on the same screen without visible feedback."
            ) from None


def verify_phone_menu(page: Page, frame: Frame) -> None:
    """Exercise a collapsible primary menu when the phone layout provides one."""
    page.set_viewport_size({"width": 390, "height": 850})
    action = "open the menu"
    try:
        for toggle in frame.locator("[aria-controls][aria-expanded]:visible").all():
            if not toggle.evaluate("""button => {
                const id = button.getAttribute('aria-controls');
                const panel = document.getElementById(id);
                return panel?.matches('nav[data-primary-nav]') ||
                    !!panel?.querySelector('nav[data-primary-nav]');
            }"""):
                continue
            if toggle.get_attribute("aria-expanded") == "false":
                toggle.click()
            action = "close the menu on Escape and set aria-expanded=false"
            page.keyboard.press("Escape")
            expect(toggle).to_have_attribute("aria-expanded", "false", timeout=900)
            action = "reopen the menu after Escape"
            toggle.click()
            links = frame.locator(
                "nav[data-primary-nav] [data-screen-target]:visible:enabled, "
                "nav[data-primary-nav] a[data-screen-target]:visible"
            )
            current = frame.locator("[data-screen-id]:visible").first
            active = current.get_attribute("data-screen-id")
            for link in links.all():
                target = link.get_attribute("data-screen-target") or ""
                if target == active:
                    continue
                label = (
                    target if re.fullmatch(r"SCR-\d+", target) else "another section"
                )
                action = f"make the menu link to {label} clickable"
                link.click()
                action = (
                    f"close menu and set aria-expanded=false after selecting {label}"
                )
                expect(toggle).to_have_attribute("aria-expanded", "false", timeout=900)
                # A translated drawer can retain a layout box off-screen.
                expect(link).not_to_be_in_viewport(timeout=900)
                break
            return
    except (AssertionError, Error) as error:
        # Report the obstruction without copying page text from the call log.
        if "intercepts pointer events" in str(error):
            match = re.search(
                r"<([a-z][a-z0-9-]*)\b[^\n]* intercepts pointer events", str(error)
            )
            blocker = f"<{match[1]}>" if match else "An overlapping element"
            action += (
                f". {blocker} intercepts pointer events. Fix the phone layout, "
                "stacking order and menu offset so the control is unobstructed."
            )
        raise TransitionSetupError(f"Phone layout at 390px: {action}") from error
    finally:
        page.set_viewport_size({"width": 1440, "height": 850})


def verify_entry(
    page: Page,
    html: str,
    transitions: list[list[str]],
    actor: str = "",
    shared_transitions: list[list[str]] | None = None,
) -> None:
    """Use the sample account and follow its actual first clicks in order."""
    frame = preview_frame(page, html)
    entry, landing = transitions[0]
    origin = frame.locator(f'[data-screen-id="{entry}"]')
    origin.wait_for(state="visible")
    demo_account(frame, entry, actor)
    if not origin.is_visible():
        raise TransitionSetupError(
            f"The sample account button left {entry} before Sign In. The sample "
            "button must fill the email and password fields and keep the form "
            "visible. Use type=button and handle authentication on form submit."
        )
    check_password_feedback(frame, origin, entry, landing)
    for index, (origin_id, target_id) in enumerate(transitions):
        try:
            click_transition(
                frame,
                origin_id,
                target_id,
                allow_form_submit=index == 0,
                sign_in=index == 0,
                shared=index > 0
                and [origin_id, target_id] in (shared_transitions or []),
            )
        except Error as error:
            detail = str(error).partition("\n")[0]
            raise TransitionSetupError(
                f"Sign-in journey action {origin_id} to {target_id} failed: {detail}"
            ) from error
    verify_phone_menu(page, frame)


def check_password_feedback(
    frame: Frame, screen: Locator, entry: str, landing: str
) -> None:
    """Check the real password field before submitting the sample account."""
    password = screen.locator('input[type="password"]:visible').first
    if not password.count():
        return
    sample = password.input_value()
    if not sample:
        raise TransitionSetupError(
            "The sample account did not fill the password field."
        )
    submit = screen.locator(
        f'button[data-screen-target="{landing}"]:not([data-demo-account]):visible:enabled'
    ).first
    if not submit.count():
        raise TransitionSetupError(
            f"Sign In has no usable control for {entry} to {landing}."
        )
    incorrect = "invalid-preview-password"
    password.fill(incorrect + "!" if sample == incorrect else incorrect)
    before = screen.inner_text()
    submit.click(timeout=1500)
    if not screen.is_visible():
        raise TransitionSetupError(
            "The manual sign-in form accepted an incorrect demo password. Compare "
            "both the email and password before opening a signed-in screen."
        )
    try:
        frame.wait_for_function(
            """([id, before]) => [...document.querySelectorAll('[data-screen-id]')]
              .find(el => el.dataset.screenId === id)?.innerText !== before""",
            arg=[entry, before],
            timeout=1500,
        )
    except Error as error:
        raise TransitionSetupError(
            "An incorrect demo password must show feedback on the sign-in form."
        ) from error
    password.fill(sample)


def inspect(
    page: Page,
    html: str,
    screens: list[str],
    protected: list[str],
    sign_in: list[str] | None,
    journeys: list,
) -> dict[
    str, tuple[list[tuple[bool, bool]], list[tuple[bool, list[bool] | None] | None]]
]:
    """Check controls, navigation and draft retention in the sandboxed preview."""
    snapshots = {}

    def enter(screen_id: str) -> tuple[Frame, Locator]:
        """Replay a fresh user journey so prior actions cannot alter the next check."""
        for actor, path in route_options(journeys, screen_id, ""):
            frame = preview_frame(page, html)
            try:
                return frame, open_journey_screen(
                    frame, screen_id, sign_in, actor, path
                )
            except Error:
                continue
        raise Error(
            f"Could not open protected screen {screen_id} in its planned journey."
        )

    def probe_draft(
        frame: Frame,
        screen: Locator,
        transition: Locator,
        screen_id: str,
        target: str | None,
    ) -> tuple[bool, list[bool] | None]:
        """Report whether draft input survives a round trip between screens."""
        fields = screen.locator("input:not([type]),input[type=text],textarea").all()
        drafts = []
        for field in fields:
            if field.is_visible() and field.is_editable() and not field.input_value():
                sample = "A"
                try:
                    field.fill(sample, timeout=500)
                except Error:
                    continue
                if field.input_value() == sample:
                    drafts.append((field, sample))
        transition.click(timeout=1500)
        destination = frame.locator(f'[data-screen-id="{target}"]')
        if not destination.is_visible():
            return False, None
        if not drafts:
            return True, None
        back = destination.locator(f'[data-screen-target="{screen_id}"]').first
        if not back.count() or not back.is_visible() or not back.is_enabled():
            return True, None
        back.click(timeout=1500)
        if not screen.is_visible():
            return True, None
        preserved = [field.input_value() == value for field, value in drafts]
        for field, retained in zip(
            (field for field, _ in drafts), preserved, strict=True
        ):
            if retained and field.is_visible() and field.is_editable():
                field.fill("", timeout=500)
        return True, preserved

    for screen_id in (item for item in screens if item in protected):
        _, screen = enter(screen_id)
        # Capture user-operable controls. Geometry is allowed to change with layout.
        controls = screen.locator(CONTROLS)
        states = [
            (control.is_visible(), control.is_enabled()) for control in controls.all()
        ]
        transitions = []
        for index in range(screen.locator("[data-screen-target]").count()):
            frame, screen = enter(screen_id)
            button = screen.locator("[data-screen-target]").nth(index)
            if not button.is_visible() or not button.is_enabled():
                transitions.append(None)
                continue
            target = button.get_attribute("data-screen-target")
            transitions.append(probe_draft(frame, screen, button, screen_id, target))
        snapshots[screen_id] = (states, transitions)
    return snapshots


def launch_browser(chromium: BrowserType) -> Browser:
    """Retry a signaled Chromium startup crash once before creating a page."""
    try:
        return chromium.launch()
    except Error as error:
        if isinstance(error, PlaywrightTimeout) or (
            "<process did exit: exitCode=null, signal=SIGSEGV>" not in str(error)
        ):
            raise
    return chromium.launch()


def progress(payload: dict, event: str, index: int = 0, step: int = 0) -> None:
    """Flush bounded numeric progress even if Docker is stopped before completion."""
    if token := payload.get("progress_token"):
        print(token, event, index, step, flush=True)


def main() -> int:
    """Compare control behavior across both revisions at phone and desktop widths."""
    payload = json.load(sys.stdin)
    with sync_playwright() as driver, launch_browser(driver.chromium) as browser:
        if "transitions" in payload:
            with browser.new_context(
                viewport={"width": 1440, "height": 850},
                offline=True,
                reduced_motion="reduce",
            ) as context:
                page = context.new_page()
                page.set_default_timeout(2500)
                if payload.get("current") and (
                    failure := check_inline_syntax(page, payload["current"])
                ):
                    print(failure)
                    return 2
                errors = []
                page.on("pageerror", lambda error: errors.append(error))
                broken = []
                views = {}
                signals = {}
                status_screens = tuple(payload.get("status_screens", ()))
                inspected = {}
                findings = []
                entry = payload.get("entry_transitions") or []
                journeys = payload.get("journeys") or []
                if entry and not payload.get("business_only"):
                    progress(payload, "entry")
                    try:
                        verify_entry(
                            page,
                            payload["current"],
                            entry,
                            journeys[0][0] if journeys else "",
                            payload.get("shared_transitions"),
                        )
                        if errors:
                            raise Error("Preview raised a script error.")
                    except TransitionSetupError as error:
                        if errors:
                            print(script_failure(errors))
                            return 2
                        # Keep the failed entry gate. Each later journey starts
                        # with a fresh sandbox and may expose a separate defect.
                        findings.append(str(error))
                    except Error:
                        print(
                            script_failure(errors)
                            if errors
                            else "The sample sign-in journey did not reach its next "
                            "screens. Provide working sample credentials and route "
                            "sign-in and the next action to visible destinations."
                        )
                        return 2
                for index, (origin, target) in enumerate(payload["transitions"]):
                    if index in payload.get("skip_routes", []):
                        continue
                    progress(payload, "route", index)
                    setup_reason = "No planned actor has access to both screens."
                    action_reason = None
                    for actor, path in route_options(
                        journeys,
                        origin,
                        target,
                        shared=[origin, target]
                        in payload.get("shared_transitions", []),
                        screen_roles=payload.get("screen_roles"),
                    ):
                        errors.clear()
                        try:
                            frame = verify_transition(
                                page,
                                payload["current"],
                                origin,
                                target,
                                sign_in=entry[0] if entry else None,
                                actor=actor,
                                path=path,
                                shared_transitions=payload.get("shared_transitions"),
                            )
                            if target not in inspected:
                                layout = viewport_issues(
                                    page,
                                    frame,
                                    views,
                                    signals=signals,
                                    status_screens=status_screens,
                                )
                                findings.extend(
                                    f"{target}: {issue}" for issue in layout
                                )
                                inspected[target] = layout
                            if errors:
                                raise Error(script_failure(errors))
                            if not inspected[target]:
                                progress(payload, "route_ok", index)
                            break
                        except TransitionSetupError as error:
                            setup_reason = setup_reason or (
                                script_failure(errors) if errors else str(error)
                            )
                        except Error as error:
                            action_reason = action_reason or (
                                script_failure(errors)
                                if errors
                                else str(error).partition("\n")[0][:130]
                            )
                    else:
                        broken.append(
                            f"{origin} to {target} — {action_reason or setup_reason}"
                        )
                if broken:
                    findings.append(
                        "Check the failed actions in their actual demo role and record "
                        "context. Provide usable controls, matching sample data, and "
                        "visible results. " + "; ".join(broken)
                    )
                if payload.get("current") and not payload.get("business_only"):
                    progress(payload, "layout")
                    errors.clear()
                    try:
                        frame = preview_frame(page, payload["current"])
                        findings.extend(
                            viewport_issues(
                                page,
                                frame,
                                views,
                                signals=signals,
                                status_screens=status_screens,
                            )
                        )
                        findings.extend(translation_issues(frame))
                    except Error:
                        print(
                            script_failure(errors)
                            if errors
                            else "Preview entry did not load."
                        )
                        return 2
                    if errors:
                        findings.append(script_failure(errors))
                checks = payload.get("checks", [])
                offset = payload.get("check_offset", 0)
                for index, check in enumerate(checks):
                    if index in payload.get("skip_checks", []):
                        continue
                    errors.clear()
                    try:
                        layout = run_browser_check(
                            page,
                            payload["current"],
                            check,
                            errors,
                            views=None if payload.get("business_only") else views,
                            status_screens=status_screens,
                            report=lambda step, i=index: progress(
                                payload, "check", i, step
                            ),
                        )
                        findings.extend(layout)
                        if errors:
                            raise Error(script_failure(errors))
                        if not layout:
                            progress(payload, "check_ok", index)
                    except Error as error:
                        findings.append(
                            f"Business interaction failed. Check {offset + index + 1}: "
                            + str(error).partition("\n")[0][:400]
                        )
                # Older applications may include a separate scripted walkthrough.
                if (
                    checks
                    and not payload.get("business_only")
                    and not offset
                    and journeys
                    and "prototypeTour" in payload["current"]
                ):
                    progress(payload, "tour")
                    errors.clear()
                    try:
                        frame = preview_frame(page, payload["current"])
                        verify_primary_tour(frame, checks[0], errors)
                    except Error as error:
                        findings.append(
                            "Guided walkthrough failed. Finish the first tour on "
                            "the primary outcome. "
                            + str(error).partition("\n")[0][:300]
                        )
                if findings:
                    print("\n".join(dict.fromkeys(findings)))
                    return 2
                if signals:
                    views["_layout"] = signals
                if views:
                    print(json.dumps(views))
            return 0
        for width in (390, 1440):
            snapshots = []
            for key in ("previous", "current"):
                with browser.new_context(
                    viewport={"width": width, "height": 850},
                    offline=True,
                    reduced_motion="reduce",
                ) as context:
                    page = context.new_page()
                    page.set_default_timeout(2500)
                    errors = []
                    page.on(
                        "pageerror", lambda error, errors=errors: errors.append(error)
                    )
                    try:
                        snapshots.append(
                            inspect(
                                page,
                                payload[key],
                                payload["screens"],
                                payload["protected"],
                                payload.get("sign_in"),
                                payload.get("journeys", []),
                            )
                        )
                        if errors:
                            raise Error(script_failure(errors))
                    except Error as error:
                        detail = str(error).partition("\n")[0][:200]
                        print(f"{key.title()} preview failed at {width}px. {detail}")
                        return 3 if key == "previous" else 2
            for screen_id, expected in snapshots[0].items():
                if snapshots[1][screen_id] != expected:
                    print(
                        f"Controls, navigation or draft state changed on {screen_id} "
                        f"at {width}px."
                    )
                    return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
