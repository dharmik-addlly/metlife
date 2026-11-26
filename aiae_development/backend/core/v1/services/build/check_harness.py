"""Trusted container entry point for generated application checks.

The backend owns this harness. It compiles all Python files and runs frozen acceptance
tests plus generated developer tests, reporting the actual unittest result as JSON.
"""

import importlib.util
import json
import os
import runpy
import subprocess
import sys
import unittest
import venv
from collections.abc import Iterator
from pathlib import Path


def main() -> None:
    """Execute checks inside the disposable container, never in the API process."""
    if sys.version_info[:2] != (3, 14):
        raise RuntimeError("This Build runtime requires Python 3.14.")
    root = Path("/project")
    probe = sys.argv[1:2] == ["--negative-control"]
    wanted = sys.argv[2:] if probe else sys.argv[1:]
    errors = runpy.run_path("/development.py")["check_project"](root)
    if errors:
        print("Development standards failed:\n" + "\n".join(errors), flush=True)
        sys.exit(1)
    if sys.prefix == sys.base_prefix:
        print("Development standards passed; creating isolated venv", flush=True)
        venv.EnvBuilder(with_pip=True, symlinks=True).create("/tmp/venv")
        executable = "/tmp/venv/bin/python"
        subprocess.run(
            [
                executable,
                "-I",
                "-m",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                "--disable-pip-version-check",
                "--no-cache-dir",
                "-r",
                str(root / "requirements.txt"),
            ],
            check=True,
        )
        os.execv(executable, [executable, "-I", __file__, *sys.argv[1:]])
    print("Isolated venv and offline dependency setup passed", flush=True)
    print(f"Python {sys.version.split()[0]}; environment: {sys.prefix}", flush=True)
    os.makedirs("/tmp/data", exist_ok=True)
    sys.path.insert(0, str(root))
    for file in root.rglob("*.py"):
        compile(file.read_text(), str(file), "exec")

    def load(folder: Path, prefix: str) -> unittest.TestSuite:
        """Load test files with unique names to avoid module-cache collisions."""
        suite = unittest.TestSuite()
        for index, path in enumerate(sorted(folder.rglob("test_*.py"))):
            spec = importlib.util.spec_from_file_location(f"{prefix}_{index}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            loader = unittest.TestLoader()
            if wanted and prefix == "aiae_verification":
                loader.testNamePatterns = ["*." + name for name in wanted]
            suite.addTests(loader.loadTestsFromModule(module))
        return suite

    def names(suite: unittest.TestSuite) -> Iterator[str]:
        """List discoverable methods before running the protected suite."""
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                yield from names(item)
            else:
                yield item.id().rsplit(".", 1)[-1]

    suite = load(Path("/verification"), "aiae_verification")
    if not set(wanted).issubset(set(names(suite))):
        raise RuntimeError("Independent acceptance cases were not discovered.")
    suite.addTests(load(root, "aiae_developer"))
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    summary = {
        "tests_run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "failed_test_names": [
            test.id().rsplit(".", 1)[-1]
            for test, _ in result.failures
            if test.id().startswith("aiae_verification_")
        ],
    }
    print("\nAIAE_CHECK_RESULT=" + json.dumps(summary), flush=True)
    sys.exit(
        0 if result.wasSuccessful() and result.testsRun and not result.skipped else 1
    )


if __name__ == "__main__":
    main()
