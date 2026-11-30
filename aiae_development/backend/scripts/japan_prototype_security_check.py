"""Exercise synthetic lead-name rendering in an isolated prototype browser."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("prototype", type=Path)
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        page = browser.new_page()
        page.goto(args.prototype.resolve().as_uri())
        page.locator('[data-screen-target="SCR-003"]').first.click()
        page.locator("#intake-source-id").fill("XSS-1")
        page.locator("#intake-name").fill('<img src=x onerror="window.__xss=1">')
        page.locator("#intake-email").fill("xss@example.test")
        page.locator("#intake-submit-btn").click()
        page.locator('[data-screen-target="SCR-002"]').first.click()
        result = {
            "case": "synthetic lead name stays text in dashboard",
            "xss_executed": page.evaluate("window.__xss===1"),
            "injected_markup_present": page.locator('img[src="x"]').count() > 0,
        }
        browser.close()
    result["passed"] = not (
        result["xss_executed"] or result["injected_markup_present"]
    )
    print(json.dumps(result))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
