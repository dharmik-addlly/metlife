"""Prepare and run an approved repository check inside a disposable container.

Copy the read-only source mount to writable temporary space, execute the exact
operator command, and return bounded output plus its optional test report.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path


def _bounded(path: Path) -> tuple[str, bool]:
    """Read a short excerpt of a check output file and mark truncated output."""
    with path.open("rb") as source:
        size = path.stat().st_size
        if size <= 6000:
            data = source.read()
        else:
            data = source.read(2900) + b"\n[output cropped]\n"
            source.seek(-3000, os.SEEK_END)
            data += source.read()
    return data.decode(errors="replace"), size > 6000


def main() -> None:
    """Run one check in the sandbox and emit a single structured result line."""
    argv = json.loads(base64.b64decode(sys.argv[1], validate=True))
    project = Path("/work/project")
    if sys.argv[2:] == ["--snapshot"]:
        project.mkdir()
        with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as source:
            source.extractall(path=project, filter="data")
    else:
        shutil.copytree(
            "/project", project, symlinks=True, ignore=shutil.ignore_patterns(".git")
        )
    report = Path("/work/report.xml")
    argv = [part.replace("${REPORT}", str(report)) for part in argv]
    environment = os.environ | {
        "HOME": "/work",
        "CI": "true",
        "NO_COLOR": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": "/work",
    }
    stdout, stderr = Path("/work/stdout"), Path("/work/stderr")
    try:
        with stdout.open("wb") as out, stderr.open("wb") as err:
            result = subprocess.run(
                argv, cwd=project, env=environment, stdout=out, stderr=err, check=False
            )
        payload = {
            "exit_code": result.returncode,
            "stdout": _bounded(stdout),
            "stderr": _bounded(stderr),
            "report": base64.b64encode(report.open("rb").read(120001)).decode()
            if report.is_file()
            else None,
        }
    except OSError as error:
        payload = {
            "exit_code": None,
            "stdout": ["", False],
            "stderr": [str(error), False],
            "report": None,
        }
    print("AIAE_SANDBOX_RESULT=" + json.dumps(payload), flush=True)


if __name__ == "__main__":
    main()
