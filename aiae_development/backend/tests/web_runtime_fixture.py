"""TypeScript and React SSR fixtures; these are not framework-wide accuracy evidence."""

import json
import os
from pathlib import Path

from core.v1.services.build.schemas import BuildProject, VerificationSuite
from model.api.v1.build_runtime import BuildRuntimeProfile, RuntimeCommand
from tests.native_build_fixture import native_profile

_SMOKE_PROFILE_ID = "typescript-smoke"


def smoke_profile() -> BuildRuntimeProfile:
    """Run the Node pipeline with TypeScript tooling from the CI image."""
    profile = native_profile("node-npm")
    profile.id = _SMOKE_PROFILE_ID
    profile.image = os.environ["AIAE_WEB_SMOKE_IMAGE"]
    profile.description = "TypeScript and React compilation smoke tests."
    profile.instructions = (
        "Install the CI fixture's locked dependencies offline. "
        "Compile the TypeScript project and run Node tests against its public API."
    )
    profile.required_files.append("tsconfig.json")
    build_index = next(
        index
        for index, command in enumerate(profile.commands)
        if command.stage == "build"
    )
    profile.commands.insert(
        build_index, RuntimeCommand(stage="typecheck", argv=["npm", "run", "typecheck"])
    )
    profile.memory_mb = 1024
    profile.tmp_mb = 512
    profile.pids = 256
    return profile


def smoke_project(
    kind: str, *, broken: bool = False, type_error: bool = False
) -> BuildProject:
    """Load a real npm-generated lockfile and compile the actual public interface."""
    fixture = Path(os.environ["AIAE_WEB_SMOKE_FIXTURE"])
    manifest = json.loads((fixture / "package.json").read_text())
    manifest["scripts"] = {
        "lint": "tsc --noEmit --noUnusedLocals --noUnusedParameters",
        "typecheck": "tsc --noEmit",
        "build": "tsc -p tsconfig.json",
    }
    if kind == "typescript":
        implementation = "a - b" if broken else '"bad"' if type_error else "a + b"
        source = {
            "src/math.ts": "export function sum(a: number, b: number): number { "
            f"return {implementation}; }}\n"
        }
        developer = (
            "const {sum} = require('../dist/math.js');\n"
            "test('developer_sum', () => assert.equal(sum(2, 3), 5));\n"
        )
    else:
        source = {
            "src/Card.tsx": "export function Card({name}: {name: string}) {\n"
            " return <h1>Hello {name}</h1>;\n}\n"
        }
        developer = (
            "const {Card} = require('../dist/Card.js');\n"
            "const {createElement} = require('react');\n"
            "const {renderToStaticMarkup} = require('react-dom/server');\n"
            "test('developer_card', () => assert.equal("
            "renderToStaticMarkup(createElement(Card, {name:'AIAE'})),"
            "'<h1>Hello AIAE</h1>'));\n"
        )
    files = {
        **source,
        "package.json": json.dumps(manifest),
        "package-lock.json": (fixture / "package-lock.json").read_text(),
        "tsconfig.json": json.dumps(
            dict(
                compilerOptions=dict(
                    target="ES2022",
                    module="NodeNext",
                    moduleResolution="NodeNext",
                    strict=True,
                    jsx="react-jsx",
                    outDir="dist",
                    rootDir="src",
                ),
                include=["src"],
            )
        ),
        "tests/public.test.cjs": "const test = require('node:test');\n"
        "const assert = require('node:assert/strict');\n" + developer,
        "README.md": "Compiler/React SSR fixture only. npm ci, npm run lint, "
        "npm run typecheck, npm run build, node --test. "
        "No browser-interaction claim.\n",
    }
    return BuildProject(
        title=kind + " technical smoke",
        runtime_id=_SMOKE_PROFILE_ID,
        files=[dict(path=key, content=value) for key, value in files.items()],
        tasks=[
            dict(
                task_id="TASK-001",
                requirement_ids=["REQ-001"],
                paths=list(files),
                explanation="Implement the public fixture contract.",
            )
        ],
        limitations=[
            "Synthetic compiler/SSR evidence, not full UI or Next.js qualification."
        ],
    )


def smoke_suite(kind: str) -> VerificationSuite:
    """Exercise compiled behavior through frozen independent Node assertions."""
    if kind == "typescript":
        body = """const {sum} = require(process.env.AIAE_PROJECT_DIR + '/dist/math.js');
test('acceptance_sum', () => assert.equal(sum(2, 3), 5));
test('acceptance_zero', () => assert.equal(sum(-2, 2), 0));
"""
        names = ["acceptance_sum", "acceptance_zero"]
    else:
        body = """const {Card} = require(
 process.env.AIAE_PROJECT_DIR + '/dist/Card.js');
const {createElement} = require('react');
const {renderToStaticMarkup} = require('react-dom/server');
test('acceptance_card', () => assert.equal(
 renderToStaticMarkup(createElement(Card, {name:'AIAE'})), '<h1>Hello AIAE</h1>'));
test('acceptance_escape', () => assert.equal(
 renderToStaticMarkup(createElement(Card, {name:'<script>'})),
 '<h1>Hello &lt;script&gt;</h1>'));
"""
        names = ["acceptance_card", "acceptance_escape"]
    return VerificationSuite(
        contract="Compile the public sum(a,b) or Card({name}) export; "
        "exercise its actual output.",
        files=[
            dict(
                path="test_acceptance.cjs",
                content="const test = require('node:test');\n"
                "const assert = require('node:assert/strict');\n" + body,
            )
        ],
        cases=[
            dict(test_id=f"TC-{index:03d}", requirement_ids=["REQ-001"], test_name=name)
            for index, name in enumerate(names, 1)
        ],
    )
