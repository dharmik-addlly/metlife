import unittest
import zipfile
from io import BytesIO

from utils.v1.guardrails import (
    DocumentGuardrail,
    DocumentRejectedError,
    GuardrailVerdict,
)


class DocumentGuardrailTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.guardrail = DocumentGuardrail(
            max_bytes=2 * 1024 * 1024,
            max_archive_members=10,
            max_archive_expanded_bytes=2 * 1024 * 1024,
            max_archive_compression_ratio=100,
        )

    async def test_accepts_bounded_plain_document(self) -> None:
        result = await self.guardrail.inspect(
            filename="requirements.txt",
            content_type="text/plain",
            data=b"Approved lead-nurturing requirements.",
        )

        self.assertEqual(result.verdict, GuardrailVerdict.CLEAN)
        self.assertEqual(result.guardrail, "aiae-document-guardrail")

    async def test_rejects_empty_and_oversized_files(self) -> None:
        for data, message in ((b"", "empty"), (b"x" * (2 * 1024 * 1024 + 1), "limit")):
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(
                    DocumentRejectedError,
                    message,
                ),
            ):
                await self._inspect("requirements.txt", data)

    async def test_rejects_executable_and_eicar_signatures(self) -> None:
        unsafe = (
            (b"MZ" + b"binary", "Executable content"),
            (
                b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE",
                "unsafe test signature",
            ),
        )
        for data, message in unsafe:
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(
                    DocumentRejectedError,
                    message,
                ),
            ):
                await self._inspect("requirements.pdf", data)

    async def test_rejects_active_pdf_content(self) -> None:
        with self.assertRaisesRegex(DocumentRejectedError, "embedded scripts"):
            await self._inspect("requirements.pdf", b"%PDF-1.7\n/JavaScript")

    async def test_rejects_detected_file_type_mismatch(self) -> None:
        with self.assertRaisesRegex(DocumentRejectedError, "file extension"):
            await self._inspect("requirements.txt", b"%PDF-1.7\ncontent")

    async def test_rejects_invalid_office_archive(self) -> None:
        with self.assertRaisesRegex(DocumentRejectedError, "valid archive"):
            await self._inspect("requirements.docx", b"not a zip")

    async def test_accepts_minimal_safe_office_archive(self) -> None:
        data = self._zip(
            {
                "[Content_Types].xml": b"<Types />",
                "word/document.xml": b"<document />",
            }
        )

        result = await self._inspect("requirements.docx", data)

        self.assertEqual(result.verdict, GuardrailVerdict.CLEAN)

    async def test_rejects_archive_traversal_and_macro_content(self) -> None:
        archives = (
            self._zip(
                {
                    "[Content_Types].xml": b"<Types />",
                    "word/document.xml": b"<document />",
                    "../escape.txt": b"unsafe",
                }
            ),
            self._zip(
                {
                    "[Content_Types].xml": b"<Types />",
                    "word/document.xml": b"<document />",
                    "word/vbaProject.bin": b"macro",
                }
            ),
        )
        for data in archives:
            with self.assertRaises(DocumentRejectedError):
                await self._inspect("requirements.docx", data)

    async def _inspect(self, filename: str, data: bytes):
        return await self.guardrail.inspect(
            filename=filename,
            content_type="application/octet-stream",
            data=data,
        )

    @staticmethod
    def _zip(files: dict[str, bytes]) -> bytes:
        output = BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        return output.getvalue()


if __name__ == "__main__":
    unittest.main()
