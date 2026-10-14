import re
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DOCX = ROOT / "MetLife-AIAE-India-Capability-Fitment-Pilot-Readiness.docx"


class ReadinessDocxTests(unittest.TestCase):
    def test_docx_contains_required_sections_and_logo(self):
        with zipfile.ZipFile(DOCX) as archive:
            document = archive.read("word/document.xml").decode("utf-8")
            text = " ".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", document))
            for heading in (
                "Executive decision view",
                "Current activity status",
                "Capability coverage and current progress",
                "India fitment and reuse",
                "Dependencies and responsibilities",
                "Pilot acceptance",
                "Actions and decisions",
                "Evidence used",
            ):
                self.assertIn(heading, text)
            self.assertIn("Do not authorize a live pilot yet", text)
            self.assertTrue(any(name.startswith("word/media/") for name in archive.namelist()))

    def test_docx_is_an_editable_assessment_not_a_screenshot_pack(self):
        with zipfile.ZipFile(DOCX) as archive:
            document = archive.read("word/document.xml").decode("utf-8")
            self.assertGreaterEqual(document.count("<w:tbl>"), 7)
            self.assertLessEqual(len([n for n in archive.namelist() if n.startswith("word/media/")]), 2)


if __name__ == "__main__":
    unittest.main()
