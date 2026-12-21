"""Run browser behavior checks inside the disposable preview worker. Read

prototype revisions from stdin and return diagnostic outcomes through stdout.
"""

import json
import re
import sys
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
                    f"column {column + 1}." + edge
                )
    finally:
        session.detach()
    return None


def script_failure(errors: list[Error]) -> str:
    """Report known script failures without returning raw page data or stacks."""
    messages = [str(error).strip() for error in errors]
    diagnostics = []
    for message in messages:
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
        '<iframe sandbox="allow-scripts allow-forms" '
        'style="border:0;width:100vw;height:100vh"></iframe>'
    )
    page.locator("iframe").evaluate("(frame, html) => frame.srcdoc = html", html)
    frame = page.locator("iframe").element_handle().content_frame()
    assert frame is not None
    frame.wait_for_function("typeof window.prototypePreview?.navigate === 'function'")
    return frame


def verify_business_check(frame: Frame, check: dict) -> None:
    """Use native controls and check visible results without calling app internals."""
    for index, step in enumerate(check["steps"], 1):
        selector = step["selector"]
        locator = frame.locator(f"css={selector}").filter(visible=True)
        value = step.get("value")
        try:
            match step["action"]:
                case "click":
                    locator.click()
                case "fill":
                    locator.fill(value)
                case "select":
                    locator.select_option(label=value)
                case "check":
                    locator.check()
                case "text":
                    expect(locator).to_have_text(value, timeout=2500)
                case "count":
                    expect(locator).to_have_count(int(value), timeout=2500)
                case "visible":
                    expect(locator).to_be_visible(timeout=2500)
        except (Error, AssertionError) as error:
            detail = str(error).partition("\n")[0][:180]
            raise Error(
                f"{check['title']}, step {index} ({step['action']} at {selector}): "
                f"{detail}"
            ) from None


def demo_account(frame: Frame, entry: str, actor: str) -> None:
    """Use a visible sample account, preferring the planned actor's role."""
    buttons = frame.locator(f'[data-screen-id="{entry}"] button[data-demo-account]')
    visible = [button for button in buttons.all() if button.is_visible()]
    if not visible:
        return

    def words(value: str) -> set[str]:
        """Normalize visible role labels for matching a sample account."""
        return set(
            re.findall(r"[a-z]+", value.lower().replace("administrator", "admin"))
        )

    expected = words(actor)
    if expected:
        visible.sort(
            key=lambda button: len(
                expected
                & words(button.get_attribute("data-demo-role") or button.inner_text())
            ),
            reverse=True,
        )
    visible[0].click()


def route_options(journeys: list, origin: str, target: str) -> list:
    """Prefer a planned path that explicitly exercises this edge."""
    ranked = []
    for actor, screens in journeys:
        if origin not in screens:
            continue
        index = screens.index(origin)
        prefix = screens[: index + 1]
        planned = screens[index + 1 : index + 2] == [target]
        ranked.append((not planned, len(prefix), actor, prefix))
    return [(actor, prefix) for _, _, actor, prefix in sorted(ranked)[:3]] or [
        ("", [origin])
    ]


def verify_transition(
    page: Page,
    html: str,
    origin: str,
    target: str,
    *,
    sign_in: list[str] | None = None,
    actor: str = "",
    path: list[str] | None = None,
) -> None:
    """Exercise a user control after establishing its sign-in and record context."""
    try:
        frame = preview_frame(page, html)
        open_journey_screen(frame, origin, sign_in, actor, path or [origin])
    except Error as error:
        raise TransitionSetupError(
            "Could not reach the originating screen with the planned demo role "
            "and prior actions."
        ) from error
    click_transition(frame, origin, target)


def open_journey_screen(
    frame: Frame, screen_id: str, sign_in: list[str] | None, actor: str, path: list[str]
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
    frame.evaluate("(id) => window.prototypePreview.navigate(id)", screen_id)
    screen = frame.locator(f'[data-screen-id="{screen_id}"]')
    if not screen.is_visible() and len(path) > 1:
        frame.evaluate("(id) => window.prototypePreview.navigate(id)", path[0])
        for source, destination in pairwise(path):
            click_transition(frame, source, destination)
    screen.wait_for(state="visible")
    return screen


def click_transition(
    frame: Frame,
    origin: str,
    target: str,
    *,
    allow_form_submit: bool = True,
    sign_in: bool = False,
) -> None:
    """Use a visible control and confirm both sides of the navigation."""
    screen = frame.locator(f'[data-screen-id="{origin}"]')
    if not screen.is_visible():
        raise Error("The originating screen could not open with the available setup.")
    controls = screen.locator(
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
    before = screen.inner_text() if origin == target else None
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
                """([id, before]) => [...document.querySelectorAll('[data-screen-id]')]
                  .find(el => el.dataset.screenId === id)?.innerText !== before""",
                arg=[origin, before],
                timeout=1500,
            )
        except Error:
            raise Error(
                "The action stayed on the same screen without visible feedback."
            ) from None


def verify_entry(
    page: Page, html: str, transitions: list[list[str]], actor: str = ""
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
            )
        except Error as error:
            detail = str(error).partition("\n")[0]
            raise TransitionSetupError(
                f"Sign-in journey action {origin_id} to {target_id} failed: {detail}"
            ) from error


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
                entry = payload.get("entry_transitions") or []
                journeys = payload.get("journeys") or []
                if entry:
                    try:
                        verify_entry(
                            page,
                            payload["current"],
                            entry,
                            journeys[0][0] if journeys else "",
                        )
                        if errors:
                            raise Error("Preview raised a script error.")
                    except TransitionSetupError as error:
                        print(script_failure(errors) if errors else str(error))
                        return 2
                    except Error:
                        print(
                            script_failure(errors)
                            if errors
                            else "The sample sign-in journey did not reach its next "
                            "screens. Provide working sample credentials and route "
                            "sign-in and the next action to visible destinations."
                        )
                        return 2
                for origin, target in payload["transitions"]:
                    setup_reason = None
                    action_reason = None
                    for actor, path in route_options(journeys, origin, target):
                        errors.clear()
                        try:
                            verify_transition(
                                page,
                                payload["current"],
                                origin,
                                target,
                                sign_in=entry[0] if entry else None,
                                actor=actor,
                                path=path,
                            )
                            if errors:
                                raise Error(script_failure(errors))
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
                    print(
                        "Check the failed actions in their actual demo role and record "
                        "context. Provide usable controls, matching sample data, and "
                        "visible results. " + "; ".join(broken)
                    )
                    return 2
                for check in payload.get("checks", []):
                    errors.clear()
                    try:
                        frame = preview_frame(page, payload["current"])
                        verify_business_check(frame, check)
                        if errors:
                            raise Error(script_failure(errors))
                    except Error as error:
                        print("Business interaction failed. " + str(error))
                        return 2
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
