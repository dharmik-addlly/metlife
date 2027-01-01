"""Check the generated application's minimum development contract without importing it.

The trusted container runs these standard-library checks before executing application
code. They enforce setup and basic maintainability, not complete lint or type analysis.
"""

import ast
import io
import sys
import tokenize
from pathlib import Path


def check_project(root: Path) -> list[str]:
    """Return actionable setup, dependency and Python standards violations."""
    errors = []
    manifest = root / "requirements.txt"
    if not manifest.is_file():
        errors.append("requirements.txt: include the comment-only stdlib manifest")
    elif any(
        line.strip() and not line.lstrip().startswith("#")
        for line in manifest.read_text().splitlines()
    ):
        errors.append(
            "requirements.txt: third-party dependencies/options are unsupported"
        )
    readme = (root / "README.md").read_text() if (root / "README.md").is_file() else ""
    errors.extend(
        f"README.md: document {command}"
        for command in (
            "python -m venv .venv",
            ".venv/bin/python -m pip install --no-index -r requirements.txt",
            ".venv/bin/python -m unittest discover -s tests -v",
            ".venv/bin/python app.py",
            "AIAE_DATA_DIR",
        )
        if command not in readme
    )
    files = sorted(root.rglob("*.py"))
    local_modules = {p.relative_to(root).parts[0].removesuffix(".py") for p in files}
    for file in files:
        relative = file.relative_to(root)
        source = file.read_text()
        prefix = f"{relative}:"
        try:
            tree = ast.parse(source, filename=str(relative))
        except SyntaxError as error:
            errors.append(f"{prefix}{error.lineno}: {error.msg}")
            continue
        literal_rows = {
            row
            for token in tokenize.generate_tokens(io.StringIO(source).readline)
            if token.type == tokenize.STRING
            for row in range(token.start[0] + 1, token.end[0])
        }
        for number, line in enumerate(source.splitlines(), 1):
            if number in literal_rows:
                continue
            if line != line.rstrip() or "\t" in line[: len(line) - len(line.lstrip())]:
                errors.append(
                    f"{prefix}{number}: remove trailing whitespace/indentation tabs"
                )
        production = "tests" not in relative.parts and not file.name.startswith("test_")
        if production and not ast.get_docstring(tree):
            errors.append(f"{prefix} add a module docstring")
        for node in ast.walk(tree):
            location = f"{prefix}{getattr(node, 'lineno', 1)}:"
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = (
                    [alias.name.split(".")[0] for alias in node.names]
                    if isinstance(node, ast.Import)
                    else [node.module.split(".")[0]]
                    if node.module and not node.level
                    else []
                )
                if any(
                    name not in sys.stdlib_module_names | local_modules
                    for name in names
                ):
                    errors.append(
                        f"{location} import requires an unsupported dependency"
                    )
                if any(alias.name == "*" for alias in node.names):
                    errors.append(f"{location} use explicit imports")
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                errors.append(f"{location} catch specific exceptions")
            if production and isinstance(
                node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                if not ast.get_docstring(node):
                    errors.append(f"{location} {node.name} needs a docstring")
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    arguments = [
                        *node.args.posonlyargs,
                        *node.args.args,
                        *node.args.kwonlyargs,
                    ]
                    arguments += [
                        arg for arg in (node.args.vararg, node.args.kwarg) if arg
                    ]
                    if node.returns is None or any(
                        arg.annotation is None and arg.arg not in {"self", "cls"}
                        for arg in arguments
                    ):
                        errors.append(
                            f"{location} {node.name} needs parameter/return annotations"
                        )
    if not any(root.glob("tests/test_*.py")):
        errors.append(
            "tests/: include executable developer tests under tests/test_*.py"
        )
    return errors
