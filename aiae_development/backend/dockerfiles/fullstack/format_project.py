"""Format generated source with provisioned tools while preserving behavior."""

import json
import subprocess
import sys

payload = json.load(sys.stdin)
protected = set(payload["protected_paths"])
files = payload["files"]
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
            '--config=lint.isort.known-first-party=["backend"]',
            "--stdin-filename",
            file["path"],
            "-",
        ],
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
result = subprocess.run(
    ["node", "/opt/aiae-fullstack/format_project.mjs"],
    input=json.dumps({"files": files, "protected_paths": list(protected)}),
    text=True,
    capture_output=True,
)
if result.returncode:
    raise RuntimeError("Frontend formatting failed: " + result.stderr[:1500])
print(result.stdout)
