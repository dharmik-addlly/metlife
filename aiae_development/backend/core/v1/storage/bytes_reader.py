"""Asynchronous reader for in-memory generated artifact bytes.

This module owns artifact storage contracts or implementations and keeps stored
bytes separate from database metadata.
"""


class BytesAsyncReader:
    """Define the data and behavior for bytes async reader."""

    def __init__(self, data: bytes) -> None:
        """Initialize the bytes async reader with its required dependencies."""
        self._data = data
        self._offset = 0

    async def read(self, size: int) -> bytes:
        """Read and return bytes async reader."""
        if self._offset >= len(self._data):
            return b""
        end = len(self._data) if size < 0 else min(len(self._data), self._offset + size)
        chunk = self._data[self._offset : end]
        self._offset = end
        return chunk
