import unittest

from core.v1.storage.bytes_reader import BytesAsyncReader


class BytesAsyncReaderTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_returns_bounded_chunks_then_eof(self) -> None:
        reader = BytesAsyncReader(b"abcdef")

        self.assertEqual(await reader.read(2), b"ab")
        self.assertEqual(await reader.read(3), b"cde")
        self.assertEqual(await reader.read(3), b"f")
        self.assertEqual(await reader.read(3), b"")
