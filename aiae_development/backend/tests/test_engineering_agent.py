"""Check the evidence paths used by artifact reviews."""

import unittest

from core.v1.services.agents.runtime.quality_review import candidate_pointer


class EvidencePointerTests(unittest.TestCase):
    def test_verification_contract_pointer_only_accepts_one_explicit_path(self):
        location = (
            "Shared public verification contract (/contract) "
            "and assembled partitions part-000..part-004"
        )
        self.assertEqual(candidate_pointer(location, "VerificationSuite"), "/contract")
        self.assertEqual(candidate_pointer(location, "Other"), location)
        for suffix in (" or /files/0", " (/cases/0)", " or $.files[0]"):
            self.assertEqual(
                candidate_pointer(location + suffix, "VerificationSuite"),
                location + suffix,
            )

    def test_escaped_pointer_preserves_exact_evidence_boundary(self):
        path = "/requirements/3/implementation_details/2/detail"
        self.assertEqual(
            candidate_pointer(path.replace("/", r"\/"), "RequirementsBaselineOutput"),
            path,
        )
        self.assertNotEqual(
            candidate_pointer(r"\/unrelated\/3", "RequirementsBaselineOutput"),
            "/unrelated/3",
        )
