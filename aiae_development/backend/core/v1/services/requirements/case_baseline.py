"""Read the saved test case baseline and normalize its supported formats before

downstream validation, testing, and handover consume its cases.
"""

import json
import re

_CASE = re.compile(r"^(?:#{1,6}[ \t]+)?(TC-\d{3,})(?=[ \t:·]|$)")
_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")
_BROWSER_RELOAD = re.compile(
    r"\b(?:browser|page|screen)\s+(?:refresh|reload)\b"
    r"|\b(?:refresh(?:es|ed|ing)?|reload(?:s|ed|ing)?)\s+"
    r"(?:(?:(?:the|this)\s+)?(?:(?:same|current)\s+)?(?:/\S*\s+)?(?:browser|page|screen)\b"
    r"|(?:the|this)\s+(?:(?!(?:token|data|on|in|for|and|without)\b)[\w-]+\s+){1,5}(?:page|screen)\b"
    r"|and\s+reopen\s+/[a-z0-9_-])",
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


def compact_walkthroughs(text: str) -> str:
    """Reference an exact copy of a business walkthrough on prompt copies only."""
    marker = "\n- **Business UAT:** "
    if marker not in text:
        return text
    try:
        sections = case_sections(text)
    except ValueError:
        return text
    if not sections:
        return text
    parts = [text[: len(text) - sum(map(len, sections.values()))]]
    for key, section in sections.items():
        heading = f"## {key} · "
        before, sep, tail = section.partition(marker)
        raw, _, body = tail.partition("\n")
        if (
            sep
            and section.startswith(heading)
            and section.count(marker) == 1
            and "\n- **Audience:** business\n" in before
            and body.startswith("- **Preconditions:**\n")
        ):
            # Match the canonical serialization byte for byte. Different steps,
            # missing fields, malformed JSON and legacy formats stay verbatim.
            title = before.split("\n", 1)[0].removeprefix(heading)
            _, _, steps = body.partition("\n- **Steps:**\n")
            lines, result_marker, result = steps.partition("\n- **Expected result:** ")
            actions = lines.splitlines()
            if (
                result_marker
                and actions
                and all(line.startswith(f"{i}. ") for i, line in enumerate(actions, 1))
            ):
                expected = json.dumps(
                    {
                        "scenario": title,
                        "steps": [line.partition(". ")[2] for line in actions],
                        "expected_result": result.rstrip("\n"),
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                if raw == expected:
                    section = (
                        before
                        + marker
                        + "Same title, steps and expected result.\n"
                        + body
                    )
        parts.append(section)
    return "".join(parts)


def case_requirement_links(baseline: str) -> dict[str, set[str]]:
    """Parse ownership from rendered Markdown or the compact import format."""
    expected = {}
    for key, section in case_sections(baseline).items():
        block = section.split(key, 1)[1]
        line = re.search(r"(?m)^- \*\*Requirements:\*\*[ \t]*(.*)$", block)
        compact = re.match(r":\s*(REQ-\d{3,}(?:\s*,\s*REQ-\d{3,})*)\s*:", block)
        ownership = line[1] if line else compact[1] if compact else ""
        links = set(re.findall(r"\bREQ-\d{3,}\b", ownership))
        if not links:
            raise ValueError(
                f"{key} has no linked requirement in the approved test cases. "
                "Link it to its requirement before starting the build."
            )
        expected[key] = links
    return expected


_CONTROL = re.compile(
    r"(?im)^- (?P<setup>Test control:[ \t]*\S[^\n]*|"
    r"(?:An? )?authorized [^\n]*?\b(?:test fixture|clock fixture)\b[^\n]*)$"
)


def control_instructions(cases: dict[str, str]) -> dict[str, tuple[str, ...]]:
    """Find approved, isolated setup in preconditions, including older fixtures."""
    controls = {}
    for key, section in cases.items():
        header, marker, body = section.partition("\n- **Preconditions:**\n")
        preconditions, steps, _ = body.partition("\n- **Steps:**")
        if not (
            marker
            and steps
            and re.search(r"(?m)^- \*\*Mandatory:\*\* (?:Yes|No)[ \t]*$", header)
        ):
            continue
        if re.search(r"(?im)^- (?:Blocked until|Post-deployment):", preconditions):
            continue
        if setup := _CONTROL.findall(preconditions):
            controls[key] = tuple(setup)
    return controls


def execution_controls(cases: dict[str, str]) -> set[str]:
    """Optional tests also run unless the baseline explicitly defers them."""
    return set(control_instructions(cases))


def deferred_tests(baseline: str) -> dict[str, str]:
    """Use one approved deferral policy from fixture generation through Build."""
    return optional_case_holds(baseline) | post_deployment_cases(baseline)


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
