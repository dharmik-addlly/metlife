"""Compare unchanged prototype behavior across revisions in an isolated browser

and report mismatches in navigation, controls, or draft handling.
"""

import json
import tempfile
from pathlib import Path
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.build.container_process import run_container
from core.v1.services.build.image_provisioning import image_identity
from core.v1.services.prototype.preview import application_document
from core.v1.services.prototype.validation import invalid
from utils.v1.errors import ConflictError


async def verify_shared_revision(
    previous: str, current: str, screens: list[str], protected: set[str]
) -> None:
    """Compare shared prototype behavior in the isolated browser profile."""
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
    payload = {
        "previous": application_document(previous, "", {}),
        "current": application_document(current, "", {}),
        "screens": screens,
        "protected": sorted(protected),
    }
    try:
        with tempfile.TemporaryFile() as data:
            data.write(json.dumps(payload).encode())
            data.seek(0)
            code, timeout, message = await run_container(command, name, 90, stdin=data)
    except OSError as error:
        raise ConflictError("The prototype browser worker is unavailable.") from error
    if not timeout and code == 2:
        invalid(message.strip()[:500])
    if code == 3 and not timeout:
        raise ConflictError(
            "The previous prototype could not open its planned screens. "
            "Request a prototype-wide revision to repair navigation."
        )
    if timeout or code:
        raise ConflictError(
            "The prototype browser check could not finish. Retry the revision."
        )
