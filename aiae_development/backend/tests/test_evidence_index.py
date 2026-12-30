"""Check project-scoped index recovery and its effect on prompt evidence."""

import hashlib
import unittest
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource, source_identity
from core.v1.services.data_design.schemas import RecordWrite
from core.v1.services.lifecycle import evidence_index
from core.v1.services.requirements.baseline_contract import scope_scenarios
from core.v1.services.requirements.case_design import case_design_sources
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.test_case_scope import designs, sources


class EvidenceIndexTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.storage = MemoryArtifactStorage()
        self.version = uuid4()
        self.obj = uuid4()
        self.baseline = AISource(
            uuid4(),
            "requirements",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n"
            "## REQ-001 · Intake\n- **Type:** functional\n- REQ-002\n"
            "### Acceptance scenarios\n### REQ-001-SC-01 · Positive · Intake\n"
            "## REQ-002 · Check\n- **Type:** functional\n"
            "### Acceptance scenarios\n### REQ-002-SC-01 · Boundary · Limit\n"
            "- **Given:** A threshold of 0.60\n"
            "## REQ-003 · Authority\n- **Type:** control\n"
            "### Acceptance scenarios\n### REQ-003-SC-01 · Permission · Access\n"
            "- **Then:** 拒否\n## Exclusions\n- No external requests\n",
        )

    async def index(self, source):
        return await evidence_index.index_source(
            self.storage,
            self.version,
            source,
            self.obj,
            hashlib.sha256(source.content.encode()).hexdigest(),
        )

    async def test_reuse_is_private_and_exact(self):
        first = await self.index(self.baseline)
        with patch.object(evidence_index, "_build", side_effect=AssertionError):
            reused = await self.index(self.baseline)
        self.assertEqual(first.evidence_index, reused.evidence_index)
        self.assertEqual(source_identity(self.baseline), source_identity(reused))
        self.assertEqual(len(self.storage.values), 1)
        self.version = uuid4()
        await self.index(self.baseline)
        self.obj = uuid4()
        await self.index(self.baseline)
        self.assertEqual(len(self.storage.values), 3)

    async def test_bad_cache_and_changed_copy_use_authoritative_text(self):
        source = await self.index(self.baseline)
        key = next(iter(self.storage.values))
        self.storage.values[key] = b'{"index":{}}'
        self.assertEqual(
            (await self.index(self.baseline)).evidence_index, source.evidence_index
        )
        for item in (
            source,
            replace(source, content=source.content.replace("0.60", "0.70")),
        ):
            without = replace(item, evidence_index=None)
            self.assertEqual(
                scope_scenarios((item,), {"REQ-001"}, assigned={"REQ-001-SC-01"}),
                scope_scenarios((without,), {"REQ-001"}, assigned={"REQ-001-SC-01"}),
            )

    async def test_mapping_lookup_preserves_complete_context(self):
        raw = sources(*designs())
        indexed = tuple([await self.index(source) for source in raw])
        self.assertEqual(
            indexed[1].evidence_index.positions("feature_feasibility", {"REQ-002"}), {1}
        )
        self.assertEqual(
            case_design_sources(raw, {"REQ-001"}),
            case_design_sources(indexed, {"REQ-001"}),
        )

    async def test_project_linkage_tracks_writes_and_checks_every_version(self):
        flow, mapping, model = designs()
        flow.steps[0].record_writes = [
            RecordWrite(
                entity_id="ENT-002", operation="update", fields=["unrelated_label"]
            )
        ]
        raw = sources(flow, mapping, model)
        indexed = tuple([await self.index(source) for source in raw])
        project = evidence_index.ProjectReferences.bind(indexed)
        self.assertEqual(
            project.positions("data_flow_design", "scenario_paths", {"REQ-001"}), {0}
        )
        projected = case_design_sources(indexed, {"REQ-001"})
        self.assertIn("MAP-002", projected[1].content)
        self.assertIn("unrelated_label", projected[2].content)
        self.assertEqual(projected, case_design_sources(raw, {"REQ-001"}))
        self.version = uuid4()
        for changed in (
            await self.index(raw[0]),
            replace(indexed[0], artifact_id=uuid4()),
            replace(indexed[0], content=indexed[0].content + " "),
        ):
            mixed = (changed, *indexed[1:])
            self.assertIsNone(evidence_index.ProjectReferences.bind(mixed))
            self.assertIs(case_design_sources(mixed, {"REQ-001"}), mixed)

    async def test_partial_path_index_cannot_hide_a_second_scenario(self):
        graph, mapping, model = designs()
        graph.scenario_paths.append(
            graph.scenario_paths[0].model_copy(update={"scenario_id": "REQ-001-SC-02"})
        )
        raw = sources(graph, mapping, model)
        indexed = tuple([await self.index(source) for source in raw])
        index = indexed[0].evidence_index
        refs = dict(index.references)
        refs["REQ-001"] = tuple(
            p for p in refs["REQ-001"] if "/scenario_paths/2/" not in p
        )
        partial = replace(
            indexed[0], evidence_index=index.model_copy(update={"references": refs})
        )
        self.assertEqual(
            case_design_sources((partial, *indexed[1:]), {"REQ-001"}),
            case_design_sources(raw, {"REQ-001"}),
        )
