"""Trusted container entry point for generated application checks.

The backend owns this harness. It compiles all Python files and runs frozen acceptance
tests plus generated developer tests, reporting the actual unittest result as JSON.
"""

import importlib.util
import json
import os
import re
import runpy
import subprocess
import sys
import unittest
import venv
from collections.abc import Iterator
from pathlib import Path
from time import perf_counter
from xml.etree.ElementTree import Element, SubElement, tostring

_INVALID_XML = re.compile(
    r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]"
)


class _JUnitResult(unittest.TextTestResult):
    """Record one native JUnit case per unittest method that actually ran."""

    def startTest(self, test: unittest.TestCase) -> None:
        """Mark current counters before setup so subtests stay with their method."""
        super().startTest(test)
        self._began = perf_counter()
        self._succeeded = False
        self._before = (
            len(self.failures),
            len(self.errors),
            len(self.skipped),
            len(self.expectedFailures),
            len(self.unexpectedSuccesses),
        )

    def addSuccess(self, test: unittest.TestCase) -> None:
        """Record an explicit positive outcome for this execution."""
        super().addSuccess(test)
        self._succeeded = True

    def startTestRun(self) -> None:
        """Create an independent JUnit inventory for this test origin."""
        super().startTestRun()
        self.report = Element("testsuite")
        self.failed_names: set[str] = set()
        self.unreported = 0

    def stopTest(self, test: unittest.TestCase) -> None:
        """Include real failures, skips and fixture errors attached to this method."""
        failed, errors, skipped, expected, unexpected = self._before
        failures = self.failures[failed:]
        outcomes = (
            ("error", self.errors[errors:]),
            ("failure", failures),
            (
                "failure",
                [
                    (case, "Unexpected success")
                    for case in self.unexpectedSuccesses[unexpected:]
                ],
            ),
            ("skipped", self.skipped[skipped:] + self.expectedFailures[expected:]),
        )
        name = test.id().rsplit(".", 1)[-1]
        if not self._succeeded and not any(items for _, items in outcomes):
            self.unreported += 1
        else:
            row = SubElement(
                self.report,
                "testcase",
                {
                    "name": _INVALID_XML.sub("", name),
                    "classname": _INVALID_XML.sub("", test.id().rpartition(".")[0]),
                    "time": f"{perf_counter() - self._began:.6f}",
                },
            )
            for status, items in outcomes:
                if items:
                    detail = items[0][1].strip().splitlines()
                    message = _INVALID_XML.sub("", detail[-1][:500]) if detail else ""
                    SubElement(row, status, {"message": message})
                    break
            if failures:
                self.failed_names.add(name)
        super().stopTest(test)

    def xml(self) -> str:
        """Serialize observed cases and retain genuine class or module setup errors."""
        self.report.set("tests", str(self.testsRun))
        self.report.set(
            "failures", str(len(self.failures) + len(self.unexpectedSuccesses))
        )
        self.report.set("errors", str(len(self.errors) + self.unreported))
        self.report.set("skipped", str(len(self.skipped) + len(self.expectedFailures)))
        return tostring(self.report, encoding="unicode")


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
    runner = unittest.TextTestRunner(
        stream=sys.stdout, verbosity=2, resultclass=_JUnitResult
    )
    acceptance = runner.run(suite)
    independent_report = acceptance.xml()
    developer = runner.run(load(root, "aiae_developer"))
    results = (acceptance, developer)
    summary = {
        "tests_run": sum(r.testsRun for r in results),
        "failures": sum(len(r.failures) + len(r.unexpectedSuccesses) for r in results),
        "errors": sum(len(r.errors) + r.unreported for r in results),
        "skipped": sum(len(r.skipped) + len(r.expectedFailures) for r in results),
        "failed_test_names": sorted(acceptance.failed_names),
        "test_reports": {
            "acceptance/unittest.xml": independent_report,
            "developer/unittest.xml": developer.xml(),
        },
    }
    print("\nAIAE_CHECK_RESULT=" + json.dumps(summary), flush=True)
    sys.exit(
        0
        if summary["tests_run"]
        and not any(summary[key] for key in ("failures", "errors", "skipped"))
        else 1
    )


if __name__ == "__main__":
    main()
