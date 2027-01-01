"""Compare unchanged prototype behavior across revisions in an isolated browser

and report mismatches in navigation, controls, or draft handling.
"""

import asyncio
import base64
import hashlib
import json
import logging
import re
import tempfile
from contextlib import suppress
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.build.container_process import (
    run_container,
    sanitized_output_tail,
)
from core.v1.services.build.image_provisioning import image_identity
from core.v1.services.prototype.preview import (
    application_document,
    reload_fixture_document,
    uses_reload,
)
from core.v1.services.prototype.validation import invalid
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import ConflictError, DomainError

logger = logging.getLogger(__name__)
_PROBE = Path(__file__).with_name("browser_probe.py")


def browser_probe_sha256() -> str:
    """Identify the browser checks responsible for a saved rejection."""
    return hashlib.sha256(_PROBE.read_bytes()).hexdigest()


async def prepare_prototype_browser() -> str:
    """Resolve the isolated browser image before drafting a required sign-in flow."""
    return await image_identity(BuildConfig(), "aiae-python-browser:build")


def _checked_document(html: str, checks: list[dict]) -> str:
    """Run the same opted-in fixture host used by the product preview."""
    document = application_document(html, "", {})
    return reload_fixture_document(document) if uses_reload(checks) else document


async def verify_shared_revision(
    previous: str,
    current: str,
    screens: list[str],
    protected: set[str],
    *,
    sign_in: tuple[str, str] | None = None,
    checks: list[dict] | None = None,
    journeys: list[tuple[str, list[str]]] | None = None,
    browser_image: str | None = None,
    storage: ArtifactStorage | None = None,
    cache_scope: str = "",
) -> None:
    """Compare shared prototype behavior in the isolated browser profile."""
    payload = {
        "previous": _checked_document(previous, checks or []),
        "current": _checked_document(current, checks or []),
        "screens": screens,
        "protected": sorted(protected),
        "sign_in": sign_in,
        "journeys": journeys or [],
    }
    code, message = await _run_probe(
        payload, browser_image=browser_image, storage=storage, cache_scope=cache_scope
    )
    if code == 2:
        invalid(message.strip()[:500], browser_check=True)
    if code == 3:
        raise ConflictError(
            "The previous prototype did not open in its planned demo context. "
            + message.strip()[:300]
        )


async def precheck_failed_journeys(
    html: str,
    checks: list[dict],
    finding: str,
    browser_image: str,
) -> None:
    """Test only identified failures first. A pass never replaces the full suite."""
    failures = {
        int(n) - 1
        for n in re.findall(
            r"^Business interaction failed\. Check (\d+):", finding, re.M
        )
    }
    if (
        not failures
        or len(failures) >= len(checks)
        or not failures <= set(range(len(checks)))
    ):
        return
    # A failed navigation or layout check can depend on any screen.
    if any(
        not line.startswith("Business interaction failed. Check ")
        for line in finding.splitlines()
    ):
        return
    # For a bounded suite the normal two batches already cover the failure.
    # Avoid a third Chromium startup and replaying the same action on success.
    if len(checks) >= 4 and sum(len(c.get("steps", ())) for c in checks) <= 64:
        return
    # A repaired control can participate in multiple approved journeys.
    # Replay their real controls as well before paying for a full verification.
    affected_cases = {key for i in failures for key in checks[i].get("test_ids", ())}
    affected_screens = {
        key for i in failures for key in checks[i].get("screen_ids", ())
    }
    affected_controls = {
        step["selector"]
        for i in failures
        for step in checks[i].get("steps", ())
        if step.get("action") in {"click", "fill", "check", "select"}
        and step.get("selector")
    }
    for i, check in enumerate(checks):
        if (
            affected_cases.intersection(check.get("test_ids", ()))
            or affected_screens.intersection(check.get("screen_ids", ()))
            or any(
                step.get("selector") in affected_controls
                for step in check.get("steps", ())
            )
        ):
            failures.add(i)
    if len(failures) == len(checks):
        return  # The following complete suite already covers every dependency.
    payload = {
        "current": _checked_document(html, checks or []),
        "transitions": [],
        "checks": checks,
        "skip_checks": sorted(set(range(len(checks))) - failures),
        "business_only": True,
    }
    code, detail = await _run_batch(payload, browser_image, None, "")
    if code == 2:
        invalid(detail.strip()[:8000], browser_check=True)
    if code != 0:
        raise ConflictError("The affected browser checks did not complete.")


async def verify_rendered_navigation(
    html: str,
    transitions: list[tuple[str, str]],
    *,
    entry_transitions: list[tuple[str, str]] | None = None,
    journeys: list[tuple[str, list[str]]] | None = None,
    browser_image: str | None = None,
    checks: list[dict] | None = None,
    shared_transitions: list[tuple[str, str]] | None = None,
    screen_roles: dict[str, list[str]] | None = None,
    status_screens: list[str] | None = None,
    storage: ArtifactStorage | None = None,
    cache_scope: str = "",
) -> tuple[AISource, ...]:
    """Check navigation and visible outcomes in the contained preview."""
    code, detail = await _run_probe(
        {
            "current": _checked_document(html, checks or []),
            "transitions": transitions,
            "entry_transitions": entry_transitions or [],
            "journeys": journeys or [],
            "checks": checks or [],
            "shared_transitions": shared_transitions or [],
            **({"screen_roles": screen_roles} if screen_roles is not None else {}),
            **({"status_screens": status_screens} if status_screens else {}),
        },
        browser_image=browser_image,
        storage=storage,
        cache_scope=cache_scope,
    )
    if code == 2:
        invalid(detail.strip()[:8000], browser_check=True)
    if code != 0:
        raise ConflictError("The rendered navigation check did not complete.")
    return _review_images(detail)


def _review_images(detail: str) -> tuple[AISource, ...]:
    """Accept bounded JPEG frames and allowlisted layout hints, never DOM text."""
    if not detail or len(detail) > 340_000:
        return ()
    try:
        views = json.loads(detail)
    except ValueError:
        return ()
    if not isinstance(views, dict):
        return ()
    hints = views.pop("_layout", None)
    if len(views) > 3:
        return ()
    images = []
    for name, encoded in views.items():
        if not re.fullmatch(r"SCR-[0-9]{3,8}-(1440|390)", name):
            continue
        if not isinstance(encoded, str) or len(encoded) > 112_000:
            continue
        try:
            image = base64.b64decode(encoded, validate=True)
        except ValueError:
            continue
        if not image.startswith(b"\xff\xd8\xff") or not image.endswith(b"\xff\xd9"):
            continue
        images.append(
            AISource(
                uuid5(NAMESPACE_URL, name + hashlib.sha256(image).hexdigest()),
                f"{name}.jpg",
                "prototype_viewport",
                "image/jpeg",
                image,
                cacheable=False,
            )
        )
    if isinstance(hints, dict):
        allowed = {
            "field_name",
            "hidden_nav",
            "small_target",
            "offscreen_nav",
            "primary_below_fold",
            "text_contrast",
        }
        grouped: dict[str, list[str]] = {}
        measurements = {}
        for key, codes in hints.items():
            if not re.fullmatch(
                r"SCR-[0-9]{3,8}-(1440|390|320)", key
            ) or not isinstance(codes, list):
                continue
            for code in codes:
                if isinstance(code, str) and code in allowed:
                    screens = grouped.setdefault(code, [])
                    if key not in screens and len(screens) < 8:
                        screens.append(key)
            if key in grouped.get("primary_below_fold", ()):
                for item in codes:
                    if isinstance(item, dict) and _valid_primary_bounds(item):
                        measurements[key] = item
                        break
        if grouped:
            summary = json.dumps(
                {
                    **grouped,
                    **({"primary_bounds": measurements} if measurements else {}),
                },
                sort_keys=True,
                separators=(",", ":"),
            )
            images.append(layout_source(summary))
    return tuple(images)


def _valid_primary_bounds(item: dict) -> bool:
    """Keep only geometry from the browser's fixed-height viewport."""
    base = {"primary_tag", "top_px", "viewport_px"}
    metrics = {"metrics_top_px", "metrics_bottom_px"}
    if item.keys() not in (base, base | metrics):
        return False
    return (
        item["primary_tag"] in ("BUTTON", "A", "INPUT", "DIV", "SECTION", "FORM")
        and all(
            type(value) is int and -100_000 <= value <= 100_000
            for field, value in item.items()
            if field != "primary_tag"
        )
        and item["viewport_px"] == 850
        and item["top_px"] >= item["viewport_px"]
        and item.get("metrics_top_px", 0) <= item.get("metrics_bottom_px", 0)
    )


def layout_source(summary: str) -> AISource:
    """Identify the same compact browser observations across a repair retry."""
    return AISource(
        uuid5(NAMESPACE_URL, "prototype-layout:" + summary),
        "layout-hints.json",
        "prototype_layout",
        "application/json",
        summary,
        cacheable=False,
    )


def _browser_batches(payload: dict) -> tuple[dict, ...]:
    """Use at most two browsers, balancing independent checks against route setup."""
    routes = payload.get("transitions", [])
    checks = payload.get("checks", [])
    if len(checks) < 2:
        return (payload,)
    steps = [len(c.get("steps", [])) for c in checks]
    total = sum(steps)
    if len(routes) < 6 and (len(checks) < 4 or total < 24):
        return (payload,)
    # A route needs a fresh preview, role setup and navigation. The first
    # browser also inspects layouts. Keep its primary check for the tour,
    # and keep both batches contiguous for diagnostics and saved receipts.
    route_steps = 3 * len(routes)
    if len(checks) >= 9 and total >= 60:
        target = (route_steps + total) / 3
        first = min(
            range(1, len(checks) - 1),
            key=lambda n: abs(route_steps + 3 * sum(steps[:n]) - target),
        )
        second = min(
            range(first + 1, len(checks)),
            key=lambda n: abs(sum(steps[first:n]) - sum(steps[n:])),
        )
        return (
            {**payload, "checks": checks[:first]},
            {
                **payload,
                "transitions": [],
                "checks": checks[first:second],
                "check_offset": first,
                "business_only": True,
            },
            {
                **payload,
                "transitions": [],
                "checks": checks[second:],
                "check_offset": second,
                "business_only": True,
            },
        )
    split = min(
        range(1, len(checks)),
        key=lambda n: abs(route_steps + 2 * sum(steps[:n]) - total),
    )
    return (
        {**payload, "checks": checks[:split]},
        {
            **payload,
            "transitions": [],
            "checks": checks[split:],
            "check_offset": split,
            "business_only": True,
        },
    )


async def _run_probe(
    payload: dict,
    *,
    browser_image: str | None = None,
    storage: ArtifactStorage | None = None,
    cache_scope: str = "",
) -> tuple[int, str]:
    """Run browser checks without exposing host files, credentials or network."""
    image = browser_image or await prepare_prototype_browser()
    batches = _browser_batches(payload)
    if len(batches) == 1:
        return await _run_batch(payload, image, storage, cache_scope)
    results = await asyncio.gather(
        *(_run_batch(batch, image, storage, cache_scope) for batch in batches),
        return_exceptions=True,
    )
    for result in results:
        if isinstance(result, BaseException):
            raise result
    # Both suites compile the same inline scripts before running their checks.
    failures = dict.fromkeys(
        line for code, msg in results if code for line in msg.splitlines() if line
    )
    if failures:
        return max(code for code, _ in results), "\n".join(failures)
    return results[0]


def _budget(payload: dict) -> int:
    """Allow startup, route setup and assertion waits, with a hard per-suite cap."""
    if "transitions" not in payload:
        return 90
    steps = sum(len(c.get("steps", ())) for c in payload["checks"])
    routes = len(payload["transitions"])
    return min(180, max(45, 30 + routes * 5 + steps))


def _read_progress(
    log: str, token: str, payload: dict, passed: set[int], routes: set[int]
) -> tuple[str, str]:
    """Separate host-generated progress from browser diagnostics."""
    detail = []
    last = "browser startup"
    for line in log.splitlines():
        if not line.startswith(token + " "):
            detail.append(line)
            continue
        parts = line.split()
        if len(parts) != 4 or not all(v.isdecimal() and len(v) <= 6 for v in parts[2:]):
            continue
        event, index, step = parts[1], int(parts[2]), int(parts[3])
        if event in ("route", "route_ok") and index < len(payload["transitions"]):
            if event == "route_ok":
                routes.add(index)
            last = " to ".join(payload["transitions"][index])
        elif event in ("check", "check_ok") and index < len(payload["checks"]):
            if event == "check_ok":
                passed.add(index)
            number = payload.get("check_offset", 0) + index + 1
            last = f"business check {number}" + (f", step {step}" if step else "")
        elif event in {"entry", "layout", "tour"}:
            last = event
    return "\n".join(detail), last


async def _run_batch(
    payload: dict, image: str, storage: ArtifactStorage | None, cache_scope: str
) -> tuple[int, str]:
    """Run pending checks in the isolated preview worker and save verified progress."""
    name = "aiae-preview-" + uuid4().hex
    command = [
        "docker",
        "run",
        "--interactive",
        "--rm",
        "--name",
        name,
        "--pull=never",
        "--network=none",
        "--read-only",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--memory=768m",
        "--cpus=1",
        "--pids-limit=128",
        "--tmpfs=/tmp:rw,size=128m",
        "--env=HOME=/tmp",
        "--entrypoint=python",
        image,
        "-I",
        "-c",
        _PROBE.read_text(),
    ]
    cache_key = receipt_key = None
    checks = payload.get("checks", [])
    routes = payload.get("transitions", [])
    passed: set[int] = set()
    verified: set[int] = set()
    ids = []
    if storage is not None and cache_scope and image.startswith("sha256:"):
        identity = json.dumps([cache_scope, command[:5] + command[6:]]).encode()

        def key(data: dict, suffix: str) -> str:
            """Bind a browser receipt to the worker, cache scope and probe inputs."""
            body = json.dumps(data, sort_keys=True).encode()
            digest = hashlib.sha256(identity + b"\0" + body).hexdigest()
            return f"prototype-browser/{digest}{suffix}.json"

        # A passed probe carries runtime evidence and images. Presentation-only
        # titles and traceability IDs can be reattached to identical executions.
        commands = [
            {
                k: value
                for k, value in check.items()
                if k not in {"title", "test_ids", "screen_ids", "design_reason"}
            }
            if check.get("steps")
            and all(
                step.get("action") and step.get("selector") for step in check["steps"]
            )
            else check
            for check in checks
        ]
        execution = {**payload, "checks": commands} if checks else payload
        cache_key = key(execution, "")
        with suppress(DomainError, OSError):
            receipt = await read_json(storage, cache_key, 350_000)
            if isinstance(receipt, dict) and receipt.get("passed") is True:
                return 0, receipt.get("views", "")
        if checks or routes:
            receipt_key = key({**payload, "checks": []}, ".checks")
            ids = [
                hashlib.sha256(json.dumps(command, sort_keys=True).encode()).hexdigest()
                for command in commands
            ]
            with suppress(DomainError, OSError):
                saved = await read_json(storage, receipt_key, 64 * 1024)
                if isinstance(saved, dict) and isinstance(saved.get("checks"), list):
                    passed = {
                        i for i, digest in enumerate(ids) if digest in saved["checks"]
                    }
                    if isinstance(saved.get("routes"), list):
                        verified = {
                            i
                            for i in saved["routes"]
                            if type(i) is int and 0 <= i < len(routes)
                        }

    token = uuid4().hex
    work = {**payload, "progress_token": token}
    if passed:
        work["skip_checks"] = sorted(passed)
    if verified:
        work["skip_routes"] = sorted(verified)
    budget = _budget(payload)
    try:
        with tempfile.TemporaryFile() as data:
            data.write(json.dumps(work).encode())
            data.seek(0)
            code, timeout, output = await run_container(
                command, name, budget, stdin=data
            )
    except OSError as error:
        raise ConflictError("The prototype browser worker is unavailable.") from error
    message, last = _read_progress(output, token, payload, passed, verified)
    if storage is not None and cache_key:
        with suppress(DomainError, OSError):
            writes = []
            if receipt_key and (passed or verified):
                writes.append(
                    save_json(
                        storage,
                        receipt_key,
                        {
                            "checks": [ids[i] for i in sorted(passed)],
                            "routes": sorted(verified),
                        },
                    )
                )
            if code == 0 and not timeout:
                writes.append(
                    save_json(storage, cache_key, {"passed": True, "views": message})
                )
            if writes:
                await asyncio.gather(*writes)
    if timeout or code not in {0, 2, 3}:
        tail = sanitized_output_tail(output, limit=800)
        logger.warning(
            "Prototype browser failure: exit_code=%s timeout=%s budget=%ss "
            "last=%s routes=%d/%d checks=%d/%d%s",
            code,
            timeout,
            budget,
            last,
            len(verified),
            len(routes),
            len(passed),
            len(checks),
            f" output_tail={tail!r}" if tail else "",
        )
        raise ConflictError(
            f"The prototype browser stopped at {last}. Retry the revision."
        )
    return code, message
