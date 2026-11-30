"""Run a generated prototype in a real isolated Chromium browser.

Execute this script inside the provisioned aiae-python-browser image. It verifies
rendering and navigation calls. Guarded screens require separate journey tests.
"""

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def smoke(path: Path, screenshots: Path | None = None) -> dict:
    """Check every declared view at desktop and mobile sizes and collect JS errors."""
    report: dict = {"document": path.name, "screens": [], "errors": []}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for width, height in ((1440, 900), (390, 844)):
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on(
                    "pageerror",
                    lambda error, size=width: report["errors"].append(
                        f"{size}px JavaScript: {error}"
                    ),
                )
                page.on(
                    "console",
                    lambda message, size=width: report["errors"].append(
                        f"{size}px console: {message.text}"
                    )
                    if message.type == "error"
                    else None,
                )
                page.goto(path.resolve().as_uri(), wait_until="load")
                screen_ids = page.locator("[data-screen-id]").evaluate_all(
                    "elements => elements.map(element => element.dataset.screenId)"
                )
                if not screen_ids:
                    if "No user interface required" in page.locator(
                        "h1"
                    ).all_text_contents():
                        report["screens"].append(
                            {"viewport_width": width, "status": "no_ui"}
                        )
                        if screenshots is not None:
                            screenshots.mkdir(parents=True, exist_ok=True)
                            image = screenshots / f"prototype-{width}px.png"
                            page.screenshot(path=image, full_page=True)
                            report.setdefault("screenshots", []).append(image.name)
                        page.close()
                        continue
                    report["errors"].append(f"{width}px: no declared screens")
                has_navigation = page.evaluate(
                    "typeof window.prototypePreview?.navigate === 'function'"
                )
                if not has_navigation:
                    report["errors"].append(f"{width}px: navigation API unavailable")
                else:
                    for index, screen_id in enumerate(screen_ids):
                        page.evaluate(
                            "id => window.prototypePreview.navigate(id)", screen_id
                        )
                        actual = page.evaluate(
                            "window.prototypePreview.currentScreen?.()"
                        )
                        visible = page.locator('[data-screen-id]:visible').first
                        bounds = visible.bounding_box()
                        if index == 0 and screenshots is not None:
                            page.locator('[data-screen-id]:visible').first.wait_for()
                            screenshots.mkdir(parents=True, exist_ok=True)
                            image = screenshots / f"prototype-{width}px.png"
                            page.screenshot(path=image, full_page=True)
                            report.setdefault("screenshots", []).append(image.name)
                        report["screens"].append(
                            {
                                "viewport_width": width,
                                "screen_id": screen_id,
                                "visible_screen": actual,
                                "status": "reached"
                                if actual == screen_id
                                else "guarded_or_unreachable",
                                "visible_bounds": bounds,
                                "horizontal_overflow_px": page.evaluate(
                                    "Math.max(0, document.documentElement.scrollWidth "
                                    "- innerWidth)"
                                ),
                            }
                        )
                        if actual not in screen_ids:
                            report["errors"].append(
                                f"{width}px: {screen_id} has no visible screen"
                            )
                        elif actual == screen_id and (
                            bounds is None
                            or bounds["width"] < min(250, width - 20)
                            or bounds["height"] < 100
                        ):
                            report["errors"].append(
                                f"{width}px: {screen_id} has an empty layout"
                            )
                        elif actual == screen_id and report["screens"][-1][
                            "horizontal_overflow_px"
                        ] > 4:
                            report["errors"].append(
                                f"{width}px: {screen_id} has horizontal overflow"
                            )
                page.close()
        finally:
            browser.close()
    report["passed"] = not report["errors"]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    result = smoke(args.document, args.screenshots)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
