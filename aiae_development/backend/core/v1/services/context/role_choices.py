"""Read clarification choices from the role column named in the cited evidence.

The question writer identifies the business decision. The backend supplies
role labels from one unambiguous table and never assigns a permission itself.
"""

import csv
import re
from collections.abc import Iterable

from core.v1.services.agents.runtime.schemas import ClarificationQuestionOutput
from utils.v1.enum import QuestionAnswerMode


def _cells(line: str, separator: str) -> list[str]:
    """Split a source table row while preserving quoted CSV field boundaries."""
    if separator == ",":
        try:
            return [c.strip() for c in next(csv.reader([line], strict=True))]
        except csv.Error:
            return []
    if separator == "|":
        line = line.strip().strip("|")
    return [c.strip() for c in line.split(separator)]


def _table_roles(text: str, heading: str) -> Iterable[tuple[str, ...]]:
    """Read delimited role tables and the pilot's equivalent plain-text list."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if heading not in line:
            continue
        for sep in ("\t", "|", " / ", ","):
            if sep in line:
                break
        else:
            continue
        columns = _cells(line, sep)
        if columns.count(heading) != 1:
            continue
        col = columns.index(heading)
        roles = []
        for row in lines[index + 1 :]:
            if sep == " / ":
                if not row.strip():
                    continue
                item = re.fullmatch(r"\s*[•*-]\s+(.+?)\s+—\s+(.+)", row)
                if not item:
                    break
                cells = list(item.groups())
            else:
                if sep not in row:
                    break
                cells = _cells(row, sep)
                if sep == "|" and all(re.fullmatch(r":?-+:?", c) for c in cells):
                    continue
            if len(cells) != len(columns) or not (0 < len(cells[col]) <= 120):
                roles = []
                break
            roles.append(cells[col])
        yield tuple(roles)


def with_role_choices(
    question: ClarificationQuestionOutput, texts: Iterable[str]
) -> ClarificationQuestionOutput:
    """Derive options from a single cited roster, falling back to a written answer."""
    rosters = {
        roster
        for text in texts
        for roster in _table_roles(text, question.role_column or "")
    }
    choices = []
    if len(rosters) == 1:
        (roster,) = rosters
        selected = question.suggested_answers
        if len(set(roster)) == len(roster) and set(selected) <= set(roster):
            choices = [r for r in roster if not selected or r in selected]
    if (
        not 2 <= len(choices) <= 7
        or question.answer_mode == QuestionAnswerMode.FREE_TEXT
    ):
        choices = []
    return question.model_copy(
        update={
            "role_column": None,
            "answer_mode": question.answer_mode
            if choices
            else QuestionAnswerMode.FREE_TEXT,
            "suggested_answers": choices,
            "recommended_answer": None,
        }
    )
