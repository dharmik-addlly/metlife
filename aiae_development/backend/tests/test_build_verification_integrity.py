"""Reject placeholder verification without prescribing application behavior."""

import unittest

from core.v1.services.build.schemas import ProjectFile
from core.v1.services.build.verification_integrity import (
    reject_duplicate_keys,
    reject_placeholder_assertions,
)


class VerificationIntegrityTests(unittest.TestCase):
    def test_duplicate_columns_are_rejected_in_checks_and_shared_fixtures(self):
        for filename in ("test_storage.py", "conftest.py"):
            with self.subTest(filename=filename):
                file = ProjectFile(
                    path=filename,
                    content="params = {'column': 'id', 'column': 'status'}",
                )
                with self.assertRaisesRegex(
                    ValueError, f"{filename}:1: duplicate dictionary key 'column'"
                ):
                    reject_duplicate_keys([file])
                file.content = "params = [('column', 'id'), ('column', 'status')]"
                reject_duplicate_keys([file])

    def test_literal_payload_encoding_cannot_fail_before_the_request(self):
        for policy in ("strict", "surrogateescape"):
            code = (
                "def test_request():\n    payload = 'value\\ud800'.encode("
                f"'utf8', errors='{policy}')\n    assert response == 400\n"
            )
            with (
                self.subTest(policy=policy),
                self.assertRaisesRegex(ValueError, "literal test payload"),
            ):
                reject_placeholder_assertions(
                    [ProjectFile(path="test_api.py", content=code)]
                )
        intentional = (
            "def test_encoding():\n    with pytest.raises(UnicodeEncodeError):\n"
            "        'value\\ud800'.encode('utf8')\n"
        )
        reject_placeholder_assertions(
            [ProjectFile(path="test_encoding.py", content=intentional)]
        )

    def test_real_assertions_pass_but_all_placeholder_locations_are_reported(self):
        reject_placeholder_assertions(
            [
                ProjectFile(
                    path="test_real.py",
                    content="def test_real():\n    assert 1 + 1 == 2\n",
                )
            ]
        )
        files = [
            ProjectFile(
                path="test_fake.py",
                content=(
                    "def test_first():\n    assert True\n"
                    "def test_second():\n    assert result or True\n"
                    "class Tests:\n    def test_third(self):\n"
                    "        self.assertTrue(True)\n"
                ),
            )
        ]
        with self.assertRaises(ValueError) as failure:
            reject_placeholder_assertions(files)
        for name in ("test_first", "test_second", "test_third"):
            self.assertIn(name, str(failure.exception))
