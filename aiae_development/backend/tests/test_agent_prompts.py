"""Agent-owned Markdown prompt loading tests."""

import ast
import re
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path
from string import Formatter
from unittest.mock import patch

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.prompts import loader as prompt_loader
from core.v1.services.agents.runtime.schemas import ContextPackageSectionOutput


def inline_text(expression: ast.expr) -> Iterator[str]:
    """Read literal prose in message assembly without walking runtime inputs."""
    if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
        if re.search(r"[A-Za-z]{2,}", expression.value) and expression.value != "None":
            yield expression.value
    elif isinstance(expression, (ast.BoolOp, ast.JoinedStr)):
        for part in expression.values:
            yield from inline_text(part)
    elif isinstance(expression, ast.BinOp) and isinstance(expression.op, ast.Add):
        yield from inline_text(expression.left)
        yield from inline_text(expression.right)
    elif isinstance(expression, ast.IfExp):
        yield from inline_text(expression.body)
        yield from inline_text(expression.orelse)


class AgentPromptTests(unittest.TestCase):
    def tearDown(self) -> None:
        load_agent_prompt.cache_clear()

    def test_each_agent_loads_a_complete_markdown_prompt(self) -> None:
        cases = (
            (AgentPromptName.ARTIFACT_QUALITY_REVIEW, "quality"),
            (AgentPromptName.CLARIFICATION, "clarification"),
            (AgentPromptName.CONTEXT_PACKAGE, "context package"),
            (AgentPromptName.CONTEXT_CHAT, "project conversation"),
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

    def test_story_planning_and_repairs_preserve_shared_evidence(self):
        prompts = "requirements/story_generation_messages"
        for name, args in (
            ("plan_prompt", {}),
            ("review_capability_inventory_before_story_expansion_compare", {}),
            ("patch_instruction", {"request_system_instruction": "Evidence"}),
        ):
            with self.subTest(name=name):
                text = " ".join(render_prompt(prompts, name, **args).split()).lower()
                self.assertIn("unassigned headings reach all writers", text)
                self.assertIn("outcome", text)
                self.assertIn("every reader", text)
        review = render_prompt(
            prompts, "review_capability_inventory_before_story_expansion_compare"
        )
        self.assertIn("one finding per affected story", " ".join(review.split()))

    def test_design_preserves_atomic_checks_across_separate_diagram_steps(self):
        for prompt in (
            load_agent_prompt(AgentPromptName.DATA_FLOW),
            load_agent_prompt(AgentPromptName.DATA_FLOW_REVIEWER),
            render_prompt("data_design/generation_messages", "flow_state_review"),
            load_agent_prompt(AgentPromptName.ARCHITECTURE),
            load_agent_prompt(AgentPromptName.ARCHITECTURE_REVIEWER),
        ):
            self.assertIn("same transaction", " ".join(prompt.split()).lower())

    def test_flow_checks_each_failure_alternative_against_an_actual_edge(self):
        # One scenario can exercise several independent reasons to deny an
        # action. A reachable denial node alone cannot prove all those routes.
        for prompt in (
            load_agent_prompt(AgentPromptName.DATA_FLOW),
            load_agent_prompt(AgentPromptName.DATA_FLOW_REVIEWER),
            render_prompt("data_design/generation_messages", "flow_graph"),
            render_prompt("data_design/generation_messages", "flow_scenario_review"),
        ):
            text = " ".join(prompt.lower().split())
            self.assertIn("each failure alternative", text)
            self.assertIn("edge condition", text)

    def test_each_prompt_retains_its_schema_specific_contract(self) -> None:
        required = {
            AgentPromptName.ARTIFACT_QUALITY_REVIEW: (
                "coverage status `covered`",
                "decision status `consistent`",
            ),
            AgentPromptName.CLARIFICATION: (
                "`free_text`",
                "`single_choice`",
                "`multiple_choice`",
                "`suggested_answers` to `[]`",
                "configurable value override",
                "zero delay",
            ),
            AgentPromptName.CONTEXT_PACKAGE: ("Never force a fixed outline",),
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
            AgentPromptName.DATA_MODEL: (
                "relationship status `supported`",
                "source-level uniqueness",
                "all valid rows across versions",
                "approved flow already resolves",
            ),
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

    def test_reviewer_receives_only_the_applicable_checks(self):
        cases = prompt_loader.artifact_review_prompt("TestCaseBaselineOutput")
        verification = prompt_loader.artifact_review_prompt("VerificationSuite")
        self.assertIn("business UAT projection", cases)
        self.assertNotIn("review TEST CODE ONLY", cases)
        self.assertIn("review TEST CODE ONLY", verification)
        self.assertNotIn("business UAT projection", verification)

    def test_parallel_flow_prompts_keep_their_own_checks(self) -> None:
        # Large flows replace the single consistency prompt with independent
        # reviewers. A check in the fallback alone never reaches those calls.
        checks = {
            "flow_part": ("assigned record", "before saving", "calculation"),
            "flow_permission_review": (
                "another assignee",
                "current identity and permission check before its effect",
                "execution separately",
            ),
            "flow_links_review": ("every specified measure", "rounding"),
            "flow_scenario_review": (
                "success result",
                "check at approval",
                "rank and rounding",
                "material conflict",
            ),
        }
        for section, clauses in checks.items():
            with self.subTest(section=section):
                values = (
                    dict(steps="[]", cases="[]", graph="{}")
                    if section == "flow_part"
                    else {}
                )
                text = render_prompt(
                    "data_design/generation_messages", section, **values
                )
                for clause in clauses:
                    self.assertIn(clause, " ".join(text.split()))

    def test_product_design_survives_generation_review_and_repair(self) -> None:
        design = load_agent_prompt(AgentPromptName.PRODUCT_DESIGN)
        for role in (
            AgentPromptName.PROTOTYPE,
            AgentPromptName.PROTOTYPE_APPLICATION,
            AgentPromptName.BUILD,
            AgentPromptName.CODE_CODING,
            AgentPromptName.CODE_REPAIR,
        ):
            with self.subTest(role=role):
                prompt = load_agent_prompt(role)
                self.assertEqual(prompt.count(design), 1)
                self.assertNotIn("vertical left sidebar", prompt)
                self.assertNotIn("#f7f9fc", prompt)
        for document, section in (
            ("drafting_messages", "inventory_review"),
            ("drafting_messages", "application_review"),
            ("application_revision_messages", "repair_plan"),
            (
                "application_revision_messages",
                "for_this_repair_return_only_prototypeapplicationrevision_not",
            ),
            ("draft_cache_messages", "navigation_controls"),
        ):
            with self.subTest(section=section):
                templates = prompt_loader._load_templates(
                    f"interactive_prototype/{document}"
                )
                text = templates[section]
                self.assertNotRegex(text, r"sidebar|vertical navigation")
        self.assertNotIn(design, load_agent_prompt(AgentPromptName.BUILD_VERIFICATION))
        self.assertNotIn(design, load_agent_prompt(AgentPromptName.DATA_FLOW))

    def test_connected_prototype_explains_literal_initial_visibility(self) -> None:
        """Expose the same initial-visibility rule enforced by the HTML validator."""
        prompt = load_agent_prompt(AgentPromptName.PROTOTYPE_APPLICATION)
        self.assertIn('data-screen-id="SCR-002" hidden', prompt)
        self.assertIn(
            "CSS-only hiding does not satisfy the initial markup check",
            " ".join(prompt.split()),
        )

    def test_application_instruction_includes_conditional_blocks_only_when_needed(
        self,
    ) -> None:
        from core.v1.services.prototype.controls import application_instruction
        from core.v1.services.prototype.schemas import (
            PrototypeCoverage,
            PrototypePlan,
            PrototypeScreenSpec,
        )

        plain = PrototypePlan(
            title="Notes",
            summary="Lightweight note editor.",
            design_guidance="Clean editorial editor.",
            screens=[
                PrototypeScreenSpec(
                    screen_id="SCR-001",
                    title="Notes",
                    route="/notes",
                    purpose="Write notes.",
                    roles=["Author"],
                    requirement_ids=["REQ-001"],
                    fields=[],
                    interactions=[],
                    states=["normal"],
                    open_decisions=[],
                )
            ],
            journeys=[],
            coverage=[
                PrototypeCoverage(
                    requirement_id="REQ-001",
                    disposition="screens",
                    rationale="Editor covers note writing.",
                )
            ],
            open_decisions=[],
            browser_checks=[],
        )
        plain_text = application_instruction(plain)
        self.assertNotIn("DecompressionStream('deflate-raw')", plain_text)
        self.assertNotIn("repeat/conflict intake", plain_text)
        self.assertNotIn("top-level `I18N` object", plain_text)

        rich = plain.model_copy(
            update={
                "title": "Bilingual Excel Intake",
                "design_guidance": (
                    "Upload XLSX workbook, deduplicate conflicts, switch language."
                ),
            }
        )
        rich_text = application_instruction(rich)
        self.assertIn("DecompressionStream('deflate-raw')", rich_text)
        self.assertIn("repeat/conflict intake", rich_text)
        self.assertIn("top-level `I18N` object", rich_text)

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

    def test_context_package_can_accept_an_empty_topic_from_the_provider(self) -> None:
        section = ContextPackageSectionOutput(heading="Assumptions")

        self.assertEqual(section.statements, [])

    def test_context_drafts_keep_answered_limits_beyond_permission_scope(self) -> None:
        draft = " ".join(load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE).split())
        grouped = render_prompt(
            "context/context_package_service_messages",
            "grouped_draft",
            source_keys="{}",
        )
        self.assertIn("full limits in cited facts", draft)
        self.assertIn("exact permitted and hidden field names and every view", draft)
        self.assertIn(
            "companion facts in the same supported block", " ".join(grouped.split())
        )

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
                    stage = prompt_directory / "context"
                    stage.mkdir()
                    (stage / "clarification_agent.md").write_text(
                        content, encoding="utf-8"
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

    def test_registered_prompts_live_in_stage_folders(self) -> None:
        root = Path(prompt_loader.__file__).parent
        for prompt in AgentPromptName:
            with self.subTest(prompt=prompt):
                self.assertTrue((root / prompt.stage / f"{prompt.value}.md").is_file())
                self.assertTrue(load_agent_prompt(prompt))
        self.assertEqual({p.name for p in root.glob("*.md")}, {"README.md"})

    def test_purpose_notes_document_prompts_without_entering_model_text(self) -> None:
        root = Path(prompt_loader.__file__).parent
        purpose = r"<!-- Purpose: [^\n]+ -->"
        for path in root.glob("*/*.md"):
            with self.subTest(file=path.relative_to(root)):
                source = path.read_text(encoding="utf-8")
                self.assertRegex(source, rf"\A{purpose}\n\n")
                if path.stem.endswith("_messages"):
                    markers = re.findall(r"^<!-- prompt: (\w+) -->$", source, re.M)
                    documented = re.findall(
                        rf"^{purpose}\n<!-- prompt: (\w+) -->$", source, re.M
                    )
                    self.assertTrue(markers)
                    self.assertEqual(markers, documented)
                    document = path.relative_to(root).with_suffix("").as_posix()
                    for template in prompt_loader._load_templates(document).values():
                        self.assertNotIn("<!-- Purpose:", template)
                else:
                    self.assertNotIn("<!-- Purpose:", load_agent_prompt(path.stem))

    def test_context_reviewer_instructions_load_separately_from_drafting(self) -> None:
        reviewer = load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE_REVIEW)
        self.assertIn("Require approved numeric limits", reviewer)
        self.assertNotIn(reviewer, load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE))

    def test_templates_bind_passed_data_without_reinterpreting_it(self) -> None:
        finding = "Open item {do_not_interpret} and <!-- aiae:space -->"
        rendered = render_prompt(
            "context/context_package_service_messages",
            "verify_every_prior_material_finding_against_the",
            join_repair_findings=finding,
        )
        self.assertTrue(rendered.endswith(finding))
        with self.assertRaises(ValueError):
            render_prompt("../secret", "not_allowed")

    def test_every_named_template_renders_with_opaque_data(self) -> None:
        """Check all named passages, even those selected indirectly by the host."""
        root = Path(prompt_loader.__file__).parent
        for path in sorted(root.glob("*/*_messages.md")):
            document = path.relative_to(root).with_suffix("").as_posix()
            for name, template in prompt_loader._load_templates(document).items():
                with self.subTest(document=document, name=name):
                    values = {
                        field: f"opaque:{field}:{{not_a_placeholder}}"
                        for _, field, _, _ in Formatter().parse(template)
                        if field is not None
                    }
                    rendered = render_prompt(document, name, **values)
                    for value in values.values():
                        self.assertIn(value, rendered)
                    self.assertTrue(rendered.strip())
                    self.assertNotIn("<!-- aiae:space -->", rendered)

    def test_runtime_model_boundaries_do_not_include_inline_prompts(self) -> None:
        root = Path(prompt_loader.__file__).parents[4]
        issues = []
        for path in sorted(root.rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                expressions = []
                if isinstance(node, ast.Call):
                    name = ast.unparse(node.func).split(".")[-1]
                    expressions.extend(
                        item.value
                        for item in node.keywords
                        if item.arg == "system_instruction"
                        or (name == "AIMessage" and item.arg == "text")
                        or (item.arg == "focus" and "review" in name)
                    )
                    if name == "AIMessage" and len(node.args) > 1:
                        expressions.append(node.args[1])
                elif isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id.endswith("_PROMPT")
                    for target in node.targets
                ):
                    expressions.append(node.value)
                for expression in expressions:
                    if any(inline_text(expression)):
                        issues.append(f"{path.relative_to(root)}:{expression.lineno}")
        self.assertEqual(issues, [], "Put model instructions in stage Markdown files.")

    def test_runtime_template_references_bind_all_placeholders(self) -> None:
        root = Path(prompt_loader.__file__).parents[4]
        for path in sorted(root.rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "render_prompt"
                ):
                    continue
                with self.subTest(file=path.relative_to(root), line=node.lineno):
                    document = ast.literal_eval(node.args[0])
                    name = node.args[1]
                    names = (
                        (name.body, name.orelse)
                        if isinstance(name, ast.IfExp)
                        else (name,)
                    )
                    values = {item.arg: item.arg for item in node.keywords}
                    for choice in names:
                        self.assertTrue(
                            render_prompt(
                                document, ast.literal_eval(choice), **values
                            ).strip()
                        )
