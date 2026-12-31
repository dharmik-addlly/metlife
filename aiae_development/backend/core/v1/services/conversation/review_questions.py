"""Read open questions from a saved artifact revision for use in Chat.

Each question carries its original wording and revision so a reply can be bound
to the reviewed item and checked against previously recorded answers.
"""

import json
import re
from dataclasses import dataclass

from core.v1.services.conversation.review_reply import (
    DISCUSSION_SEPARATOR,
    RESPONSE_SEPARATOR,
    REVIEW_HEADER,
)

REVIEW_TITLES = {
    "context_package": "Context review",
    "requirement_baseline": "Business requirements",
    "data_source_catalog": "Data sources",
    "data_mapping_feasibility": "Field mapping",
    "data_flow_design": "Data flow",
    "entity_relationship_design": "ER diagram",
    "architecture_design": "Architecture",
    "html_prototype": "Interactive prototype",
    "implementation_plan": "Implementation plan",
}


@dataclass(frozen=True, slots=True)
class ReviewQuestion:
    """A question attached to one saved artifact revision."""

    label: str
    title: str
    revision: int
    text: str

    def bind(self, message: str) -> str:
        """Attach a discussion message to the exact question and revision."""
        return (
            f"{self.label} · {self.title} version {self.revision}\n"
            f"{self.text}{DISCUSSION_SEPARATOR}{message}"
        )


def _document_signoff(text: str) -> bool:
    """Recognize standalone BRD status requests in previously saved revisions."""
    text = " ".join(text.casefold().split())
    document = (
        r"(?:the )?(?:draft )?(?:business requirements document|"
        r"(?:[\w.-]+[_-])?brd(?:\.(?:docx?|pdf))?)"
    )
    if re.fullmatch(
        rf"has {document} (?:received (?:formal )?(?:approval|sign[- ]off)"
        r"|been (?:formally )?(?:approved|signed off))"
        r"(?: \(name, date, and signature\))?"
        r"(?: (?:from|by) (?:both )?(?:the )?business owner"
        r"(?: and (?:the )?project representative)?)?\??",
        text,
    ):
        return True
    return bool(
        re.fullmatch(
            rf"formal approval \(name, date, and signature\) of {document} "
            r"[^?;]+ is required to confirm agreement with [^?;]+",
            text,
        )
    )


_CONTEXT_CITATIONS = re.compile(
    r"(?:[ \t]+\[(?:source \d+|(?:[^\[\]\\\r\n]|\\.)+ \| "
    r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\])+$"
)


def _context_questions(content: str) -> list[str]:
    """Read the same open items and literal bracket escapes as Context revisions."""
    from core.v1.services.context.package_revision import (
        saved_package,
        statement_citations,
    )

    try:
        package = saved_package(content)
    except ValueError:
        # Older permission rows can predate the current Context schema.
        package = None
    if package is not None:
        return [
            row.text
            for section in package.sections
            for row in section.statements
            if row.classification == "open_item"
        ]
    # Legacy documents may lack a register. Strip only trailing evidence labels.
    return [
        statement_citations(_CONTEXT_CITATIONS.sub("", item.rstrip()), restore=True)
        for item in re.findall(r"^- \*\*Open item:\*\* (.+)$", content, re.M)
    ]


def saved_questions(
    kind: str, revision: int, raw: bytes, *, include_status: bool = False
) -> tuple[ReviewQuestion, ...]:
    """Extract reviewable questions from a saved Markdown or JSON artifact."""
    title = REVIEW_TITLES.get(kind)
    if title is None:
        return ()
    content = raw.decode("utf-8", errors="replace")
    if kind == "context_package":
        groups = {"Question": _context_questions(content)}
    elif kind == "requirement_baseline":
        items: list[str] = []
        for section in re.split(r"^## ", content, flags=re.M)[1:]:
            heading, _, body = section.partition("\n")
            if heading.strip().casefold() != "open questions":
                continue
            for line in body.strip().splitlines():
                if line.startswith("- "):
                    items.append(line[2:])
                elif items:
                    items[-1] += f"\n{line}"
                elif line.strip():
                    items.append(line)
        groups = {"Question": items}
    else:
        try:
            value = json.loads(content)
        except ValueError:
            return ()
        if not isinstance(value, dict):
            return ()
        groups = {"Question": value.get("unresolved_questions")}
        if kind == "architecture_design":
            groups["Question"] = value.get("unresolved_inputs")
        if kind in {"html_prototype", "implementation_plan"} and isinstance(
            value.get("plan"), dict
        ):
            groups["Decision"] = value["plan"].get("open_decisions")
    result = []
    for label, values in groups.items():
        if not isinstance(values, list):
            continue
        texts = [
            text.strip()
            for text in values
            if isinstance(text, str)
            and text.strip()
            and text.strip() != "None recorded"
        ]
        for number, text in enumerate(dict.fromkeys(texts), 1):
            # Number before filtering to preserve saved question references.
            if not include_status and label == "Question" and _document_signoff(text):
                continue
            result.append(ReviewQuestion(f"{label} {number}", title, revision, text))
    return tuple(result)


def has_recorded_answer(question: ReviewQuestion, answers: list[dict]) -> bool:
    """Check saved replies for this question's kind and exact prompt text."""
    for answer in answers:
        context = answer["body"].partition(RESPONSE_SEPARATOR)[0]
        header = REVIEW_HEADER.match(context)
        if not header or header["item"] != question.label.split()[0]:
            continue
        text = context[header.end() :].strip()
        if text == question.text:
            return True
        # Previously saved Context replies could retain compact citation labels.
        if (
            header["artifact"] == question.title == REVIEW_TITLES["context_package"]
            and re.sub(r"(?: \[source \d+\])+$", "", text) == question.text
        ):
            return True
    return False
