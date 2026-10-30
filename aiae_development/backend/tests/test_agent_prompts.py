"""Agent-owned Markdown prompt loading tests."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
)
from core.v1.services.agents.prompts import loader as prompt_loader


class AgentPromptTests(unittest.TestCase):
    def tearDown(self) -> None:
        load_agent_prompt.cache_clear()

    def test_each_agent_loads_a_complete_markdown_prompt(self) -> None:
        cases = (
            (AgentPromptName.CLARIFICATION, "clarification"),
            (AgentPromptName.UNDERSTANDING, "understanding"),
            (AgentPromptName.CONTEXT_PACKAGE, "context package"),
            (AgentPromptName.CONTEXT_CHAT, "context chat"),
            (AgentPromptName.CODE_PLAN, "code plan"),
            (AgentPromptName.CODE_CODING, "code coding"),
            (AgentPromptName.CODE_BUILD, "code build"),
            (AgentPromptName.CODE_REPAIR, "code repair"),
            (AgentPromptName.CODE_REVIEW, "code review"),
        )
        for name, role_text in cases:
            with self.subTest(name=name):
                prompt = load_agent_prompt(name)
                self.assertTrue(prompt.strip())
                self.assertIn(role_text, prompt.lower())
                self.assertIn("untrusted project evidence", prompt.lower())
                self.assertIn("output", prompt.lower())

    def test_prompt_content_is_cached(self) -> None:
        load_agent_prompt.cache_clear()

        first = load_agent_prompt(AgentPromptName.CLARIFICATION)
        second = load_agent_prompt("clarification_agent")

        self.assertIs(first, second)

    def test_unknown_or_unsafe_prompt_names_are_rejected(self) -> None:
        for name in ("unknown_agent", "../secret", "/tmp/secret"):
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(
                    ValueError,
                    "Unknown agent prompt",
                ),
            ):
                load_agent_prompt(name)

    def test_missing_or_empty_prompt_files_fail_closed(self) -> None:
        for content in (None, "", "   \n"):
            with (
                self.subTest(content=content),
                tempfile.TemporaryDirectory() as directory,
            ):
                prompt_directory = Path(directory)
                if content is not None:
                    (prompt_directory / "clarification_agent.md").write_text(
                        content,
                        encoding="utf-8",
                    )
                with (
                    patch.object(
                        prompt_loader,
                        "_PROMPT_DIRECTORY",
                        prompt_directory,
                    ),
                    self.assertRaisesRegex(RuntimeError, "prompt"),
                ):
                    load_agent_prompt.cache_clear()
                    load_agent_prompt(AgentPromptName.CLARIFICATION)
