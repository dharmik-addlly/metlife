"""Protect the backend package boundaries from accidental coupling."""

import ast
import unittest
from pathlib import Path

BACKEND = Path(__file__).parents[1]
PUBLIC_SERVICE_PACKAGES = {
    "build",
    "github",
    "lifecycle",
    "notifications",
    "auth",
    "code_change",
    "conversation",
    "source",
    "system",
    "workspace",
}
DOCUMENTED_SERVICE_PACKAGES = PUBLIC_SERVICE_PACKAGES | {
    "agents",
    "context",
    "data_design",
    "foundation",
    "requirements",
    "prototype",
    "planning",
    "delivery_stages",
    "telemetry",
}


def _python_files(relative: str) -> list[Path]:
    return sorted((BACKEND / relative).rglob("*.py"))


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def _assert_no_prefixes(
    case: unittest.TestCase,
    files: list[Path],
    forbidden: tuple[str, ...],
) -> None:
    violations = [
        f"{path.relative_to(BACKEND)} -> {module}"
        for path in files
        for module in _imports(path)
        if module.startswith(forbidden)
    ]
    case.assertEqual([], violations, "Forbidden imports:\n" + "\n".join(violations))


class ArchitectureBoundaryTests(unittest.TestCase):
    def test_api_layer_never_imports_database_models(self) -> None:
        _assert_no_prefixes(
            self,
            _python_files("core/v1/api"),
            ("model.database",),
        )

    def test_api_uses_public_domain_service_interfaces(self) -> None:
        violations: list[str] = []
        for path in _python_files("core/v1/api"):
            for module in _imports(path):
                parts = module.split(".")
                if len(parts) < 5 or parts[:3] != ["core", "v1", "services"]:
                    continue
                domain = parts[3]
                if domain in PUBLIC_SERVICE_PACKAGES and len(parts) > 4:
                    violations.append(f"{path.relative_to(BACKEND)} -> {module}")
        self.assertEqual(
            [],
            violations,
            "APIs must import these domains through their package interface:\n"
            + "\n".join(violations),
        )

    def test_api_and_database_model_packages_are_independent(self) -> None:
        _assert_no_prefixes(
            self,
            _python_files("model/api"),
            ("core.", "model.database"),
        )
        _assert_no_prefixes(
            self,
            _python_files("model/database"),
            ("core.", "model.api"),
        )

    def test_agent_dependencies_point_toward_runtime(self) -> None:
        _assert_no_prefixes(
            self,
            _python_files("core/v1/services/agents/runtime"),
            (
                "core.v1.services.agents.graph",
                "core.v1.services.agents.nodes",
                "core.v1.services.agents.workflow",
                "model.database",
            ),
        )
        _assert_no_prefixes(
            self,
            _python_files("core/v1/services/agents/nodes"),
            (
                "core.v1.services.agents.graph",
                "core.v1.services.agents.workflow",
            ),
        )
        _assert_no_prefixes(
            self,
            _python_files("core/v1/services/agents/graph"),
            ("core.v1.services.agents.workflow",),
        )

    def test_agent_node_names_do_not_repeat_their_package_role(self) -> None:
        repeated_names = [
            str(path.relative_to(BACKEND))
            for path in _python_files("core/v1/services/agents/nodes")
            if path.stem.endswith(("_agent", "_agents"))
        ]
        self.assertEqual([], repeated_names)

    def test_domain_service_packages_document_their_public_interface(self) -> None:
        services = BACKEND / "core/v1/services"
        packages = {
            path.name
            for path in services.iterdir()
            if path.is_dir() and path.name != "__pycache__"
        }
        loose_modules = [
            path.name for path in services.glob("*.py") if path.name != "__init__.py"
        ]
        self.assertEqual(DOCUMENTED_SERVICE_PACKAGES, packages)
        self.assertEqual([], loose_modules)
        for package in sorted(DOCUMENTED_SERVICE_PACKAGES):
            path = BACKEND / "core/v1/services" / package / "__init__.py"
            tree = ast.parse(path.read_text(encoding="utf-8"))
            with self.subTest(package=package):
                self.assertIsNotNone(ast.get_docstring(tree))
                self.assertTrue(
                    any(
                        isinstance(node, ast.Assign)
                        and any(
                            isinstance(target, ast.Name) and target.id == "__all__"
                            for target in node.targets
                        )
                        for node in tree.body
                    )
                )

    def test_every_service_module_explains_its_responsibility(self) -> None:
        for path in _python_files("core/v1/services"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            docstring = ast.get_docstring(tree, clean=False) or ""
            with self.subTest(module=path.relative_to(BACKEND)):
                self.assertGreaterEqual(len(docstring), 100)
                self.assertIn("\n\n", docstring)

    def test_context_services_do_not_call_other_services_private_methods(self) -> None:
        violations: list[str] = []
        for path in _python_files("core/v1/services/context"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            local_services = {
                node.name
                for node in tree.body
                if isinstance(node, ast.ClassDef) and node.name.endswith("Service")
            }
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.Attribute)
                    and node.attr.startswith("_")
                    and isinstance(node.value, ast.Name)
                    and node.value.id.endswith("Service")
                    and node.value.id not in local_services
                ):
                    continue
                violations.append(
                    f"{path.relative_to(BACKEND)}:{node.lineno} -> "
                    f"{node.value.id}.{node.attr}"
                )
        self.assertEqual(
            [], violations, "Private cross-service calls:\n" + "\n".join(violations)
        )


if __name__ == "__main__":
    unittest.main()
