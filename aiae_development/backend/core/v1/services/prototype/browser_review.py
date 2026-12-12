"""Compare unchanged prototype behavior across revisions in an isolated browser

and report mismatches in navigation, controls, or draft handling.
"""

import json
import logging
import tempfile
from pathlib import Path
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.build.container_process import run_container
from core.v1.services.build.image_provisioning import image_identity
from core.v1.services.prototype.preview import application_document
from core.v1.services.prototype.validation import invalid
from utils.v1.errors import ConflictError

logger = logging.getLogger(__name__)


async def verify_shared_revision(
    previous: str,
    current: str,
    screens: list[str],
    protected: set[str],
    *,
    sign_in: tuple[str, str] | None = None,
    journeys: list[tuple[str, list[str]]] | None = None,
) -> None:
    """Compare shared prototype behavior in the isolated browser profile."""
    payload = {
        "previous": application_document(previous, "", {}),
        "current": application_document(current, "", {}),
        "screens": screens,
        "protected": sorted(protected),
        "sign_in": sign_in,
        "journeys": journeys or [],
    }
    code, message = await _run_probe(payload)
    if code == 2:
        invalid(message.strip()[:500])
    if code == 3:
        raise ConflictError(
            "The previous prototype did not open in its planned demo context. "
            + message.strip()[:300]
        )


async def verify_rendered_navigation(
    html: str,
    transitions: list[tuple[str, str]],
    *,
    entry_transitions: list[tuple[str, str]] | None = None,
    journeys: list[tuple[str, list[str]]] | None = None,
) -> None:
    """Check rendered links and sign-in journeys in the contained preview."""
    try:
        code, detail = await _run_probe(
            {
                "current": application_document(html, "", {}),
                "transitions": transitions,
                "entry_transitions": entry_transitions or [],
                "journeys": journeys or [],
            }
        )
    except ConflictError:
        if entry_transitions:
            raise
        routes = ", ".join(f"{origin} to {target}" for origin, target in transitions)
        invalid(
            "Could not run the isolated browser check for script-rendered navigation. "
            f"Use native controls in the initial HTML for these transitions: {routes}. "
            "Keep the existing data and action handlers."
        )
    if code == 2:
        invalid(detail.strip()[:1000])
    if code != 0:
        raise ConflictError("The rendered navigation check did not complete.")


async def _run_probe(payload: dict) -> tuple[int, str]:
    """Run browser checks without exposing host files, credentials or network."""
    name = "aiae-preview-" + uuid4().hex
    image = await image_identity(BuildConfig(), "aiae-python-browser:build")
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
        Path(__file__).with_name("browser_probe.py").read_text(),
    ]
    try:
        with tempfile.TemporaryFile() as data:
            data.write(json.dumps(payload).encode())
            data.seek(0)
            code, timeout, message = await run_container(command, name, 90, stdin=data)
    except OSError as error:
        raise ConflictError("The prototype browser worker is unavailable.") from error
    if timeout or code not in {0, 2, 3}:
        logger.warning(
            "Prototype browser failure: exit_code=%s timeout=%s output=%r",
            code,
            timeout,
            message[-800:],
        )
        raise ConflictError(
            "The prototype browser check could not finish. Retry the revision."
        )
    return code, message
