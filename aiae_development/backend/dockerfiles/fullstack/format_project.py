"""Format generated source with provisioned tools while preserving behavior."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

payload = json.load(sys.stdin)
protected = set(payload["protected_paths"])
files = payload["files"]
lint_errors = []
# Native Ruff discovers local imports from the project root. Mirror its
# Python paths with empty files so formatting stdin makes the same decision.
with TemporaryDirectory() as directory:
    root = Path(directory)
    for file in files:
        path = Path(file["path"])
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Invalid project path")
        if path.suffix in {".py", ".pyi"}:
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).touch()
    for file in files:
        if file["path"] in protected or not file["path"].endswith(".py"):
            continue
        imports = subprocess.run(
            [
                "ruff",
                "check",
                "--fix",
                "--isolated",
                "--select=I,UP043",
                "--target-version=py314",
                "--stdin-filename",
                file["path"],
                "-",
            ],
            cwd=root,
            input=file["content"],
            text=True,
            capture_output=True,
        )
        if imports.returncode:
            raise RuntimeError(
                "Import formatting failed for "
                + file["path"]
                + ": "
                + imports.stderr[:1500]
            )
        file["content"] = imports.stdout

for file in files:
    if file["path"] in protected or not file["path"].endswith(".py"):
        continue
    result = subprocess.run(
        [
            "ruff",
            "format",
            "--isolated",
            "--line-length",
            "88",
            "--target-version",
            "py314",
            "--stdin-filename",
            file["path"],
            "-",
        ],
        input=file["content"],
        text=True,
        capture_output=True,
    )
    if result.returncode:
        raise RuntimeError(
            "Python formatting failed for " + file["path"] + ": " + result.stderr[:1500]
        )
    file["content"] = result.stdout
    if file["path"].startswith("backend/") and "# noqa" in file["content"]:
        # The native runner checks even suppressed errors. Preserve imports
        # with possible side effects and let the author decide how to fix them.
        check = subprocess.run(
            [
                "ruff",
                "check",
                "--isolated",
                "--no-cache",
                "--ignore-noqa",
                "--select=F401",
                "--target-version=py314",
                "--output-format=concise",
                "--stdin-filename",
                file["path"],
                "-",
            ],
            input=file["content"],
            text=True,
            capture_output=True,
        )
        if check.returncode == 1:
            lint_errors.extend(
                line for line in check.stdout.splitlines() if "F401" in line
            )
result = subprocess.run(
    ["node", "/opt/aiae-fullstack/format_project.mjs"],
    input=json.dumps({"files": files, "protected_paths": list(protected)}),
    text=True,
    capture_output=True,
)
if result.returncode:
    raise RuntimeError("Frontend formatting failed: " + result.stderr[:1500])
formatted = json.loads(result.stdout)
formatted["lint_errors"] = (lint_errors + formatted["lint_errors"])[:8]
print(json.dumps(formatted))
