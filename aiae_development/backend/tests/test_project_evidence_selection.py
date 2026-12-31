"""Verify a complete authorized inventory, scoped request receipts and transitive edits.

Use original stored artifact bytes for project boundaries and permissions. Local
replays exercise the same retrieval and lifecycle APIs used by the application.
"""

import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AISource,
    request_digest,
)
from core.v1.services.agents.runtime.evidence_scope import (
    bind_evidence_selection,
    source_context_selection,
)
from core.v1.services.agents.runtime.schemas import GroundedChatOutput
from core.v1.services.context import context_chat_service as chat
from core.v1.services.data_design.field_identity import source_field_id
from core.v1.services.lifecycle.api_contract import endpoint_projection
from core.v1.services.lifecycle.dependency_graph import permission_key
from core.v1.services.lifecycle.evidence_index import ProjectReferences, index_source
from core.v1.services.lifecycle.evidence_query import query_passages
from core.v1.services.lifecycle.item_impact import item_impact
from tests.agent_stream_fakes import MemoryArtifactStorage
from utils.v1.enum import ArtifactScanStatus, ArtifactStorageStatus


class ProjectEvidenceSelectionTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.version, self.system, self.storage = (
            uuid4(),
            uuid4(),
            MemoryArtifactStorage(),
        )
        self.readable = {}
        actor = "Reviewer"
        self.permission = permission_key(actor, "Release")
        self.source_id = uuid4()
        ctx = (
            "# Context Package\n\n## Permissions\n\n"
            f"- **Supported:** Permission · {actor} · Release · assigned records "
            f"· REQ-001 [Brief | {self.source_id}]\n\n## Source register\n"
            f"- Source: [Brief | {self.source_id}]"
        )
        self.context = await self.index("context_package", ctx)
        self.story = await self.index(
            "requirement_baseline",
            (
                "# Requirement Story Baseline\n"
                "## REQ-001 · Release\n"
                "- **Type:** functional\n"
                "Allow releases.\n"
                "## REQ-002 · Handoff\n"
                "- **Type:** functional\n"
                "Use REQ-001 before handoff.\n"
                "## REQ-003 · Clock\n"
                "- **Type:** functional\n"
                "Time display only.\n"
                "## REQ-004 · Extra condition\n"
                "- **Type:** functional\n"
                "Except after permission withdrawal, which prohibits writing.\n"
            ),
        )
        self.flow = await self.index(
            "data_flow_design",
            {
                "steps": [
                    {
                        "step_id": "STEP-001",
                        "name": "Release",
                        "requirement_ids": ["REQ-002"],
                    }
                ]
            },
        )
        self.screens = await self.index(
            "html_prototype",
            {
                "plan": {
                    "screens": [
                        {
                            "screen_id": "SCR-001",
                            "interactions": [{"flow_step_ids": ["STEP-001"]}],
                        }
                    ]
                }
            },
        )
        self.cases = await self.index(
            "test_case_baseline", "## TC-001 · Test release\nVerify REQ-002.\n"
        )
        self.inputs = (self.context, self.story, self.flow, self.screens, self.cases)

    async def index(self, kind, text):
        text = text if isinstance(text, str) else json.dumps(text)
        source = AISource(
            uuid4(),
            kind,
            kind,
            "text/markdown" if text.startswith("#") else "application/json",
            text,
        )
        checksum = hashlib.sha256(text.encode()).hexdigest()
        obj = SimpleNamespace(
            id=uuid4(),
            checksum_sha256=checksum,
            size_bytes=len(text.encode()),
            storage_status=ArtifactStorageStatus.AVAILABLE,
            raw=text.encode(),
        )
        record = SimpleNamespace(
            id=source.artifact_id,
            kind=kind,
            introduced_in_version_id=self.version,
            system_id=self.system,
            scan_status=ArtifactScanStatus.CLEAN,
            file_extension=".md" if text.startswith("#") else ".json",
            original_filename=kind,
        )
        self.readable[kind] = record, obj
        return await index_source(self.storage, self.version, source, obj.id, checksum)

    async def test_permission_reaches_every_consumer_and_incomplete_graph_widens(self):
        project = ProjectReferences.bind(self.inputs)
        affected = project.impact({self.permission})
        self.assertFalse(affected.widened)
        self.assertEqual(
            affected.owners,
            {self.permission, "REQ-001", "REQ-002", "STEP-001", "SCR-001", "TC-001"},
        )
        disputed = await self.index(
            "data_flow_design",
            {"steps": [{"step_id": "STEP-001", "requirement_ids": ["REQ-098"]}]},
        )
        bad = ProjectReferences.bind(
            (self.context, self.story, disputed, self.screens, self.cases)
        ).impact({self.permission})
        self.assertTrue(bad.widened)
        self.assertIn("REQ-003", bad.owners)
        self.assertTrue(project.impact({"REQ-999"}).widened)
        self.version = uuid4()
        other = await self.index("requirement_baseline", self.story.content)
        self.assertIsNone(ProjectReferences.bind((self.context, other)))

    async def test_affected_item_preview_preserves_every_approval_and_current_object(
        self,
    ):
        approved = [
            {"kind": s.category, "artifact_id": s.artifact_id, "revision": 1}
            for s in self.inputs[1:]
        ]
        session = AsyncMock()
        session.get.return_value = self.readable["context_package"][0]
        with (
            patch(
                "core.v1.services.lifecycle.item_impact.latest_artifact_objects",
                return_value=self.readable,
            ),
            patch.object(
                chat.ArtifactEvidenceService,
                "read_verified",
                side_effect=lambda _, stored: stored.raw,
            ),
        ):
            out = await item_impact(
                session,
                self.storage,
                self.system,
                self.version,
                self.context.artifact_id,
                self.permission,
                approved,
            )
            self.assertEqual(
                [row["kind"] for row in out], [row["kind"] for row in approved]
            )
            self.assertEqual(out[-1]["item_ids"], ["TC-001"])
            self.readable["html_prototype"][0].scan_status = ArtifactScanStatus.REJECTED
            wider = await item_impact(
                session,
                self.storage,
                self.system,
                self.version,
                self.context.artifact_id,
                self.permission,
                approved,
            )
            self.assertTrue(
                all(r["verification_scope"] == "whole_stage" for r in wider)
            )

    async def test_request_receipt_preserves_scope_for_retry(
        self,
    ):
        request = AIRequest(
            "Draft",
            (),
            (self.story, self.flow),
            GroundedChatOutput,
            "model",
            "v1",
            "low",
        )
        selected = bind_evidence_selection(
            request, self.inputs, targets={"REQ-002"}, reason="linked_review"
        )
        scope = selected.evidence_selection
        self.assertTrue(scope.matches(request.sources))
        self.assertEqual(scope.trace_summary()["evidence_excluded_count"], 3)
        self.assertEqual(json.loads(json.dumps(scope.record())), scope.record())
        self.assertNotIn("withdrawal", json.dumps(scope.record()))
        altered = replace(selected, sources=(self.story,))
        self.assertFalse(scope.matches(altered.sources))
        self.assertNotEqual(
            request_digest(altered, None), request_digest(selected, None)
        )
        self.assertEqual(altered.evidence_selection.reason, "selection_changed")
        decision = AIMessage("user", "Release for permitted staff only")
        decided = bind_evidence_selection(
            replace(request, messages=(decision,)), self.inputs, decisions=(decision,)
        )
        decision_rows = decided.evidence_selection.record()["decisions"]
        self.assertEqual([row["state"] for row in decision_rows], ["included"])
        omitted = replace(decided, messages=())
        self.assertEqual(
            omitted.evidence_selection.record()["decisions"][0]["state"],
            "outside_assignment",
        )
        self.assertNotEqual(
            omitted.evidence_selection.identity, decided.evidence_selection.identity
        )
        self.assertTrue(scope.selected[0].locations)
        self.assertEqual(
            altered.evidence_selection.selected[0].locations,
            scope.selected[0].locations,
        )
        candidate = AISource(
            uuid4(), "candidate", "review_candidate", "text/plain", "Review this item"
        )
        appended = replace(selected, sources=(*selected.sources, candidate))
        self.assertEqual(
            appended.evidence_selection.selected[0].locations,
            scope.selected[0].locations,
        )
        replacement = replace(self.story, content=self.story.content + "Changed guard")
        changed = replace(selected, sources=(replacement, self.flow))
        self.assertFalse(changed.evidence_selection.selected[0].locations)
        different_project = replace(
            self.story,
            evidence_index=self.story.evidence_index.model_copy(
                update={"version": uuid4()}
            ),
        )
        with self.assertRaisesRegex(ValueError, "different project version"):
            replace(selected, sources=(different_project, self.flow))
        with self.assertRaisesRegex(ValueError, "different project version"):
            replace(selected, sources=(self.story, different_project, self.flow))
        self.assertIsNone(
            bind_evidence_selection(
                request, self.inputs, version=uuid4()
            ).evidence_selection
        )

    async def test_context_chat_retrieves_the_original_guarded_sections(self):
        stored = self.readable["requirement_baseline"]
        session = AsyncMock()
        session.scalar.return_value = 9
        with (
            patch.object(
                chat.gemini_config,
                "GEMINI_SCOPED_RETRIEVAL",
                {f"{self.system}:9:context_chat"},
            ),
            patch.object(
                chat,
                "latest_artifact_objects",
                return_value={"requirement_baseline": stored},
            ),
            patch.object(
                chat.ArtifactEvidenceService,
                "read_verified",
                return_value=stored[1].raw,
            ),
        ):
            result, _ = await chat._lifecycle_sources(
                session,
                self.storage,
                self.system,
                self.version,
                (("requirement_baseline", self.story.artifact_id),),
                query="What does REQ-002 require?",
                budget=50_000,
            )
        excerpt = result[0]
        self.assertIn("after permission withdrawal", excerpt.content)
        self.assertIn("## REQ-001", excerpt.content)
        self.assertNotIn("Time display only", excerpt.content)
        ctx = SimpleNamespace(
            system_version_id=self.version, object_identities=(), sources_skipped=()
        )
        request = AIRequest("Answer", (), result, GroundedChatOutput, "x", "v1", "low")
        receipt = source_context_selection(request, ctx).evidence_selection
        self.assertEqual(receipt.inventory[0].source_hash, stored[1].checksum_sha256)
        self.assertTrue(receipt.selected[0].locations)
        self.assertEqual(
            query_passages(self.story, "show complete requirements", 60).reason,
            "unresolved_scope",
        )
        self.assertEqual(
            query_passages(self.story, "What is REQ-099?", 80).locations, ()
        )

    async def test_partial_query_cannot_hide_a_missing_target(self):
        question = "Compare REQ-002 to REQ-099"
        result = query_passages(self.story, question, 50_000)
        self.assertEqual(result.reason, "unresolved_target")
        self.assertEqual(result.content, self.story.content)
        self.assertEqual(query_passages(self.story, question, 80).locations, ())

    async def test_query_keeps_implicit_denials_and_setup_dependencies(self):
        cases = await self.index(
            "test_case_baseline",
            "# Test cases\n"
            "## TC-001 · Submit\nSet up TC-002 before submission.\n"
            "## TC-002 · Setup\nCreate a record.\n"
            "## TC-003 · On leave\nEditors must not submit while on leave.\n"
            "## TC-004 · Color\nThe heading is blue.\n",
        )
        excerpt = query_passages(cases, "Explain TC-001", 50_000)
        self.assertIn("Create a record", excerpt.content)
        self.assertIn("must not submit", excerpt.content)
        self.assertNotIn("heading is blue", excerpt.content)

    async def test_query_retains_access_controls_and_nested_records(self):
        design = await self.index(
            "data_flow_design",
            {
                "workflows": [
                    {"workflow_id": "WF-001", "steps": [{"step_id": "STEP-001"}]},
                    {"workflow_id": "WF-002", "access_rule": "admin"},
                    {"workflow_id": "WF-003", "name": "Colors"},
                ]
            },
        )
        excerpt = query_passages(design, "Explain WF-001", 50_000)
        self.assertIn("admin", excerpt.content)
        self.assertIn("STEP-001", excerpt.content)
        self.assertNotIn("Colors", excerpt.content)
        nested = query_passages(design, "Explain STEP-001", 50_000)
        self.assertIn("STEP-001", nested.content)
        self.assertIn("WF-001", nested.content)
        self.assertNotIn("Colors", nested.content)

    async def test_field_transform_binding_uses_exact_input_identity(self):
        source = await self.index(
            "data_source_catalog",
            {"sources": [{"source_id": "SRC-001", "fields": [{"name": "ZIP id"}]}]},
        )
        mapping = await self.index(
            "data_mapping_feasibility",
            {
                "mappings": [
                    {
                        "mapping_id": "MAP-001",
                        "source_id": "SRC-001",
                        "source_field": "ZIP id",
                    }
                ]
            },
        )
        affected = ProjectReferences.bind((source, mapping)).impact(
            {source_field_id("SRC-001", "ZIP id")}
        )
        self.assertEqual(
            affected.owners, {source_field_id("SRC-001", "ZIP id"), "MAP-001"}
        )

    async def test_endpoint_resolves_local_refs_and_keeps_denied_responses(self):
        from core.v1.services.context.source_extractors import label_untrusted_text

        authorization = {"type": "apiKey", "in": "header", "name": "X-Session"}
        body = {
            "openapi": "3.1.0",
            "security": [{"staff": []}],
            "paths": {
                "/records": {
                    "parameters": [{"name": "region", "in": "query", "required": True}],
                    "get": {
                        "responses": {
                            "200": {
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "$ref": "#/components/schemas/Record"
                                        }
                                    }
                                }
                            },
                            "403": {"$ref": "#/components/responses/Denied"},
                        }
                    },
                    "post": {"responses": {"503": {"description": "unrelated call"}}},
                },
                "/health": {
                    "get": {"responses": {"200": {"description": "other endpoint"}}}
                },
            },
            "components": {
                "schemas": {
                    "Record": {
                        "type": "object",
                        "properties": {
                            "parent": {"$ref": "#/components/schemas/Record"}
                        },
                    },
                    "Unused": {"type": "string"},
                },
                "securitySchemes": {"staff": authorization},
                "responses": {
                    "Denied": {"description": "Deny outside the legal region"}
                },
            },
        }

        def contract(obj):
            return AISource(
                uuid4(),
                "api.json",
                "api_contract",
                "text/plain",
                label_untrusted_text(json.dumps(obj, indent=2)),
            )

        source = contract(body)
        output = endpoint_projection(source, "Explain GET /records")
        self.assertIn("BEGIN SOURCE DATA", output.content)
        self.assertIn("Deny outside", output.content)
        self.assertIn("X-Session", output.content)
        self.assertIn("region", output.content)
        self.assertIn("#/components/schemas/Record", output.content)
        self.assertNotIn("/health", output.content)
        self.assertNotIn("Unused", output.content)
        self.assertIn("/paths/~1records/get", output.locations)
        self.assertIn("/components/responses/Denied", output.locations)
        body["components"]["responses"]["Denied"] = {
            "$ref": "https://remote.invalid/rules"
        }
        unresolved = contract(body)
        self.assertIs(
            endpoint_projection(unresolved, "Explain GET /records"), unresolved
        )

    async def test_normal_chat_keeps_required_schema_fields_and_conflicting_conditions(
        self,
    ):
        from config.v1.metiq_config import GeminiConfig
        from core.v1.services.context.large_source_evidence import LargeSourceEvidence
        from core.v1.services.context.source_context_builder import (
            SourceContext,
            SourceObjectIdentity,
        )
        from core.v1.services.context.source_extractors import label_untrusted_text
        from utils.v1.enum import ArtifactClassification

        schema = {
            "type": "object",
            "required": ["lead_ref"],
            "properties": {
                "lead_ref": {"type": "string", "minLength": 1},
                "account": {"$ref": "#/$defs/Allowed"},
                "unused": {"type": "string", "description": "Unrelated field." * 100},
            },
            "$defs": {"Allowed": {"type": "integer", "minimum": 1}},
        }
        raw = json.dumps(schema, indent=2)
        upload = AISource(
            uuid4(),
            "contract.json",
            "api_contract",
            "text/plain",
            label_untrusted_text(raw),
        )
        obj = SourceObjectIdentity(
            upload.artifact_id, uuid4(), hashlib.sha256(raw.encode()).hexdigest()
        )
        context = SourceContext(
            self.version,
            "state",
            (upload.artifact_id,),
            (upload,),
            (),
            (),
            ArtifactClassification.INTERNAL,
            (obj,),
        )
        provider = AsyncMock()
        cfg = GeminiConfig(_env_file=None)
        prepared = await LargeSourceEvidence.prepare(
            context,
            provider,
            self.storage,
            cfg,
            purpose="context_chat",
            focus="Explain #/properties/account",
            narrow_api=True,
        )
        selected = prepared.sources[0]
        self.assertIn("lead_ref", selected.content)
        self.assertIn("minimum", selected.content)
        self.assertNotIn("unused", selected.content)
        req = AIRequest(
            "Answer", (), prepared.sources, GroundedChatOutput, "x", "v1", "low"
        )
        receipt = source_context_selection(req, prepared).evidence_selection
        self.assertEqual(
            set(receipt.selected[0].locations),
            {"/properties/lead_ref", "/properties/account", "/$defs/Allowed"},
        )
        provider.generate.assert_not_awaited()
        wider = replace(
            upload,
            content=label_untrusted_text(
                json.dumps(schema | {"dependentRequired": {"account": ["unused"]}})
            ),
        )
        self.assertIs(endpoint_projection(wider, "Explain #/properties/account"), wider)
        original = await LargeSourceEvidence.prepare(
            context, provider, self.storage, cfg, purpose="context_package"
        )
        self.assertEqual(original.sources[0].content, upload.content)

    async def test_review_reuse_accepts_only_unassigned_catalog_changes(self):
        from core.v1.services.context.source_context_builder import SourceObjectIdentity
        from core.v1.services.lifecycle.source_manifest import project_manifest
        from utils.v1.enum import ArtifactClassification

        linked = self.story
        receipt_id = linked.evidence_index.object_id
        identity = SourceObjectIdentity(
            linked.artifact_id, receipt_id, linked.evidence_index.content_hash
        )
        meta = SimpleNamespace(
            artifact_id=linked.artifact_id,
            category=linked.category,
            object_id=receipt_id,
            checksum_sha256=identity.checksum_sha256,
            classification=ArtifactClassification.INTERNAL,
            superseded=False,
            scan_status=ArtifactScanStatus.CLEAN,
            storage_status=ArtifactStorageStatus.AVAILABLE,
        )
        request = AIRequest(
            "Answer", (), (linked,), GroundedChatOutput, "m", "v1", "low"
        )

        def selection(rows, project=None):
            manifest = project_manifest(project or self.system, self.version, rows)
            context = SimpleNamespace(
                system_version_id=self.version,
                sources_skipped=(),
                object_identities=(identity,),
                project_source_manifest=manifest,
            )
            return source_context_selection(request, context).evidence_selection

        original = selection([meta]).record()
        outside = SimpleNamespace(**(vars(meta) | {"artifact_id": uuid4()}))
        current = selection([meta, outside])
        self.assertTrue(current.matches_record(original))
        self.assertTrue(
            current.matches_record(json.loads(json.dumps(current.record())))
        )
        self.assertFalse(selection([meta], uuid4()).matches_record(original))
        self.assertFalse(current.matches_record(original | {"policy": -1}))
        self.assertFalse(current.matches_record(original | {"version": str(uuid4())}))
        self.assertFalse(
            current.matches_record(
                {
                    key: val
                    for key, val in original.items()
                    if key != "project_source_inventory"
                }
            )
        )
        meta.scan_status = ArtifactScanStatus.REJECTED
        self.assertFalse(selection([meta]).matches_record(original))
        meta.scan_status = ArtifactScanStatus.CLEAN
        meta.object_id = uuid4()
        self.assertFalse(selection([meta]).matches_record(original))
        corrupted = json.loads(json.dumps(original))
        corrupted["project_source_inventory"]["sources"][0]["scan"] = "rejected"
        self.assertFalse(current.matches_record(corrupted))
