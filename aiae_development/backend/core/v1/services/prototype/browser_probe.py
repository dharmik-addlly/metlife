"""Run browser behavior checks inside the disposable preview worker. Read

prototype revisions from stdin and return diagnostic outcomes through stdout.
"""

import json
import sys

from playwright.sync_api import Error, Locator, Page, sync_playwright

CONTROLS = "button,input:not([type=hidden]),select,textarea,a[href],[role=button]"


def inspect(
    page: Page, html: str, screens: list[str], protected: list[str]
) -> dict[
    str, tuple[list[tuple[bool, bool]], list[tuple[bool, list[bool] | None] | None]]
]:
    """Check controls, navigation and draft retention in the sandboxed preview."""
    page.set_content(
        '<iframe sandbox="allow-scripts allow-forms" '
        'style="border:0;width:100vw;height:100vh"></iframe>'
    )
    page.locator("iframe").evaluate("(frame, html) => frame.srcdoc = html", html)
    frame = page.frames[1]
    frame.wait_for_function("typeof window.prototypePreview?.navigate === 'function'")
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
