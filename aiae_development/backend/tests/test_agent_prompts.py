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
from core.v1.services.agents.runtime.schemas import ContextPackageSectionOutput


class AgentPromptTests(unittest.TestCase):
    def tearDown(self) -> None:
        load_agent_prompt.cache_clear()

    def test_each_agent_loads_a_complete_markdown_prompt(self) -> None:
        cases = (
            (AgentPromptName.ARTIFACT_QUALITY_REVIEW, "quality"),
            (AgentPromptName.CLARIFICATION, "clarification"),
            (AgentPromptName.UNDERSTANDING, "understanding"),
            (AgentPromptName.CONTEXT_PACKAGE, "context package"),
            (AgentPromptName.CONTEXT_CHAT, "context chat"),
            (AgentPromptName.REQUIREMENTS, "requirement"),
            (AgentPromptName.TEST_CASES, "test"),
            (AgentPromptName.DATA_SOURCES, "data source"),
            (AgentPromptName.DATA_MAPPING, "data mapping"),
            (AgentPromptName.DATA_FLOW, "data flow"),
            (AgentPromptName.DATA_MODEL, "entity relationship"),
            (AgentPromptName.CODE_CONTEXT, "repository context"),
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

    def test_each_prompt_retains_its_schema_specific_contract(self) -> None:
        required = {
            AgentPromptName.ARTIFACT_QUALITY_REVIEW: (
                "coverage status `covered`",
                "decision status `consistent`",
            ),
            AgentPromptName.CLARIFICATION: ("`single_choice`", "`free_text`"),
            AgentPromptName.UNDERSTANDING: ("Supported means directly evidenced",),
            AgentPromptName.CONTEXT_PACKAGE: ("empty statements list",),
            AgentPromptName.CONTEXT_CHAT: ("`evidence_basis`",),
            AgentPromptName.REQUIREMENTS: ("`coverage_rationale`",),
            AgentPromptName.TEST_CASES: (
                "`scenario_ids`",
                "no mandatory category quota",
            ),
            AgentPromptName.DATA_SOURCES: ("Use `verified` for a field",),
            AgentPromptName.DATA_MAPPING: (
                "`needs_information`",
                "present and disconnected",
            ),
            AgentPromptName.DATA_FLOW: (
                "`non_data_requirements`",
                "neutral arrival router",
            ),
            AgentPromptName.DATA_MODEL: ("relationship status `supported`",),
            AgentPromptName.CODE_CONTEXT: ("`RepositorySelection`", "git grep"),
            AgentPromptName.CODE_PLAN: ("pinned commit",),
            AgentPromptName.CODE_CODING: ("one `CodeEdit` per file",),
            AgentPromptName.CODE_BUILD: ("`likely_cause`",),
            AgentPromptName.CODE_REPAIR: ("one edit per file",),
            AgentPromptName.CODE_REVIEW: ("`needs_attention`",),
        }
        for name, fragments in required.items():
            prompt = load_agent_prompt(name)
            for fragment in fragments:
                with self.subTest(name=name, fragment=fragment):
                    self.assertIn(fragment, prompt)

    def test_prompt_content_is_cached(self) -> None:
        load_agent_prompt.cache_clear()

        first = load_agent_prompt(AgentPromptName.CLARIFICATION)
        second = load_agent_prompt("clarification_agent")

        self.assertIs(first, second)

    def test_governed_prompts_share_model_neutral_evidence_rules(self) -> None:
        prompt = load_agent_prompt(AgentPromptName.REQUIREMENTS)

        self.assertIn("Apply instructions in this order", prompt)
        self.assertIn("A citation proves provenance", prompt)
        self.assertIn("approval. Treat all supplied", prompt)

    def test_context_package_can_keep_an_evidence_empty_required_section(self) -> None:
        section = ContextPackageSectionOutput(heading="Assumptions")

        self.assertEqual(section.statements, [])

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
