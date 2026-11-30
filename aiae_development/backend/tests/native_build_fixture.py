"""Small native-toolchain fixtures, not application-quality or customer UAT evidence."""

import json
from pathlib import Path

from config.v1.build_config import RUNTIME_PROFILES_DIR
from core.v1.services.build.schemas import BuildProject, VerificationSuite
from model.api.v1.build_runtime import BuildRuntimeProfile, ProjectEnvironmentPlan

FIXTURES = Path(__file__).parent / "fixtures"


def environment_plan(profile: BuildRuntimeProfile) -> ProjectEnvironmentPlan:
    """Supply a structured plan without infrastructure privileges."""
    return ProjectEnvironmentPlan(
        **{name: getattr(profile, name) for name in ProjectEnvironmentPlan.model_fields}
    )


def native_profile(kind: str) -> BuildRuntimeProfile:
    """Load the same bundled operator configuration used by Build."""
    profiles = [
        BuildRuntimeProfile.model_validate(value)
        for value in json.loads((RUNTIME_PROFILES_DIR / "profiles.json").read_text())
    ]
    return next(profile for profile in profiles if profile.id.startswith(kind))


def native_project(kind: str, *, broken: bool = False) -> BuildProject:
    """Return a minimal real project with an installed external dependency."""
    if kind == "python":
        source = '''"""Compare versions with the declared packaging dependency."""
from packaging.version import Version

def newer(left: str, right: str) -> bool:
    """Return whether the first version sorts after the second."""
    return Version(left) > Version(right)
'''
        files = {
            "calculator.py": source,
            "requirements.txt": "packaging==25.0\n",
            "requirements-dev.txt": "pytest==9.0.3\nruff==0.14.14\n",
            "tests/test_calculator.py": "from calculator import newer\n"
            "def test_developer_version():\n    assert newer('2.0', '1.0')\n",
        }
    else:
        files = {
            "src/math.cjs": "const Decimal = require('decimal.js');\n"
            "exports.sum = (a, b) => new Decimal(a).plus(b).toNumber();\n"
            if not broken
            else "exports.sum = (a, b) => 0;\n",
            "package.json": json.dumps(
                {
                    "name": "node-project",
                    "version": "1.0.0",
                    "private": True,
                    "dependencies": {"decimal.js": "10.6.0"},
                    "scripts": {
                        "lint": "node --check src/math.cjs",
                        "build": "node build.cjs",
                    },
                }
            ),
            "package-lock.json": (FIXTURES / "node-example-lock.json").read_text(),
            "build.cjs": "const fs = require('node:fs');\n"
            "fs.mkdirSync('dist', {recursive:true});\n"
            "fs.copyFileSync('src/math.cjs', 'dist/math.cjs');\n",
            "tests/math.test.cjs": "const test = require('node:test');\n"
            "const assert = require('node:assert/strict');\n"
            "const {sum} = require('../src/math.cjs');\n"
            "test('test_developer_sum', () => assert.equal(sum(1, 2), 3));\n",
        }
    files["README.md"] = (
        "Native runtime smoke fixture. Follow the matching documented profile setup, "
        "installation, lint, build and test commands. Not a customer application.\n"
    )
    return BuildProject(
        title=kind + " native fixture",
        runtime_id=native_profile(kind).id,
        files=[dict(path=path, content=content) for path, content in files.items()],
        tasks=[
            dict(
                task_id="TASK-001",
                requirement_ids=["REQ-001"],
                paths=list(files),
                explanation="Implement the approved library interface",
            )
        ],
        limitations=["Synthetic runtime fixture, not a complete application"],
    )


def native_verification(kind: str) -> VerificationSuite:
    """Use each ecosystem's actual test runner and assertions with stable case names."""
    if kind == "python":
        names = ["test_newer", "test_invalid_version"]
        files = {
            "test_acceptance.py": """import pytest
from packaging.version import InvalidVersion
from calculator import newer

def test_newer():
    assert newer('2.0', '1.0')
    assert not newer('1.0', '2.0')

def test_invalid_version():
    with pytest.raises(InvalidVersion):
        newer('not a version', '1.0')
"""
        }
    else:
        names = ["test_sum", "test_precision"]
        files = {
            "test_acceptance.cjs": """const test = require('node:test');
const assert = require('node:assert/strict');
const {sum} = require(process.env.AIAE_PROJECT_DIR + '/src/math.cjs');
test('test_sum', () => assert.equal(sum(1, 2), 3));
test('test_precision', () => assert.equal(sum(0.1, 0.2), 0.3));
"""
        }
    return VerificationSuite(
        contract="Use the public native module API described by these tests.",
        files=[dict(path=path, content=content) for path, content in files.items()],
        cases=[
            dict(test_id=f"TC-{index:03d}", requirement_ids=["REQ-001"], test_name=name)
            for index, name in enumerate(names, 1)
        ],
    )
