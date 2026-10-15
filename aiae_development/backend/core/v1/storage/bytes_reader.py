"""Asynchronous reader for in-memory generated artifact bytes."""


class BytesAsyncReader:
    def __init__(self, data: bytes) -> None:
        self._data = data
        self._offset = 0

    async def read(self, size: int) -> bytes:
        if self._offset >= len(self._data):
            return b""
        end = (
            len(self._data)
            if size < 0
            else min(len(self._data), self._offset + size)
        )
        chunk = self._data[self._offset : end]
        self._offset = end
        return chunk
