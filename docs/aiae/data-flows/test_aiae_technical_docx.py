import unittest
from pathlib import Path

from docx import Document


DOCX = Path(__file__).with_name("MetLife-AIAE-Technical-Data-Architecture.docx")


class TechnicalArchitectureDocxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = Document(DOCX)
        cls.paragraph_text = "\n".join(p.text for p in cls.document.paragraphs)
        cls.table_text = "\n".join(
            cell.text
            for table in cls.document.tables
            for row in table.rows
            for cell in row.cells
        )
        cls.all_text = cls.paragraph_text + "\n" + cls.table_text

    def test_contains_only_the_four_required_sections(self):
        for heading in (
            "1. Data Flow Diagram",
            "2. Entity Relationship Diagram",
            "3. Processing Flow",
            "4. Storage and Output Documentation",
        ):
            self.assertIn(heading, self.paragraph_text)
        self.assertNotIn("3. Processing Flows", self.paragraph_text)
        self.assertNotIn("Data Mapping", self.paragraph_text)
        self.assertNotIn("ARB Review", self.paragraph_text)
        self.assertNotIn("Architecture decision record", self.paragraph_text)

    def test_embeds_all_five_html_views_and_links_the_interactive_companion(self):
        self.assertIn("Interactive HTML companion", self.paragraph_text)
        for view in (
            "Data Flow view",
            "Agent Flow view",
            "ER Diagram view",
            "Processing Flow view",
            "Storage & Outputs view",
        ):
            self.assertIn(view, self.paragraph_text)
        self.assertGreaterEqual(len(self.document.inline_shapes), 6)

    def test_documents_one_dfd_without_level_labels(self):
        self.assertIn("AIAE Web Application", self.table_text)
        self.assertIn("Technical Monitoring Sources", self.table_text)
        self.assertIn("Business Outcome Database", self.table_text)
        self.assertIn("Conversation and Clarification", self.table_text)
        self.assertIn("Create System and Project", self.table_text)
        self.assertIn("Connect and Validate Repository", self.table_text)
        self.assertIn("Register system configuration", self.table_text)
        self.assertIn("Validate repository access", self.table_text)
        self.assertIn("Clarification question", self.table_text)
        self.assertIn("Clarification response", self.table_text)
        self.assertIn("Recorded outcome", self.table_text)
        self.assertIn("End-to-end flow register", self.paragraph_text)
        self.assertIn("F01", self.table_text)
        self.assertIn("Release authorization", self.table_text)
        self.assertIn("Request recommendation approval", self.table_text)
        self.assertIn("Connect Technical Monitoring", self.table_text)
        self.assertIn("Connect Business Monitoring", self.table_text)
        self.assertIn("Analyse Health and Outcomes", self.table_text)
        self.assertIn("Create Suggested Change", self.table_text)
        self.assertIn("Read logs, metrics and traces", self.table_text)
        self.assertIn("Read business outcomes", self.table_text)
        self.assertIn("Request recommendation approval", self.table_text)
        self.assertNotIn("End-to-end sequence", self.paragraph_text)
        self.assertNotIn("Level 0", self.all_text)
        self.assertNotIn("Level 1", self.all_text)

    def test_erd_has_field_types_descriptions_and_blob_storage(self):
        self.assertIn("BLOB_STORAGE", self.table_text)
        self.assertIn("ARTIFACT_OBJECTS", self.table_text)
        self.assertNotIn("MESSAGE_ARTIFACTS", self.all_text)
        self.assertIn("CHECKPOINT_BLOBS", self.table_text)
        self.assertIn("SOURCE_CATEGORIES", self.table_text)
        self.assertIn("Field", self.table_text)
        self.assertIn("Data type", self.table_text)
        self.assertIn("Description", self.table_text)
        self.assertIn("Workspace that owns the system", self.table_text)
        self.assertIn("source_category_id", self.table_text)
        self.assertIn("ingestion_method", self.table_text)
        self.assertIn("original_filename", self.table_text)
        self.assertIn("extraction_status", self.table_text)
        self.assertNotIn("MONITORING_CONNECTIONS", self.all_text)
        self.assertNotIn("WORKSPACE_MEMBERS", self.all_text)
        self.assertNotIn("SYSTEM_MEMBERS", self.all_text)
        self.assertNotIn("connection_id", self.all_text)
        self.assertNotIn("monitoring_connection_id", self.all_text)
        self.assertIn("MONITORING_OBSERVATIONS", self.all_text)
        self.assertIn("RECOMMENDATIONS", self.all_text)
        self.assertIn("RECOMMENDATION_EVIDENCE", self.all_text)
        self.assertIn("freshness_limit_minutes", self.table_text)
        self.assertIn("promoted_from_id", self.table_text)
        self.assertIn("retention_until", self.table_text)
        self.assertIn("External object storage", self.paragraph_text)
        self.assertIn("Blob stores immutable bytes only", self.table_text)
        self.assertIn("does not duplicate governed metadata", self.paragraph_text)
        for entity in (
            "ACCESS_ASSIGNMENTS",
            "SYSTEM_VERSIONS",
            "EVIDENCE_LINKS",
            "TOOL_INVOCATIONS",
            "TEST_RUNS",
            "TEST_RESULTS",
            "RELEASES",
        ):
            self.assertIn(entity, self.all_text)
        for field in (
            "working_version_id",
            "live_version_id",
            "system_version_id",
            "gate_key",
            "evidence_artifact_id",
            "approval_group_id",
            "required_role_key",
            "approver_id",
            "artifact_object_id",
            "excerpt_hash",
            "release_id",
            "immutable_bytes",
            "lifecycle_template_key",
            "is_primary",
            "parent_execution_id",
            "agent_key",
            "package_ref",
            "resolution_summary",
            "acceptance_criteria",
            "locator_type",
            "locator_value",
            "input_artifact_id",
            "output_artifact_id",
            "provider_key",
            "endpoint_ref",
            "scope_text",
            "config_artifact_id",
            "origin_message_id",
            "sequence_no",
            "decided_at",
            "workspace_id",
            "integration_id",
        ):
            self.assertIn(field, self.table_text)
        self.assertEqual(self.table_text.count("JSONB"), 2)
        self.assertIn("JSONB is limited to package-managed LangGraph checkpoint state", self.paragraph_text)
        self.assertIn("last_login_at", self.table_text)
        self.assertIn("created_by_id", self.table_text)
        self.assertIn("subject_type", self.table_text)
        self.assertIn("Serialized pending value", self.table_text)
        self.assertGreaterEqual(self.table_text.count("Serialization type"), 3)

    def test_keeps_processing_storage_and_output_content(self):
        self.assertIn("End-to-end processing architecture", self.paragraph_text)
        self.assertNotIn("Upload and context", self.paragraph_text)
        self.assertNotIn("Source category register", self.paragraph_text)
        self.assertIn("Immutable file bytes only", self.table_text)
        self.assertIn("file pointer, checksum, type, size, status and retention live once in PostgreSQL", self.table_text)
        self.assertIn("separate schema on the same PostgreSQL service", self.table_text)
        for step in (
            "Access and authenticate",
            "Authorize request",
            "Create workspace and system",
            "Connect repository and integrations",
            "Classify incoming sources",
            "Scan, extract and register",
            "Clarify and create context",
            "Context approval",
            "Define requirements and acceptance",
            "Requirements approval",
            "Design data and mappings",
            "Data design approval",
            "Design architecture and experience",
            "Solution design approval",
            "Create delivery plan and test scenarios",
            "Delivery plan approval",
            "Run governed agent work",
            "Build, review and package",
            "Code approval",
            "Test in sandbox",
            "UAT release approval",
            "Run business UAT",
            "UAT acceptance",
            "Go-live approval",
            "Deploy, verify and hand over",
            "Monitor technical health",
            "Measure business outcomes",
            "Correlate evidence and recommend change",
            "Improvement approval",
        ):
            self.assertIn(step, self.table_text)
        for control in (
            "Authorization",
            "Orchestration",
            "Tool Broker",
            "Checkpoint and resume",
            "Versioning and audit",
        ):
            self.assertIn(control, self.table_text)
        self.assertIn("File Storage (Blob)", self.table_text)
        self.assertIn("ingress-quarantine", self.table_text)
        self.assertIn("Approved project documents", self.table_text)
        self.assertIn("Test, release and handover evidence", self.table_text)
        self.assertIn("Improvement request", self.table_text)

    def test_monitoring_is_a_closed_governed_improvement_loop(self):
        for step in (
            "Monitor technical health",
            "Measure business outcomes",
            "Correlate evidence and recommend change",
            "Improvement approval",
            "Build, review and package",
        ):
            self.assertIn(step, self.table_text)
        self.assertIn("Nothing changes automatically", self.table_text)

    def test_source_processing_runs_from_intake_to_approved_context(self):
        for step in (
            "Classify incoming sources",
            "Scan, extract and register",
            "Clarify and create context",
            "Context approval",
        ):
            self.assertIn(step, self.table_text)


if __name__ == "__main__":
    unittest.main()
