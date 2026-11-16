"""Render untrusted source labels safely inside generated Markdown.

Uploaded filenames remain plain citation text and cannot create links or other active
Markdown syntax in generated Understanding and Context Package artifacts.
"""

import re

_MARKDOWN_META = re.compile(r"([\\`*_<>()\[\]])")


def markdown_reference(value: str) -> str:
    """Wrap escaped plain text as a non-link Markdown reference."""
    return f"[{_MARKDOWN_META.sub(r'\\\1', value)}]"


__all__ = ["markdown_reference"]
