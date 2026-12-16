"""Read the saved test case baseline and normalize its supported formats before

downstream validation, testing, and handover consume its cases.
"""

import re

_CASE = re.compile(r"^(?:#{1,6}[ \t]+)?(TC-\d{3,})(?=[ \t:·]|$)")
_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")
_BROWSER_RELOAD = re.compile(
    r"\b(?:browser|page|screen)\s+(?:refresh|reload)\b"
    r"|\b(?:refresh|reload)(?:es|ed|ing)?\s+"
    r"(?:the |this |same )?(?:browser|page|screen)\b",
    re.I,
)


def has_browser_reload(text: str) -> bool:
    """Recognize explicit browser reloads without matching token or data refresh."""
    return bool(_BROWSER_RELOAD.search(text))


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


def optional_case_holds(text: str) -> dict[str, str]:
    """Read explicit holds on optional cases in the approved renderer format."""
    deferred = {}
    for key, section in case_sections(text).items():
        _, _, body = section.partition("\n")
        metadata, separator, preconditions = body.partition("\n- **Preconditions:**\n")
        if not separator or re.findall(
            r"(?m)^- \*\*Mandatory:\*\*[ \t]*(\S+)[ \t]*$", metadata
        ) != ["No"]:
            continue
        entries, separator, _ = preconditions.partition("\n- **Steps:**\n")
        if not separator:
            continue
        holds = re.findall(r"(?m)^- Blocked until:[ \t]*(\S[^\r\n]*)$", entries)
        if holds:
            deferred[key] = " ".join(hold.strip() for hold in holds)
    return deferred


def post_deployment_cases(text: str) -> dict[str, str]:
    """Identify planned operational checks and legacy full-month uptime cases."""
    deferred = {}
    for key, section in case_sections(text).items():
        _, separator, body = section.partition("\n- **Preconditions:**")
        preconditions, steps_separator, steps = body.partition("\n- **Steps:**")
        if not separator or not steps_separator:
            continue
        if marker := re.search(
            r"(?m)^- Post-deployment:[ \t]*(\S[^\r\n]*)$", preconditions
        ):
            deferred[key] = "Post-deployment: " + marker[1].strip()
        elif (
            re.search(
                r"\b(?:operational logs|downtime monitoring telemetry)\b",
                preconditions,
                re.I,
            )
            and re.search(r"\b(?:complete|full)\s+month(?:ly)?\b", preconditions, re.I)
            and re.search(r"\bplanned maintenance\b", preconditions, re.I)
            and re.search(r"\b(?:availability|uptime)\b", steps, re.I)
            and not re.search(
                r"\b(?:fixture|synthetic|simulated)\b", preconditions, re.I
            )
        ):
            deferred[key] = (
                "Post-deployment: evaluate a complete month of service availability "
                "logs and documented maintenance windows."
            )
    return deferred
