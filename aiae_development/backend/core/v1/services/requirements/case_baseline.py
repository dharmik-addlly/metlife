"""Read the saved test case baseline and normalize its supported formats before

downstream validation, testing, and handover consume its cases.
"""

import re

_CASE = re.compile(r"^(?:#{1,6}[ \t]+)?(TC-\d{3,})(?=[ \t:·]|$)")
_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")


def case_sections(text: str) -> dict[str, str]:
    """Index the real headings while preserving exact original text for citations."""
    headings = []
    fence = ""
    offset = 0
    for line in text.splitlines(keepends=True):
        if match := _FENCE.match(line):
            marker, suffix = match.groups()
            if not fence:
                fence = marker
            elif marker.startswith(fence) and not suffix.strip():
                fence = ""
        elif not fence and (match := _CASE.match(line)):
            headings.append((match[1], offset))
        offset += len(line)
    if len({key for key, _ in headings}) != len(headings):
        raise ValueError("Duplicate case headings in the approved acceptance baseline.")
    return {
        key: text[start : headings[i + 1][1] if i + 1 < len(headings) else None]
        for i, (key, start) in enumerate(headings)
    }
