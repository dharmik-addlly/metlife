"""Format generated source with provisioned tools while preserving behavior."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def format_request(payload, previous):
    """Use only exact matches from this isolated formatter's preceding result."""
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
        layout = {
            file["path"] for file in files if file["path"].endswith((".py", ".pyi"))
        }
        # Ruff resolves first-party imports from the complete Python path set.
        # Only skip files that exactly match the last normalized snapshot.
        unchanged = set()
        if (
            previous
            and previous["layout"] == layout
            and previous["protected"] == protected
        ):
            unchanged = {
                f["path"]
                for f in files
                if f["path"].endswith(".py")
                and "# noqa" not in f["content"]
                and previous["python"].get(f["path"]) == f["content"]
            }
        for file in files:
            if (
                file["path"] in protected
                or file["path"] in unchanged
                or not file["path"].endswith(".py")
            ):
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
        if (
            file["path"] in protected
            or file["path"] in unchanged
            or not file["path"].endswith(".py")
        ):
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
                "Python formatting failed for "
                + file["path"]
                + ": "
                + result.stderr[:1500]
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

    # Keep ESLint diagnostics for an unchanged frontend across Python edits.
    def web_inputs(rows):
        return [
            row
            for row in rows
            if not row["path"].endswith(".py") or row["path"].startswith("frontend/")
        ]

    if (
        previous
        and previous["protected"] == protected
        and previous["web"] == web_inputs(files)
    ):
        formatted = {"files": files, "lint_errors": previous["errors"]}
    else:
        result = subprocess.run(
            ["node", "/opt/aiae-fullstack/format_project.mjs"],
            input=json.dumps({"files": files, "protected_paths": list(protected)}),
            text=True,
            capture_output=True,
        )
        if result.returncode:
            raise RuntimeError("Frontend formatting failed: " + result.stderr[:1500])
        formatted = json.loads(result.stdout)

    rows = formatted["files"]
    state = {
        "layout": layout,
        "protected": protected,
        "web": web_inputs(rows),
        "errors": formatted["lint_errors"],
        "python": {
            row["path"]: row["content"] for row in rows if row["path"].endswith(".py")
        },
    }
    formatted["lint_errors"] = (lint_errors + formatted["lint_errors"])[:8]
    return formatted, state


if sys.argv[1:] == ["--worker"]:
    previous = None
    for line in sys.stdin:
        result, previous = format_request(json.loads(line), previous)
        print(json.dumps(result), flush=True)
else:
    result, _ = format_request(json.load(sys.stdin), None)
    print(json.dumps(result))
