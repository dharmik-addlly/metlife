from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from docx import Document


ROOT = Path(__file__).resolve().parent
DOCX = ROOT / "MetLife-AIAE-India-Capability-Dependency-Delivery-Assessment.docx"
VISUALS = ROOT / "assessment-visuals.html"


def all_text(document: Document) -> str:
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


def test_docx_follows_the_four_requested_assessment_points():
    assert DOCX.exists(), f"Missing generated document: {DOCX}"
    document = Document(DOCX)
    text = all_text(document)

    required = [
        "Contents",
        "1. Capability Coverage and Current Progress",
        "2. India Fitment and Reuse",
        "3. Dependencies and Responsibilities",
        "4. Pilot Acceptance and Next Steps",
        "Evidence and discovery status",
        "India lead-nurturing prototype",
        "First India response sheet",
        "India lead sources",
        "India data fields available for lead nurturing",
        "Propensity model inputs and outputs",
        "Existing journeys and campaigns",
        "Available channels and campaign tools",
        "Messaging, consent and contact controls",
        "Reporting, outcomes and lead revival",
        "select, personalise, route, contact or measure a lead",
        "business meaning, format, sample value, completeness",
        "score or band output columns",
        "batch schedule",
        "entry and exit rules",
        "delivery and response data",
        "outcome codes",
        "opt-out fields",
        "report fields",
        "Waiting for India",
        "Waiting for India's response in the questionnaire 2 sheet",
        "Current India design",
        "PMLI overlap and incremental value",
        "Japan lead-nurturing reuse for India",
        "India lead-nurturing development",
        "starts only after the Japan POC validates AIAE",
        "Ownership and support model",
        "Japan POC AIAE validation",
        "India lead-nurturing development and UAT",
        "Monitoring and approved improvements",
        "AIAE system prototype",
        "India lead-nurturing prototype",
        "Monitoring and sign-off evidence",
        "The technical and business sign-off sheet is ready.",
        "The AIAE UAT sheet is still in progress.",
        "Pilot testing and sign-off workbook",
        "MetLife-AIAE@07*",
        "metlife-aiae.addlly.ai/MetLife-India-Lead-Nurturing.html",
    ]
    for phrase in required:
        assert phrase in text, f"Missing required phrase: {phrase}"

    banned = [
        "Executive decision view",
        "Track 1:",
        "Track 2:",
        "AIAE system build is in progress",
        "India requirements are complete",
        "India architecture is approved",
        "production-ready",
        "Live table of contents",
        "Open in Word to refresh page numbers",
        "Maturity interpretation",
        "Japan-to-India technical reuse",
        "Operating Model & Delivery Ownership",
        "Business UAT and acceptance",
        "Monitoring and controlled improvement",
        "Iteration 1",
        "Iteration 2",
        "prototype Iteration",
        "India sources and available data fields",
        "Dependency register",
    ]
    lowered = text.lower()
    for phrase in banned:
        assert phrase.lower() not in lowered, f"Outdated or misleading wording present: {phrase}"

    assert 7 <= len(document.tables) <= 8, "Keep only the tables needed for decisions and actions"
    assert len(document.tables[0].columns) == 3, "Contents needs a dedicated center gutter"
    assert not document.tables[0].cell(0, 1).text.strip(), "Contents gutter must remain empty"
    assert 950 <= len(text.split()) <= 2000, "Document should stay concise and presentation-ready"

    long_paragraphs = [
        " ".join(p.text.split())
        for p in document.paragraphs
        if len(" ".join(p.text.split())) >= 80
    ]
    duplicates = [value for value, count in Counter(long_paragraphs).items() if count > 1]
    assert not duplicates, f"Repeated narrative paragraphs found: {duplicates}"

    with ZipFile(DOCX) as archive:
        names = archive.namelist()
        media = [name for name in names if name.startswith("word/media/")]
        rels = archive.read("word/_rels/document.xml.rels").decode("utf-8")
        xml = archive.read("word/document.xml").decode("utf-8")
        settings = archive.read("word/settings.xml").decode("utf-8")
        image_widths = {
            name: int.from_bytes(archive.read(name)[16:20], "big")
            for name in media
            if name.lower().endswith(".png")
        }

    assert len(media) == 5, "Expected the four assessment visuals plus the document header"
    assert all(width >= 4800 for width in image_widths.values()), "Embedded visuals must use high-resolution source images"
    assert "doNotAutoCompressPictures" in settings, "Word picture compression must be disabled"
    assert 'defaultImageDpi w14:val="330"' in settings, "Word must preserve a high default image DPI"
    assert 'w:orient="landscape"' in xml, "Ownership matrix should have a readable landscape page"
    assert "docs.google.com/spreadsheets" in rels, "Pilot sign-off workbook link is missing"
    assert "staging.addlly.ai/metlife-lead-nurture-aiae" in rels, "AIAE prototype link is missing"
    assert "metlife-aiae.addlly.ai/MetLife-India-Lead-Nurturing.html" in rels, "India prototype link is missing"
    assert "metlife.addlly.ai" in rels, "Japan reference link is missing"

    ownership_tables = [
        table
        for table in document.tables
        if any(cell.text == "Business Product Owner" for row in table.rows for cell in row.cells)
    ]
    assert len(ownership_tables) == 1, "Expected one editable ownership and support table"
    ownership_text = "\n".join(
        cell.text for row in ownership_tables[0].rows for cell in row.cells
    )
    for phrase in [
        "Regional",
        "India",
        "Addlly",
        "Enablement / Project Lead",
        "Architecture Lead",
        "Data Lead",
        "Solutioning Lead",
        "AIAE System Owner",
    ]:
        assert phrase in ownership_text, f"Editable ownership table is missing: {phrase}"

    visuals = VISUALS.read_text(encoding="utf-8")
    for phrase in [
        'id="overlap"',
        'id="overlap-portrait"',
        "PMLI, Japan Lead Nurturing and AIAE Value",
        "What Japan lead nurturing has",
        "What PMLI has today",
        "Where they overlap",
        "How AIAE adds value",
        "Priority-led journey routing",
        "Face-to-face consultation",
        "Dormant-lead revival",
        "Batch propensity scores",
        "Manual lead handling",
        "Use the PMLI score as an input",
        "Use PMLI propensity score",
        "Reuse the journey structure",
        "Keep human approval",
        "Connect work from requirement to result",
        "Improve continuously using technical health and business results",
        "Continuous improvement loop",
        "AIAE reviews logs, traces and failures together with journey delivery, responses, consultations and revival results.",
        "It suggests an improvement, then sends the change for human approval before build and testing.",
        "Current boundary",
        "This value is expected after AIAE is built and validated through the Japan POC.",
        "Waiting for India response",
        "The questionnaire 2 sheet will confirm the information needed to continue.",
        "Development sequence",
        "Sources & data",
        "Priority journeys",
        "Channels & campaigns",
        "AIAE development",
        "Japan POC validation",
        "development starts only after the Japan POC validates AIAE",
        "Build AIAE for the Japan POC",
        "Test and validate AIAE",
        "Develop and test India lead nurturing",
    ]:
        assert phrase in visuals, f"Overlap visual is missing: {phrase}"
    assert "PMLI India position and action" not in visuals
    assert "Japan-to-India Lead-Nurturing Reuse and AIAE Value" not in visuals
    assert "Practical fit" not in visuals
    assert "Japan POC build and test" not in visuals
    assert "Link versions, tests, approvals and measured improvements" not in visuals
    assert "Prepare clearer advisor handoffs and record outcomes" not in visuals
    for phrase in [
        "Genuine incremental value for PMLI India",
        "Reduce manual coordination",
        "Make handling more consistent",
        "Give advisors clearer handoffs",
        "Show which journeys are working",
        "AIAE does not replace the PMLI propensity model or human decisions.",
    ]:
        assert phrase not in visuals, f"Overlap visual still includes removed item: {phrase}"
    for phrase in [
        'id="reuse-detail"',
        'id="reuse-detail-portrait"',
        "Japan Lead-Nurturing Reusability for India",
        "Reusable lead-nurturing journeys",
        "Face-to-face consultation",
        "Dormant-lead revival",
        "Reusable lead-nurturing agent roles",
        "Identity &amp; Data Mapping",
        "Priority Scoring",
        "Persona &amp; Journey Strategy",
        "Writer &amp; Outreach",
        "Intent",
        "Dormancy",
        "Optional human decisions",
        "Dormant-revival approval",
        "Content approval",
        "Approve",
        "Request changes",
        "Confirm after India inputs",
        "Available data &amp; propensity fields",
        "Priority journeys",
        "Channels &amp; campaign tools",
        "Consent &amp; contact rules",
        "Lead ownership &amp; outcomes",
        "Named owners and optional reviewers",
        "Not reused from Japan",
        "India's response in the questionnaire 2 sheet is needed to confirm local data, journeys, channels and optional reviews, and align this reuse view.",
    ]:
        assert phrase in visuals, f"Reuse visual is missing: {phrase}"
    reuse_visual = visuals.split('<section id="reuse-detail"', 1)[1].split('<section id="ownership"', 1)[0]
    for phrase in [
        "Advisor handoff and return-to-nurture",
        "Intent &amp; Advisor Handoff",
        "Dormancy &amp; Monitoring",
        "Journey &amp; rule approval",
        "Test &amp; UAT approval",
        "Release &amp; handover approval",
        "Improvement &amp; change approval",
        "Content review",
        "Compliance approval",
    ]:
        assert phrase not in reuse_visual, f"Reuse visual still includes removed item: {phrase}"
    assert "Requirements and delivery" not in visuals, "Keep the reuse matrix focused on lead nurturing"
    for phrase in [
        "Priority Scoring Agent",
        "Identity, Persona and Strategy Agents",
        "Writer and Outreach Agents",
        "Intent and Handoff Agents",
        "Dormancy and Monitoring Agents",
    ]:
        assert phrase not in visuals, f"Keep incremental value in plain business language: {phrase}"
    assert "Iteration 1" not in visuals and "Iteration 2" not in visuals


if __name__ == "__main__":
    test_docx_follows_the_four_requested_assessment_points()
    print("PASS: four-point capability, dependency and delivery assessment DOCX")
