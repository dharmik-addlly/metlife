"""Ensure generated projects cannot bypass the baseline development checks."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.build.development import check_project
from tests.test_build import project


class DevelopmentStandardsTests(unittest.TestCase):
    def test_embedded_document_whitespace_is_data_but_python_whitespace_is_checked(
        self,
    ):
        candidate = project()
        candidate.files[
            0
        ].content += (
            '\nHTML = """\n<p>keep text spacing  \n\tpreformatted content\n"""\n'
        )
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for file in candidate.files:
                target = root / file.path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(file.content)
            self.assertEqual(check_project(root), [])
            app = root / "app.py"
            app.write_text(
                app.read_text().replace("return [b'ok']", "return [b'ok']  ")
            )
            self.assertIn("trailing whitespace", "\n".join(check_project(root)))

    def test_valid_project_passes_but_missing_setup_dependencies_and_bad_code_fail(
        self,
    ):
        candidate = project()
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for file in candidate.files:
                target = root / file.path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(file.content)
            self.assertEqual(check_project(root), [])
            for path, content, expected in (
                ("requirements.txt", "requests==2.32.0\n", "unsupported"),
                (
                    "requirements.txt",
                    "--index-url https://example.invalid\n",
                    "unsupported",
                ),
                ("README.md", "Run this app", "python -m venv"),
                ("app.py", "def f(x):\n return x\n", "annotations"),
                ("app.py", "from os import *\n", "explicit imports"),
                ("app.py", "import requests\n", "unsupported dependency"),
                ("app.py", "try:\n pass\nexcept:\n pass\n", "specific exceptions"),
                ("app.py", "def broken(:\n", "syntax"),
            ):
                with self.subTest(path=path, content=content):
                    target = root / path
                    previous = target.read_text()
                    target.write_text(content)
                    self.assertIn(expected, "\n".join(check_project(root)).lower())
                    target.write_text(previous)
            (root / "requirements.txt").unlink()
            self.assertIn("comment-only", "\n".join(check_project(root)))

    def test_editing_receives_the_standards_and_review_uses_its_own_contract(self):
        standards = load_agent_prompt(AgentPromptName.BUILD_STANDARDS)
        for role in (
            AgentPromptName.BUILD,
            AgentPromptName.CODE_CODING,
            AgentPromptName.CODE_REPAIR,
        ):
            self.assertIn(standards, load_agent_prompt(role))
        self.assertNotIn(standards, load_agent_prompt(AgentPromptName.BUILD_REVIEW))

    def test_framework_guidance_and_review_cover_the_same_failure_modes(self):
        generation = " ".join(load_agent_prompt(AgentPromptName.BUILD).split())
        review = " ".join(load_agent_prompt(AgentPromptName.BUILD_REVIEW).split())
        for expected, risk in (
            ("Call Hooks unconditionally", "broken Hook order"),
            ("stale responses", "stale requests"),
            ("exclude private fields", "response filtering"),
            ("roll back failures", "transaction rollback"),
            ("blocking work off the event loop", "blocking I/O"),
        ):
            with self.subTest(risk=risk):
                self.assertIn(expected, generation)
                self.assertIn(risk, review)
        self.assertNotIn("a root that implements multiple screen bodies", review)
