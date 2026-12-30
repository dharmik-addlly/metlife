"""A planner may route distinct rows without hiding shared or uncertain evidence."""

import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
)
from core.v1.services.context.context_records import stable_rule_ids
from core.v1.services.context.package_revision import saved_package
from core.v1.services.requirements.story_generation import (
    PlannedStory,
    StoryPlan,
    StoryPlanPatch,
    _example_assignment,
    _merge_plan,
    _peer_context,
    _reconciled_plan,
    _story_sources,
    _validate_plan,
    _writer_peers,
    generate_stories,
    review_owners,
)
from core.v1.services.requirements.story_handoffs import (
    SharedDecision,
    StoryEvidence,
    shared_evidence,
)
from core.v1.services.requirements.story_review import _stable
from core.v1.services.requirements.story_scope import (
    answer_citations,
    compact_sources,
    numbered_plan_sources,
    package_decisions,
    statement_headings,
    writer_rule_labels,
    writer_sources,
)
from tests.agent_stream_results import LifecycleProvider, requirements_result
from utils.v1.errors import ProviderUnavailableError


class StatementScopeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ref = f"[brief.md | {uuid4()}]"
        text = (
            "# Context Package\n\n## Details\n\n"
            f"- **Supported:** First rule. {self.ref}\n"
            f"- **Supported:** Second rule. {self.ref}\n"
            f"- **Supported:** Default rule. {self.ref}\n"
            f"- **Supported:** Shared rule. {self.ref}\n"
            f"\n## Source register\n\n- Source: {self.ref}"
        )
        self.source = AISource(
            uuid4(), "context.md", "context_package", "text/markdown", text
        )
        self.keys = {
            line: uid for uid, (_, line) in statement_headings((self.source,)).items()
        }
        self.assertEqual(set(self.keys), {5, 6, 7, 8})
        self.plan = StoryPlan(
            stories=[
                PlannedStory(
                    requirement_id=f"REQ-{index:03d}",
                    title=f"Capability {index}",
                    outcome=f"Outcome {index}",
                    priority="must",
                    priority_recommendation=None,
                    source_references=[str(self.source.artifact_id)],
                    unresolved_decisions=[],
                    context_sections=["Details"],
                    context_statement_ids=[self.keys[index + 4], self.keys[8]],
                )
                for index in (1, 2)
            ],
            assumptions=[],
            open_questions=[],
        )

    def test_package_decisions_use_only_cited_formal_answers(self):
        answer, unused, chat = uuid4(), uuid4(), uuid4()
        source = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            "# Context Package\n\n## Scope\n\n"
            "- **Supported:** One permitted action. [source 1] [source 2]\n"
            "- **Supported:** Another condition. [source 1]\n"
            "\n## Source register\n\n"
            f"- Formal answer: [source 1] [Conversation answer | {answer}]\n"
            f"- Project note: [source 2] [Conversation note | {chat}]\n"
            f"- Formal answer: [source 3] [Conversation answer | {unused}]",
        )
        (item,) = package_decisions(source)
        self.assertEqual(item.decision_records[0][0], str(answer))
        self.assertNotIn("One permitted action", item.text)
        self.assertNotIn(str(chat), item.text)
        self.assertNotIn(str(unused), item.text)
        self.assertEqual(answer_citations(source), {str(answer): "[source 1]"})
        mixed = replace(
            source,
            content=source.content.replace(
                "Another condition. [source 1]",
                f"Another condition. [Conversation answer | {answer}]",
            ),
        )
        self.assertEqual(answer_citations(mixed), {})
        self.assertEqual(package_decisions(mixed), (item,))

    def test_second_trigger_stays_with_its_rule_after_a_writer_slice(self):
        rule = (
            "A withdrawal blocks release. "
            "A changed request cancels old waits before review."
        )
        source = replace(
            self.source, content=self.source.content.replace("Shared rule.", rule)
        )
        full = compact_sources((source,))
        headings = statement_headings(full)
        label = next(uid for uid, (_, line) in headings.items() if line == 8)
        labels = writer_rule_labels(full, headings)
        sliced = replace(
            full[0],
            content=full[0].content.replace(
                "- **Supported:** First rule. [source 1]\n", ""
            ),
        )
        for view in (full, (sliced,)):
            (numbered,) = writer_sources(view, labels=labels)
            self.assertEqual(numbered.content.count(rule), 1)
            self.assertIn(f"{label}. {rule} [source 1]", numbered.content)
        self.assertNotIn(f"{label}.", source.content)

    def _handoff(self):
        text = self.source.content.replace(
            "## Source register",
            "## Routing\n\n"
            f"- **Supported:** If eligible, continue to delivery (EX-001). {self.ref}\n"
            f"- **Supported:** Check state after restart. {self.ref}\n\n"
            "## Examples\n\n"
            f"- **Supported:** EX-001: Input: Valid · Result: Continue. {self.ref}\n"
            f"- **Supported:** EX-002: Input: Revoked · Result: Stop. {self.ref}\n"
            f"- **Supported:** EX-003: Input: Other · Result: Hold. {self.ref}\n\n"
            "## Source register",
        )
        source = replace(self.source, content=text)
        left, right = self.plan.stories
        left.context_sections = ["Details", "Examples"]
        left.outcome = "Stop EX-002"
        left.related_story_ids = []
        right.context_sections = ["Routing", "Examples"]
        right.outcome = "Deliver EX-001"
        right.related_story_ids = [left.requirement_id]
        right.context_statement_ids = []
        other = left.model_copy(deep=True)
        other.requirement_id = "REQ-003"
        other.outcome = "Hold EX-003"
        other.context_statement_ids = []
        other.context_sections = ["Examples"]
        self.plan.stories.append(other)
        return source, statement_headings((source,))

    def test_reciprocal_case_visibility_does_not_duplicate_scenario_ownership(self):
        source, headings = self._handoff()
        links = shared_evidence(self.plan, source.content, headings)
        left, right, other = self.plan.stories
        for row in (left, right):
            excerpt = _story_sources((source,), self.plan, row)[0].content
            self.assertIn("EX-001: Input: Valid", excerpt)
            self.assertIn("EX-002: Input: Revoked", excerpt)
            self.assertIn("First rule.", excerpt)
            self.assertIn("If eligible, continue", excerpt)
            self.assertNotIn("EX-003: Input", excerpt)
        self.assertFalse(links[other.requirement_id].cases)
        proof = _example_assignment({"EX-002"}, links[left.requirement_id])
        self.assertIn('Worksheet cases to prove: ["EX-002"]', proof)
        self.assertIn('["EX-001"]', proof)
        request = AIRequest(
            "Generate",
            (),
            (source,),
            RequirementsBaselineOutput,
            "fixture",
            "test",
            "medium",
        )
        owners = review_owners(request, self.plan)
        self.assertIn((5, right.requirement_id), owners)
        first_example = next(
            i
            for i, line in enumerate(source.content.splitlines(), 1)
            if "EX-001: Input" in line
        )
        self.assertIn((first_example, right.requirement_id), owners)
        self.assertIn((first_example, left.requirement_id), owners)
        self.assertNotIn((first_example, other.requirement_id), owners)

    def test_shared_decision_routes_exact_rows_and_rejects_unapproved_references(self):
        source, headings = self._handoff()
        left, right, _ = self.plan.stories
        right.related_story_ids = []
        link = SharedDecision(
            readers=[right.requirement_id],
            rule_ids=[self.keys[5]],
            example_ids=["EX-002", "EX-001"],
        )
        left.shared_decisions = [link]

        def validate():
            _validate_plan(
                self.plan,
                decisions={},
                closed_context=True,
                statements=headings,
                worksheet_ids=frozenset({"EX-001", "EX-002", "EX-003"}),
            )

        validate()
        excerpt = _story_sources((source,), self.plan, right)[0].content
        self.assertIn("First rule.", excerpt)
        self.assertIn("EX-002: Input", excerpt)
        self.assertNotIn("EX-003: Input", excerpt)
        for bad in (
            {"readers": ["REQ-404"]},
            {"readers": ["REQ-001"]},
            {"example_ids": ["EX-404"]},
            {"rule_ids": [0]},
        ):
            left.shared_decisions = [link.model_copy(update=bad)]
            with self.assertRaises(ProviderUnavailableError):
                validate()

    def test_unique_cross_reference_retains_only_the_governing_rule(self):
        first, second = self.plan.stories
        first.context_statement_ids = []
        second.context_statement_ids = []
        first.related_story_ids = []
        second.related_story_ids = []
        second.context_sections = ["Storage"]
        first.outcome = "Commit one ticket per order when confirmed."
        rule = "One ticket per order. Check eligibility and save in one transaction."
        source = replace(
            self.source,
            content=self.source.content.replace(
                "## Source register",
                f"## Storage\n\n- **Supported:** {rule} {self.ref}\n"
                f"- **Supported:** Save the archive separately. {self.ref}\n\n"
                "## Source register",
            ),
        )
        scoped = _story_sources((source,), self.plan, first)[0]
        self.assertIn(f"{rule} {self.ref}", scoped.content)
        self.assertNotIn("Save the archive separately.", scoped.content)
        request = AIRequest(
            "Generate", (), (source,), RequirementsBaselineOutput, "test", "v1", "low"
        )
        number = next(
            i for i, line in enumerate(source.content.splitlines(), 1) if rule in line
        )
        self.assertIn((number, first.requirement_id), review_owners(request, self.plan))
        ambiguous = replace(
            source,
            content=source.content.replace(
                "Save the archive separately.",
                "Keep one ticket per order for reporting.",
            ),
        )
        self.assertNotIn(
            rule, _story_sources((ambiguous,), self.plan, first)[0].content
        )

    def test_reconciled_plan_requires_each_claim_and_explicit_peers(self):
        first = self.plan.stories[0]
        third = first.model_copy(update={"requirement_id": "REQ-003"})
        self.plan.stories.append(third)
        for i, row in enumerate(self.plan.stories, 1):
            row.outcome = f"BR-{i} Complete task"
            row.related_story_ids = []
        args = (
            self.plan,
            self.source,
            {"BR-1", "BR-2", "BR-3"},
            frozenset({"Details"}),
        )
        self.assertTrue(_reconciled_plan(*args))
        third.outcome = "Complete task"
        self.assertFalse(_reconciled_plan(*args))
        third.outcome = "BR-3 Complete task"
        third.related_story_ids = None
        self.assertFalse(_reconciled_plan(*args))
        third.related_story_ids = ["REQ-003"]
        with self.assertRaises(ProviderUnavailableError):
            _validate_plan(self.plan, decisions={}, closed_context=True)

    def test_verified_worksheet_rows_keep_cross_references_and_unknown_owners(self):
        text = self.source.content.replace(
            "## Source register",
            "## Examples\n\n"
            f"- **Supported:** JP-001: Input: A · Result: saved. {self.ref}\n"
            f"- **Supported:** JP-002: Input: B · Result: rejected. {self.ref}\n"
            f"- **Supported:** T03: Input: JP-001 · Result: restored. {self.ref}\n"
            f"- **Supported:** T04: Input: D · Result: blocked. {self.ref}\n\n"
            "## Source register",
        )
        sources = (replace(self.source, content=text),)
        rules = tuple(
            (uid, "Details" if line < 10 else "Examples", line)
            for line, uid in stable_rule_ids(text).items()
        )
        index = statement_headings(sources, rules)
        cases = [key for key, (heading, _) in index.items() if heading == "Examples"]
        self.assertEqual(len(cases), 4)
        self.assertEqual(index, statement_headings(sources))
        self.assertEqual(index, statement_headings(sources, rules[:-1]))
        first, second = self.plan.stories
        first.context_sections = second.context_sections = ["Examples"]
        first.context_statement_ids = cases[:1]
        first.outcome = "JP-001 Save a record"
        second.context_statement_ids = cases[1:]
        second.outcome = "JP-002 Reject the record and T03 restore it"
        selected = _story_sources(sources, self.plan, first)[0].content
        self.assertNotIn("JP-002", selected)
        for key in ("JP-001", "T03", "T04"):
            self.assertIn(key, selected)
        second.context_statement_ids.append(999999999999999)
        with self.assertRaises(ProviderUnavailableError):
            _validate_plan(
                self.plan, decisions={}, closed_context=True, statements=index
            )

    def test_complete_case_assignments_scope_whole_rows_across_sections(self):
        text = self.source.content.replace(
            "## Source register",
            "## Examples\n\n"
            f"- **Supported:** JP-001: Input: A · Result: saved. {self.ref}\n"
            f"- **Supported:** JP-002: Input: B · Result: rejected. {self.ref}\n\n"
            "## Boundaries\n\n"
            f"- **Supported:** T03: Input: JP-001 · Result: restored. {self.ref}\n"
            f"- **Supported:** T04: Input: JP-002 · Result: blocked. {self.ref}\n\n"
            "## Source register",
        )
        sources = (replace(self.source, content=text),)
        first, second = self.plan.stories
        first.context_sections = second.context_sections = [
            "Details",
            "Examples",
            "Boundaries",
        ]
        first.related_story_ids = second.related_story_ids = []
        first.outcome = "JP-001 Save a record"
        second.outcome = "JP-002 T03 T04 Review examples"
        selected = _story_sources(sources, self.plan, first)[0].content
        self.assertIn("JP-001: Input: A", selected)
        self.assertIn("T03: Input: JP-001", selected)
        self.assertNotIn("JP-002", selected)
        self.assertNotIn("T04", selected)
        self.assertIsNotNone(saved_package(selected))
        second.outcome = "JP-002 T03 Review examples"
        self.assertIn("T04", _story_sources(sources, self.plan, first)[0].content)
        second.outcome = "JP-002 T03 T04 Review examples"
        first.related_story_ids = None
        self.assertIn("T04", _story_sources(sources, self.plan, first)[0].content)

    def test_large_plan_routes_aliases_but_retains_grants_and_uncertain_sections(self):
        from core.v1.services.requirements.story_scope import section_keys_for

        text = self.source.content.replace(
            "## Source register",
            (
                "## Export\n\n- **Supported:** "
                + "x" * 16000
                + "\n\n## Access\n\n- **Supported:** Permission · Role · Action\n"
                "\n## Unassigned\n\n- **Supported:** Default\n\n## Source register"
            ),
        )
        sources = (replace(self.source, content=text),)
        keys = section_keys_for(sources)
        self.assertEqual(
            keys,
            {
                "SEC1": "Details",
                "SEC2": "Export",
                "SEC3": "Access",
                "SEC4": "Unassigned",
            },
        )
        for i, row in enumerate(self.plan.stories, 1):
            row.context_sections = [f"SEC{i}"]
            row.context_statement_ids = []
        first, second = self.plan.stories
        second.exclusive_context_sections = ["SEC2", "SEC3"]
        _validate_plan(
            self.plan,
            decisions={},
            closed_context=True,
            headings=frozenset(keys.values()),
            section_keys=keys,
        )
        self.assertEqual(second.exclusive_context_sections, ["Export", "Access"])
        excerpt = _story_sources(sources, self.plan, first)[0].content
        self.assertNotIn("## Export", excerpt)
        for label in ("Details", "Access", "Unassigned", "Source register"):
            self.assertIn("## " + label, excerpt)
        second.context_sections.append("SEC99")
        self.assertEqual(_story_sources(sources, self.plan, first), sources)
        self.assertFalse(section_keys_for((self.source,)))
        self.assertFalse(section_keys_for(sources + sources))
        for heading in ("Details", "SEC1"):
            self.assertFalse(
                section_keys_for(
                    (
                        replace(
                            self.source,
                            content=text.replace("## Export", "## " + heading),
                        ),
                    )
                )
            )

    def test_colliding_short_aliases_use_full_ids_for_planner_and_writers(self):
        # These distinct statement identities both shorten to 760272.
        text = (
            self.source.content.replace(
                self.ref, "[brief.md | 00000000-0000-0000-0000-000000000001]"
            )
            .replace("First rule.", "Rule 806.")
            .replace("Second rule.", "Rule 1119.")
        )
        sources = (replace(self.source, content=text),)
        ids = stable_rule_ids(text)
        self.assertNotEqual(ids[5], ids[6])
        self.assertEqual(ids[5] % 900000, ids[6] % 900000)
        self.assertEqual(
            statement_headings(sources),
            {uid: ("Details", line) for line, uid in ids.items()},
        )
        labelled = numbered_plan_sources(sources)[0].content
        self.assertIn(f"{ids[5]}. **Supported:** Rule 806.", labelled)
        self.assertIn(f"{ids[6]}. **Supported:** Rule 1119.", labelled)
        first, second = self.plan.stories
        first.context_statement_ids = [ids[5]]
        second.context_statement_ids = [ids[6]]
        scoped = _story_sources(sources, self.plan, first)[0].content
        self.assertIn("Rule 806.", scoped)
        self.assertNotIn("Rule 1119.", scoped)
        self.assertIn("Default rule.", scoped)
        second.context_statement_ids = [760272]
        self.assertIs(_story_sources(sources, self.plan, first), sources)

    def test_writer_preserves_cited_answer_sections_even_if_owned_elsewhere(self):
        key = str(uuid4())
        text = self.source.content.replace(
            "## Source register",
            "## Deferral\n\n"
            "- **Supported:** A waiting request must be rechecked. [source 1]\n"
            f"- **Supported:** Keep the earlier record. {self.ref}\n\n"
            "## Unrelated\n\n"
            f"- **Supported:** Separate work. {self.ref}\n\n"
            "## Source register",
        )
        text += f"\n- Formal answer: [source 1] [Conversation answer | {key}]"
        first, second = self.plan.stories
        first.answer_ids = [key]
        second.context_sections.extend(["Deferral", "Unrelated"])
        source = replace(self.source, content=text)
        excerpt = _story_sources((source,), self.plan, first)[0].content
        self.assertIn("A waiting request must be rechecked.", excerpt)
        self.assertIn("Keep the earlier record.", excerpt)
        self.assertNotIn("Separate work.", excerpt)
        first.answer_ids.clear()
        self.assertNotIn(
            "A waiting request", _story_sources((source,), self.plan, first)[0].content
        )

    def test_ambiguous_full_rule_identity_keeps_complete_context(self):
        text = self.source.content.replace("Second rule.", "First rule.")
        sources = (replace(self.source, content=text),)
        self.assertEqual(stable_rule_ids(text), {})
        self.assertIs(numbered_plan_sources(sources), sources)
        self.assertIs(_story_sources(sources, self.plan, self.plan.stories[0]), sources)

    def test_writer_peers_preserve_direct_reverse_shared_and_uncertain_links(self):
        first, template = self.plan.stories
        first.related_story_ids = ["REQ-002"]
        first.outcome += " after REQ-004."
        first.answer_ids = ["A-001"]
        peers = [
            template.model_copy(
                update={
                    "requirement_id": f"REQ-{i:03d}",
                    "title": f"Capability {i}",
                    "related_story_ids": [],
                    "context_statement_ids": [],
                    **fields,
                }
            )
            for i, fields in enumerate(
                (
                    {},
                    {"related_story_ids": [first.requirement_id]},
                    {},
                    {"outcome": "Provides state for REQ-001."},
                    {"answer_ids": ["A-001"]},
                    {"context_statement_ids": [self.keys[5]]},
                    {"related_story_ids": None},
                    {},
                ),
                start=2,
            )
        ]
        self.plan.stories = [first, *peers]
        expected = {row.requirement_id: row.title for row in peers[:-1]}
        self.assertEqual(_writer_peers(self.plan, first), expected)
        peers[-1].title = "Unrelated edit"
        self.assertEqual(_writer_peers(self.plan, first), expected)
        peers[0].title = "Revised prerequisite"
        self.assertEqual(
            _writer_peers(self.plan, first),
            {**expected, "REQ-002": "Revised prerequisite"},
        )

    def test_linked_outcomes_have_independent_budgets_and_keep_full_conditions(self):
        writer, first = self.plan.stories
        other = first.model_copy(
            update={"requirement_id": "REQ-003", "outcome": "Check assignment."}
        )
        reverse = first.model_copy(
            update={
                "requirement_id": "REQ-004",
                "related_story_ids": [writer.requirement_id],
            }
        )
        self.plan.stories.extend([other, reverse])
        writer.related_story_ids = [first.requirement_id, other.requirement_id]
        full = replace(self.source, content=self.source.content + "x" * 10000)

        def peers():
            return _peer_context(
                self.plan,
                writer,
                StoryEvidence(),
                (self.source,),
                (full,),
                baseline_review=True,
                has_decisions=True,
            )

        expected = peers()
        self.assertEqual(expected[first.requirement_id], first.outcome)
        self.assertEqual(expected[other.requirement_id], other.outcome)
        self.assertEqual(expected[reverse.requirement_id], reverse.title)
        reverse.outcome = "Unrelated changes." * 500
        self.assertEqual(peers(), expected)
        first.outcome = "Require explicit approval before proceeding."
        self.assertEqual(peers(), {**expected, first.requirement_id: first.outcome})
        first.outcome *= 200
        self.assertEqual(peers(), {**expected, first.requirement_id: first.title})

    def test_shared_handoffs_keep_the_approved_rule_across_peer_rewording(self):
        source, headings = self._handoff()
        writer, owner, _ = self.plan.stories

        def peer_and_source(source):
            handoff = shared_evidence(self.plan, source.content, headings)[
                writer.requirement_id
            ]
            sources = _story_sources((source,), self.plan, writer, handoff=handoff)
            peers = _peer_context(
                self.plan,
                writer,
                handoff,
                sources,
                (source,),
                baseline_review=True,
                has_decisions=True,
            )
            return peers[owner.requirement_id], sources[0].content

        title, excerpt = peer_and_source(source)
        self.assertEqual(title, owner.title)
        self.assertIn("If eligible, continue to delivery", excerpt)
        owner.outcome += " This is the handoff to the review screen."
        self.assertEqual(peer_and_source(source), (title, excerpt))
        changed = replace(
            source,
            content=source.content.replace("If eligible", "If eligible and authorised"),
        )
        self.assertIn(
            "If eligible and authorised, continue to delivery",
            peer_and_source(changed)[1],
        )

    def test_writer_peers_keep_all_titles_on_ambiguous_or_unsettled_scope(self):
        first, second = self.plan.stories
        first.related_story_ids = second.related_story_ids = []
        second.context_statement_ids = []
        self.assertEqual(_writer_peers(self.plan, first), {})
        for target, key, value in (
            (first, "related_story_ids", None),
            (first, "related_story_ids", [first.requirement_id]),
            (first, "related_story_ids", ["REQ-999"]),
            (first, "unresolved_decisions", ["Which role?"]),
            (self.plan, "assumptions", ["Shared premise"]),
            (self.plan, "open_questions", ["Which system?"]),
        ):
            with self.subTest(key=key, value=value), patch.object(target, key, value):
                self.assertEqual(
                    _writer_peers(self.plan, first),
                    {second.requirement_id: second.title},
                )

    def test_blank_lines_do_not_reassign_any_rule(self):
        shifted = replace(
            self.source,
            content=self.source.content.replace("## Details", "\n\n## Details"),
        )
        index = statement_headings((shifted,))
        self.assertEqual(set(index), set(self.keys.values()))
        self.assertEqual(index[self.keys[6]], ("Details", 8))
        self.assertNotIn(
            "Second rule",
            _story_sources((shifted,), self.plan, self.plan.stories[0])[0].content,
        )
        self.assertIn(
            "First rule",
            _story_sources((shifted,), self.plan, self.plan.stories[0])[0].content,
        )

    def test_unknown_ambiguous_or_unassigned_heading_keeps_all_rows(self):
        first, second = self.plan.stories
        for ids in ([], [3], [self.keys[5], 99], [0], [-1]):
            with self.subTest(ids=ids):
                second.context_statement_ids = ids
                sources = (self.source,)
                self.assertIs(_story_sources(sources, self.plan, first), sources)
        second.context_statement_ids = [self.keys[6]]
        second.context_sections = []
        self.assertEqual(_story_sources(sources, self.plan, first), sources)

    def test_exact_markdown_heading_is_the_same_section_without_inferred_matches(self):
        first, second = self.plan.stories
        first.context_sections = ["## Details"]
        second.context_sections = ["## Details"]
        _validate_plan(
            self.plan,
            decisions={},
            closed_context=True,
            headings=frozenset({"Details"}),
        )
        self.assertEqual(first.context_sections, ["Details"])
        self.assertEqual(second.context_sections, ["Details"])
        self.assertNotIn(
            "Second rule", _story_sources((self.source,), self.plan, first)[0].content
        )
        for missing in ("## Other", "## details", "### Details"):
            second.context_sections = [missing]
            _validate_plan(
                self.plan,
                decisions={},
                closed_context=True,
                headings=frozenset({"Details"}),
            )
            self.assertEqual(
                _story_sources((self.source,), self.plan, first), (self.source,)
            )

    def test_unknown_formats_and_linked_or_unsettled_rules_are_not_numbered(self):
        for replacement in (
            "**Supported:** BR-01 Default rule.",
            "**Supported:** Permission · Reader · View · Assigned items",
            "**Assumption:** Default rule.",
            "**Open item:** Which default?",
            "Unrecognised content.",
            "**Supported:** A. " + self.ref + "\n\n## Details\n\n- **Supported:** B.",
        ):
            with self.subTest(replacement=replacement):
                text = self.source.content.replace(
                    "**Supported:** Default rule.", replacement
                )
                sources = (replace(self.source, content=text),)
                self.assertIs(numbered_plan_sources(sources), sources)
                self.assertIs(
                    _story_sources(sources, self.plan, self.plan.stories[0]), sources
                )

    def test_invisible_title_suffix_cannot_invalidate_unrelated_writers(self):
        row = self.plan.stories[0]
        scope = {row.requirement_id}
        for title in (row.title + "\u200b", "\ufeff" + row.title + " \u200b"):
            patch = StoryPlanPatch(stories=[{**row.model_dump(), "title": title}])
            with self.assertRaises(ProviderUnavailableError):
                _merge_plan(self.plan, patch, scope)
        label = "Changed\u200bCapability"
        patch = StoryPlanPatch(stories=[{**row.model_dump(), "title": label}])
        self.assertEqual(_merge_plan(self.plan, patch, scope).stories[0].title, label)

    def test_plan_patch_preserves_dependencies_and_changes_other_writer_input(self):
        first, second = self.plan.stories
        first.context_statement_ids = [self.keys[8], self.keys[5], self.keys[8]]
        _validate_plan(self.plan, decisions={}, closed_context=True)
        self.assertEqual(
            first.context_statement_ids, sorted([self.keys[5], self.keys[8]])
        )
        sources = (self.source,)
        excerpt = _story_sources(sources, self.plan, first)
        self.assertNotIn("Second rule", excerpt[0].content)
        self.assertFalse(excerpt[0].cacheable)
        update = second.model_copy(
            update={"context_statement_ids": [self.keys[7], self.keys[8]]}
        )
        revised = _merge_plan(
            self.plan, StoryPlanPatch(stories=[update]), {second.requirement_id}
        )
        self.assertFalse(_stable(second, update))
        changed = _story_sources(sources, revised, first)
        self.assertNotEqual(changed, excerpt)
        self.assertIn("Second rule", changed[0].content)
        self.assertNotIn("Default rule", changed[0].content)
        first.outcome += " after REQ-002."
        self.assertEqual(_story_sources(sources, revised, first), sources)

    async def test_writer_and_local_review_share_slice_plan_review_gets_every_row(self):
        request = AIRequest(
            "Generate requirements.",
            (
                AIMessage(
                    "user",
                    "Daily.",
                    decision_records=(("A-001", "How often?", "Daily."),),
                ),
            ),
            (self.source,),
            RequirementsBaselineOutput,
            "fixture",
            "test",
            "medium",
        )
        draft = requirements_result(self.source.artifact_id)
        other = draft.output.requirements[0].model_copy(deep=True)
        other.requirement_id = "REQ-002"
        for scenario in other.acceptance_scenarios:
            scenario.scenario_id = scenario.scenario_id.replace("REQ-001", "REQ-002")
        draft.output.requirements.append(other)
        provider = LifecycleProvider([draft])
        generate = provider.generate
        writers, reviews = {}, {}
        self.plan.stories[0].answer_ids = ["A-001"]
        self.plan.stories[0].related_story_ids = ["REQ-002"]
        self.plan.stories[1].related_story_ids = []
        labelled = numbered_plan_sources(request.sources)[0]
        compact = numbered_plan_sources(compact_sources(request.sources))[0]
        attempts = []

        async def track(sent):
            source = sent.sources[0]
            if sent.response_schema is StoryPlan:
                attempts.append(source)
                if len(attempts) == 1:
                    raise ProviderUnavailableError("provider_invalid_response")
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                self.assertIn(
                    f"{self.keys[5]}. **Supported:** First rule.", source.content
                )
                self.assertIn(
                    f"{self.keys[6]}. **Supported:** Second rule.", source.content
                )
                return replace(result, output=self.plan)
            if sent.response_schema is RequirementOutput:
                self.assertNotIn("context_statement_ids", sent.messages[-1].text)
                self.assertNotIn("related_story_ids", sent.messages[-1].text)
                owner = next(
                    s
                    for s in self.plan.stories
                    if s.requirement_id == result.output.requirement_id
                )
                for uid in owner.context_statement_ids:
                    self.assertIn(str(uid), sent.messages[-1].text)
                    self.assertIn(f"{uid}. ", source.content)
                writers[result.output.requirement_id] = source
            if sent.response_schema is ArtifactQualityReview:
                candidate = json.loads(sent.sources[-1].content)
                if "stories" in candidate:
                    self.assertEqual(source, compact)
                else:
                    reviews[candidate["requirements"][0]["requirement_id"]] = source
            return result

        provider.generate = track
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2),
            patch(
                "core.v1.services.requirements.story_generation.statement_headings",
                wraps=statement_headings,
            ) as index,
        ):
            await generate_stories(provider, request)
        index.assert_called_once_with(compact_sources(request.sources))
        self.assertEqual(attempts, [compact, labelled])
        self.assertEqual(writers, reviews)
        self.assertEqual(set(writers), {"REQ-001", "REQ-002"})
        self.assertNotIn("Second rule.", writers["REQ-001"].content)
        self.assertNotIn("First rule.", writers["REQ-002"].content)
        for source in writers.values():
            self.assertEqual(source.artifact_id, self.source.artifact_id)
            self.assertIn("Default rule.", source.content)
            self.assertIn("Shared rule.", source.content)
            self.assertIn(self.ref, source.content)
            self.assertIsNotNone(saved_package(source.content))
        self.assertEqual(
            compact_sources(request.sources)[0].content.count("**Supported:**"), 4
        )
