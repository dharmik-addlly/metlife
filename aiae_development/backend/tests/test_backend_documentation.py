"""Enforce documentation and typing for production backend callables."""

import ast
import unittest
from pathlib import Path

BACKEND = Path(__file__).parents[1]
SOURCE_DIRECTORIES = ("config", "core", "model", "utils", "scripts")
ROOT_MODULES = ("__init__.py", "fastapi_application.py")


def _production_modules() -> list[Path]:
    """Return every production Python module covered by this policy."""
    modules = [BACKEND / name for name in ROOT_MODULES]
    for directory in SOURCE_DIRECTORIES:
        modules.extend((BACKEND / directory).rglob("*.py"))
    return sorted(modules)


def _callable_arguments(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[ast.arg]:
    """Return positional, keyword-only and variadic arguments."""
    arguments = [
        *node.args.posonlyargs,
        *node.args.args,
        *node.args.kwonlyargs,
    ]
    if node.args.vararg:
        arguments.append(node.args.vararg)
    if node.args.kwarg:
        arguments.append(node.args.kwarg)
    return arguments


class BackendDocumentationTests(unittest.TestCase):
    """Protect production documentation and type-hint coverage."""

    def test_every_module_class_and_callable_has_a_clear_docstring(self) -> None:
        """Require useful documentation on every production definition."""
        violations: list[str] = []
        for path in _production_modules():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            definitions: list[tuple[str, ast.AST]] = [("module", tree)]
            definitions.extend(
                (f"{type(node).__name__} {node.name}", node)
                for node in ast.walk(tree)
                if isinstance(
                    node,
                    (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
                )
            )
            for label, node in definitions:
                docstring = ast.get_docstring(node) or ""
                minimum = 20 if label == "module" else 12
                if len(docstring) < minimum:
                    line = getattr(node, "lineno", 1)
                    relative = path.relative_to(BACKEND)
                    violations.append(f"{relative}:{line} {label}")
        self.assertEqual(
            [],
            violations,
            "Missing or unclear docstrings:\n" + "\n".join(violations),
        )

    def test_every_callable_has_complete_type_hints(self) -> None:
        """Require parameter and return annotations on production callables."""
        violations: list[str] = []
        for path in _production_modules():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                relative = path.relative_to(BACKEND)
                for argument in _callable_arguments(node):
                    if (
                        argument.arg not in {"self", "cls"}
                        and argument.annotation is None
                    ):
                        violations.append(
                            f"{relative}:{node.lineno} {node.name}({argument.arg})"
                        )
                if node.returns is None:
                    violations.append(f"{relative}:{node.lineno} {node.name} return")
        self.assertEqual(
            [],
            violations,
            "Missing type hints:\n" + "\n".join(violations),
        )


if __name__ == "__main__":
    unittest.main()
