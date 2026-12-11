"""Run browser behavior checks inside the disposable preview worker. Read

prototype revisions from stdin and return diagnostic outcomes through stdout.
"""

import json
import re
import sys
from itertools import pairwise

from playwright.sync_api import Error, Frame, Locator, Page, sync_playwright

CONTROLS = "button,input:not([type=hidden]),select,textarea,a[href],[role=button]"


class TransitionSetupError(Error):
    """The browser could not reach the action with its intended prerequisites."""


def script_failure(errors: list[Error]) -> str:
    """Report an actionable name error without returning page data or a stack."""
    for error in errors:
        match = re.fullmatch(
            r"(?:ReferenceError: )?([a-zA-Z_$][a-zA-Z0-9_$]{0,60}) is not defined",
            str(error).strip(),
        )
        if match:
            return f"The click handler references undefined JavaScript name {match[1]}."
    return "The preview raised a JavaScript error."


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


def demo_account(frame: Frame, entry: str, actor: str) -> None:
    """Use a visible sample account, preferring the planned actor's role."""
    buttons = frame.locator(f'[data-screen-id="{entry}"] button[data-demo-account]')
    visible = [button for button in buttons.all() if button.is_visible()]
    if not visible:
        return

    def words(value: str) -> set[str]:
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
        path = path or [origin]
        if sign_in and origin != sign_in[0]:
            entry, landing = sign_in
            demo_account(frame, entry, actor)
            click_transition(frame, entry, landing)
            if path[:2] == sign_in:
                path = path[1:]
        frame.evaluate("(id) => window.prototypePreview.navigate(id)", origin)
        screen = frame.locator(f'[data-screen-id="{origin}"]')
        # A record view can redirect until the user selects a row. Replay its
        # planned entry path so the click runs with the same state a user has.
        if not screen.is_visible() and len(path) > 1:
            frame.evaluate("(id) => window.prototypePreview.navigate(id)", path[0])
            for source, destination in pairwise(path):
                click_transition(frame, source, destination)
        if not screen.is_visible():
            raise Error("The record or screen was not available after setup.")
    except Error as error:
        raise TransitionSetupError(
            "Could not reach the originating screen with the planned demo role "
            "and prior actions."
        ) from error
    click_transition(frame, origin, target)


def click_transition(
    frame: Frame, origin: str, target: str, *, allow_form_submit: bool = True
) -> None:
    """Use a visible control and confirm both sides of the navigation."""
    screen = frame.locator(f'[data-screen-id="{origin}"]')
    if not screen.is_visible():
        raise Error("The originating screen could not open with the available setup.")
    controls = screen.locator(
        f'button[data-screen-target="{target}"],'
        f'a[href="#"][data-screen-target="{target}"]'
    )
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
    origin = frame.locator(f'[data-screen-id="{transitions[0][0]}"]')
    origin.wait_for(state="visible")
    demo_account(frame, transitions[0][0], actor)
    for index, (origin_id, target_id) in enumerate(transitions):
        click_transition(frame, origin_id, target_id, allow_form_submit=index == 0)


def inspect(
    page: Page, html: str, screens: list[str], protected: list[str]
) -> dict[
    str, tuple[list[tuple[bool, bool]], list[tuple[bool, list[bool] | None] | None]]
]:
    """Check controls, navigation and draft retention in the sandboxed preview."""
    frame = preview_frame(page, html)
    snapshots = {}

    def enter(screen_id: str) -> Locator:
        """Navigate to an exact screen and wait for it to become visible."""
        frame.evaluate("(id) => window.prototypePreview.navigate(id)", screen_id)
        screen = frame.locator(f'[data-screen-id="{screen_id}"]')
        screen.wait_for(state="visible")
        return screen

    def probe_draft(
        screen: Locator, transition: Locator, screen_id: str, target: str | None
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

    for screen_id in screens:
        screen = enter(screen_id)
        # Capture user-operable controls. Geometry is allowed to change with layout.
        controls = screen.locator(CONTROLS)
        states = [
            (control.is_visible(), control.is_enabled()) for control in controls.all()
        ]
        transitions = []
        for button in screen.locator("[data-screen-target]").all():
            enter(screen_id)
            if not button.is_visible() or not button.is_enabled():
                transitions.append(None)
                continue
            target = button.get_attribute("data-screen-target")
            if screen_id in protected:
                transitions.append(probe_draft(screen, button, screen_id, target))
            else:
                button.click(timeout=1500)
        if screen_id in protected:
            snapshots[screen_id] = (states, transitions)
    return snapshots


def main() -> int:
    """Compare control behavior across both revisions at phone and desktop widths."""
    payload = json.load(sys.stdin)
    with sync_playwright() as driver, driver.chromium.launch() as browser:
        if "transitions" in payload:
            with browser.new_context(
                viewport={"width": 1440, "height": 850},
                offline=True,
                reduced_motion="reduce",
            ) as context:
                page = context.new_page()
                page.set_default_timeout(2500)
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
                    except Error:
                        print(
                            "The sample sign-in journey did not reach its next "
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
                            )
                        )
                        if errors:
                            raise Error("Prototype navigation raised a script error.")
                    except Error:
                        print(f"Navigation failed in the {key} preview at {width}px.")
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
