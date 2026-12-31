"""Conservative offline fast path for uncomplicated English prose.

The configured helper receives only a single PDF via stdin. Numeric, tabular,
identifier and policy content stays on the governed multimodal path.
"""

import asyncio
import json
import re
from contextlib import suppress
from pathlib import Path

_PROSE = re.compile(r"[A-Za-z][a-z]+(?:[,.;]? [a-z]+){4,}[.]?")
_SENSITIVE = re.compile(
    r"\b(?:no|not|never|only|without|unless|except\w*|exclud\w*|if|when|otherwise|"
    r"must|shall|may|can|cannot|allow\w*|den\w*|approv\w*|permission\w*|access|"
    r"role\w*|restrict\w*|prohibit\w*|consent\w*|require\w*)\b",
    re.I,
)


def _prose(lines: list) -> str | None:
    """Reject ambiguous layout, unfamiliar symbols and low confidence at either size."""
    if not isinstance(lines, list) or not 1 <= len(lines) <= 60:
        return None
    output = []
    previous = 1.0
    margin = lines[0]["left"]
    for line in lines:
        text = line["text"]
        bottom, height = line["bottom"], line["height"]
        if (
            line["confidence"] != 1
            or not _PROSE.fullmatch(text)
            or _SENSITIVE.search(text)
            or not 0.01 <= height <= 0.1
            or abs(line["left"] - margin) > 0.02
            or not 0 <= bottom < previous
            or bottom + height > previous + 0.001
        ):
            return None
        previous = bottom
        output.append(text)
    return "\n".join(output)


async def simple_page(binary: Path, content: bytes) -> str | None:
    """Accept only matching complete readings. Missing or failed helpers fall back."""
    if not binary.is_absolute():
        return None
    try:
        worker = await asyncio.create_subprocess_exec(
            str(binary),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={"LANG": "en_US.UTF-8"},
        )
        try:
            async with asyncio.timeout(10):
                output, _ = await worker.communicate(content)
        finally:
            if worker.returncode is None:
                with suppress(ProcessLookupError):
                    worker.kill()
                await worker.wait()
        if worker.returncode or len(output) > 150_000:
            return None
        first, second = json.loads(output)
        text = _prose(first)
        return text if text and text == _prose(second) else None
    except (
        TimeoutError,
        OSError,
        TypeError,
        ValueError,
        KeyError,
        IndexError,
        RecursionError,
    ):
        return None
