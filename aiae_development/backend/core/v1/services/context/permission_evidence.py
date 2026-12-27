"""Bind each authority claim to one source passage or one answered question.

An answer can supply the actor and scope while its question supplies the verb.
Never combine a verb from a different decision with that answer's scope.
"""

import re
from collections.abc import Iterable
from dataclasses import replace
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageStatementOutput,
    ContextPermission,
)
from core.v1.services.context.context_evidence import GroundingRecord
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_extractors import label_untrusted_text
from model.database.v1 import Message


def _contains(text: str, phrase: str) -> bool:
    """Allow case, whitespace and singular/plural differences in evidence."""
    words = re.findall(r"\w+", phrase.casefold())
    if not words:
        return False
    pattern = r"\W+".join(re.escape(w.removesuffix("s")) + "s?" for w in words)
    return re.search(rf"(?<!\w){pattern}(?!\w)", text.casefold()) is not None


def _covers(passage: str, row: ContextPermission) -> bool:
    """Require the role, action and scope in one passage without a denial."""
    if re.search(
        r"\b(?:cannot|never|not|denied|prohibited|forbidden)\b", passage, re.I
    ):
        return False
    return all(_contains(passage, term) for term in (row.role, row.action, row.scope))


def _role_table_supports(text: str, row: ContextPermission) -> bool:
    """Bind each responsibility to the exact role in its own two-column row."""
    in_table = False
    for line in text.splitlines():
        cells = [
            cell.strip()
            for cell in line.strip().strip("|").split("\t" if "\t" in line else "|")
        ]
        if len(cells) != 2:
            in_table = False
            continue
        role, responsibilities = cells
        if role.casefold() == "role":
            in_table = responsibilities.casefold() in {
                "responsibilities",
                "permissions",
            }
            continue
        if not in_table or role.casefold() != row.role.strip().casefold():
            continue
        # A restriction can qualify every action in the cell.
        if re.search(
            r"\b(?:not|cannot|never|except|unless|denied|forbidden|prohibited)\b",
            responsibilities,
            re.I,
        ):
            continue
        # Require the whole clause so a narrower qualifier cannot be lost.
        expected = f"{row.action} {row.scope}".casefold()
        if any(
            " ".join(grant.split()).rstrip(".").casefold() == expected
            for grant in responsibilities.split(";")
        ):
            return True
    return False


def align_role_objects(
    package: ContextPackageOutput,
    sources: SourceContext,
    answers: tuple[Message, ...],
) -> None:
    """Recover a verb and its object from one exact responsibility in a role table.

    A draft can put both words in the action and append an inferred resource as
    scope. Replace that row with the verbatim responsibility before validation
    and review. Never infer an object, merge clauses or discard conditions.
    """
    documents = {
        str(source.artifact_id): source.content
        for source in sources.sources
        if isinstance(source.content, str)
    }
    replies = {str(answer.id): answer.body for answer in answers}
    for section in package.sections:
        for item in section.statements:
            row = item.permission
            if not row or len(item.source_references) != 1:
                continue
            ref = item.source_references[0]
            if ref in replies:
                aligned = _qualified_scope(row, replies[ref])
                if aligned:
                    item.permission = aligned
                    item.text = aligned.as_text()
                continue
            text = documents.get(ref)
            if not text or not re.fullmatch(r"\w+s", row.scope):
                continue
            pair = re.fullmatch(r"(\w+) (\w+s)", row.action)
            if not pair or _role_table_supports(text, row):
                continue
            original = ContextPermission(role=row.role, action=pair[1], scope=pair[2])
            if _role_table_supports(text, original):
                item.permission = original
                item.text = original.as_text()


def permission_review_sources(
    sources: tuple[AISource, ...], grants: list[ContextPackageStatementOutput]
) -> tuple[AISource, ...]:
    """Keep exact role passages for the second reviewer. Coverage sees the originals."""
    selected = []
    for source in sources:
        rows = [
            row.permission
            for row in grants
            if row.permission and str(source.artifact_id) in row.source_references
        ]
        if not rows:
            continue
        if isinstance(source.content, str):
            lines = source.content.splitlines()
            excerpts = [
                line
                for line in lines
                if any(_contains(line, row.role) for row in rows)
                or re.match(r"^\s*\|?\s*role\s*[|\t]", line, re.I)
            ]
            evidence = "\n".join(excerpts)
            if evidence and all(
                _role_table_supports(evidence, row)
                or any(_covers(line, row) for line in excerpts)
                for row in rows
            ):
                source = replace(
                    source, content=label_untrusted_text(evidence), cacheable=False
                )
        selected.append(source)
    return tuple(selected)


def _matches_role_question(row: ContextPermission, question: str, answer: str) -> bool:
    """A roles-only answer grants the complete action and conditions in its question."""
    grant = re.fullmatch(
        r"Which roles (?:are (?:permitted|authori[sz]ed) to|can|may) ([^?\n]+?)"
        r"(, and how is (?:that|the) override applied)?\?",
        question.strip(),
        re.I,
    )
    if not grant:
        return False
    reply = " ".join(answer.split()).rstrip(".")
    qualifier = ""
    if grant[2]:
        roles = re.fullmatch(r"(\w+(?: and \w+)*) (via [^?!.;]+)", reply, re.I)
        if roles:
            qualifier = " " + roles[2].casefold()
    else:
        roles = re.fullmatch(r"(\w+(?: and \w+)*) only", reply, re.I)
    if not roles:
        return False
    actors = roles[1].casefold().split(" and ")
    role = row.role.casefold()
    if role not in actors and role + "s" not in actors:
        return False
    clause = " ".join(grant[1].casefold().split()) + qualifier
    if re.search(
        r"\b(?:not|never|cannot|denied|forbidden|prohibited|except|unless)\b", clause
    ):
        return False
    # Match the entire clause, including relative dates and other limits.
    # A single object can follow a list of alternative one-word actions.
    action = " ".join(row.action.casefold().split())
    scope = " ".join(row.scope.casefold().split())
    # Preserve the comparison even when the model omits an article or the
    # possessive pronoun in a relative condition.
    if clause.startswith(action + " "):
        requested = clause[len(action) + 1 :]
        requested = re.sub(r"^(?:a|an) ", "", requested)
        scope = re.sub(r"^(?:a|an) ", "", scope)
        if requested == scope or requested.replace("than its ", "than ") == scope:
            return True
    alternatives = re.fullmatch(r"(\w+(?:, \w+)*,? or \w+) (\w+)", clause)
    return bool(
        alternatives
        and action in re.split(r",? or |, ", alternatives[1])
        and scope == alternatives[2]
    )


def _matches_scope_choice(row: ContextPermission, question: str, answer: str) -> bool:
    """Bind a selected scope to the actor and action in its own question."""
    choice = re.fullmatch(
        r"can (\w+) (.+?), or (?:only )?([^?]+)\?",
        " ".join(question.casefold().split()),
    )
    if not choice or choice[1] not in {row.role.casefold(), row.role.casefold() + "s"}:
        return False
    action = " ".join(row.action.casefold().split())
    if not choice[2].startswith(action + " "):
        return False
    selected = " ".join(answer.casefold().split()).rstrip(".")
    scope = " ".join(row.scope.casefold().split())
    if selected != scope or re.search(
        r"\b(?:not|never|cannot|denied|forbidden|prohibited|except|unless)\b", choice[2]
    ):
        return False
    first = choice[2][len(action) + 1 :]
    return scope in {first, choice[3]} or (
        first.endswith(" in the system")
        and scope == first.removesuffix(" in the system") + " in the application"
    )


def _decision_grant(row: ContextPermission, question: str, answer: str) -> bool | None:
    """Join complementary fields only for complete, unambiguous question shapes.

    Return False for mismatched conditions on a recognized question, preventing
    a looser keyword match from dropping restrictions in the same decision.
    """
    role, action, scope, question, answer = (
        " ".join(part.casefold().split())
        for part in (row.role, row.action, row.scope, question, answer.rstrip("."))
    )
    actor = rf"(?:an? )?{re.escape(role)}s?"
    # The action can be entirely in the question while the answer supplies
    # both the permitted actors and a mandatory condition. Match the full
    # clause before the more permissive passage checks can lose that limit.
    role_question = re.fullmatch(
        r"which roles (?:are (?:permitted|authori[sz]ed) to|can|may) ([^?]+)\?",
        question,
    )
    conditional = re.fullmatch(
        r"only (\w+(?: and \w+)*), "
        r"((?:after|with) (?:explicit )?(?:approval|confirmation))",
        answer,
    )
    if role_question and conditional:
        clause = role_question[1]
        if re.search(
            r"\b(?:not|never|cannot|except|unless|denied|forbidden|prohibited)\b",
            clause,
        ):
            return False
        qualifier = " " + conditional[2]
        if not scope.endswith(qualifier):
            return False
        requested = scope.removesuffix(qualifier).removesuffix(",")
        expected = clause[len(action) + 1 :]
        return (
            any(re.fullmatch(actor, name) for name in conditional[1].split(" and "))
            and clause.startswith(action + " ")
            and re.sub(r"^(?:a|an) |(?<=than )the ", "", requested)
            == re.sub(r"^(?:a|an) |(?<=than )the ", "", expected)
        )
    choice = re.fullmatch(
        rf"which (\w+) should {actor} be permitted to "
        r"(\w+(?: and \w+)*)( in [^?]+)?\?",
        question,
    )
    if choice:
        return bool(
            re.match(rf"(?:only |all )?{re.escape(choice[1])}\b", answer)
            and action == choice[2]
            and scope == answer + (choice[3] or "")
        )
    edits = re.fullmatch(
        rf"which (?:updates|changes) can {actor} make to an? (\w+) ([^?]+)\?",
        question,
    )
    if edits:
        return answer == action + " only" and scope == f"only on {edits[1]}s {edits[2]}"
    condition = re.fullmatch(
        r"how should the system handle an? ([\w ]+) set "
        r"(earlier|later) than the ([\w ]+)\?",
        question,
    )
    if condition:
        grant = re.fullmatch(
            r"allow (\w+(?: and \w+)*) to override (with [\w ]+)", answer
        )
        return bool(
            grant
            and any(re.fullmatch(actor, name) for name in grant[1].split(" and "))
            and action == "override"
            and scope == f"{condition[1]} {condition[2]} than {condition[3]} {grant[2]}"
        )
    restore = re.fullmatch(
        r"can (\w+(?: and \w+)*) restore an? archived (\w+) back to the "
        r"(\w+) \2 list\?",
        question,
    )
    if restore:
        resource = f"archived {restore[2]}s"
        destination = restore[3]
        return (
            any(re.fullmatch(actor, name) for name in restore[1].split(" and "))
            and action == "restore"
            and scope == f"{resource} back to {destination}"
            and answer == f"yes, {resource} can be restored to {destination}"
        )
    return None


_SCOPED_GRANT = re.compile(
    r"((?:on|for|within|in) [^,]+), ((\w+) (?:may|can) (.+?)( only)?)", re.I
)


def _qualified_scope(row: ContextPermission, answer: str) -> ContextPermission | None:
    """Keep 'only' on the list of allowed actions, never on the resources.

    Accept a misplaced modifier only for an exact actor, action and condition.
    Retain the cited predicate verbatim so the reviewer sees the entire limit.
    """
    for clause in re.split(r"[;\n.!?]", answer):
        grant = _SCOPED_GRANT.fullmatch(" ".join(clause.split()))
        if not grant or not grant[5] or not _contains(grant[3], row.role):
            continue
        limit = grant[1].casefold()
        for action in grant[4].casefold().split(" and "):
            phrase = f"{row.action} {row.scope}".casefold()
            if phrase not in {
                f"{action} {limit}",
                f"{action} only {limit}",
                f"{action} {limit} only",
            } or not action.startswith(row.action.casefold()):
                continue
            scope = f"{action} {limit}"[len(row.action) :].strip() + f" ({grant[2]})"
            if len(scope) <= 240 and not re.search(r"[·\r\n]", scope):
                return ContextPermission(role=row.role, action=row.action, scope=scope)
    return None


def _answer_clause(row: ContextPermission, clause: str) -> bool:
    """Keep a leading restriction attached to every action it qualifies."""
    grant = _SCOPED_GRANT.fullmatch(" ".join(clause.casefold().split()))
    if not grant:
        return _covers(clause, row)
    limit, predicate, actor, actions, only = grant.groups()
    if not _contains(actor, row.role) or re.search(
        r"\b(?:not|never|cannot|except|unless|without|but|if|after|before)\b", actions
    ):
        return False
    requested = " ".join(f"{row.action} {row.scope}".casefold().split())
    return any(
        requested == f"{action} {limit}"
        or (only and requested == f"{action} {limit} ({predicate})")
        for action in (actions, *actions.split(" and "))
    )


def _answered(row: ContextPermission, answer: str, question: str | None) -> bool:
    """Check a grant against the answer and its original clarification question."""
    if question:
        bound = _decision_grant(row, question, answer)
        if bound is not None:
            return bound
    clauses = [part.strip() for part in re.split(r"[;\n.!?]", answer) if part.strip()]
    if any(_answer_clause(row, part) for part in clauses):
        return True
    if not question:
        return False
    if _matches_role_question(row, question, answer) or _matches_scope_choice(
        row, question, answer
    ):
        return True
    if len(clauses) != 1 or not _contains(question, row.action):
        return False
    # The answer can qualify a question, but cannot confer an unrelated
    # action or transfer another actor's scope to the actor in this row.
    return (
        _contains(answer, row.role)
        and _contains(answer, row.scope)
        and not re.search(
            r"\b(?:no|not|never|cannot|except|unless|may|can)\b", answer, re.I
        )
    )


def permission_supported(
    row: ContextPermission,
    citations: Iterable[str],
    sources: SourceContext,
    answers: tuple[Message, ...],
    records: tuple[GroundingRecord, ...],
) -> bool:
    """Reject cross-source scope borrowing before an AI reviewer can approve it."""
    ids = {UUID(ref.rsplit(" | ", 1)[1][:-1]) for ref in citations}
    questions = {r.id: r.answered_question for r in records}
    for answer in answers:
        if answer.id in ids and _answered(row, answer.body, questions.get(answer.id)):
            return True
    passages = [
        s.content
        for s in sources.sources
        if s.artifact_id in ids and isinstance(s.content, str)
    ]
    passages.extend(r.body for r in records if r.id in ids and not r.answered_question)
    return any(
        _role_table_supports(passage, row)
        or any(_covers(line, row) for line in re.split(r"[;\n.!?]", passage))
        for passage in passages
    )


def _resource(scope: str) -> str:
    """Match a common record noun only, leaving different resources independent."""
    words = re.findall(r"\w+", scope.casefold())
    return words[-1].removesuffix("s") if words else ""


def flag_visibility_gaps(package: ContextPackageOutput) -> None:
    """Preserve both decisions and expose unresolved access to unseen records."""
    rows = [
        (section, item, item.permission)
        for section in package.sections
        for item in section.statements
        if item.permission is not None
    ]
    questions = [
        item.text
        for section in package.sections
        for item in section.statements
        if item.classification == "open_item"
    ]
    views = {}
    for _, item, row in rows:
        if row.action.casefold() in {"view", "read", "see", "access"}:
            views.setdefault((row.role.casefold(), _resource(row.scope)), []).append(
                (item, row)
            )
    pending = {}
    for section, item, row in rows:
        if not re.match(r"^(?:all|any|every)\b", row.scope, re.I):
            continue
        if row.action.casefold() in {"view", "read", "see", "access"}:
            continue
        limits = views.get((row.role.casefold(), _resource(row.scope)), [])
        if len(limits) != 1 or not _resource(row.scope):
            continue
        visibility, view = limits[0]
        if re.match(r"^(?:all|any|every)\b", view.scope, re.I):
            continue
        if any(
            _contains(q, row.role)
            and _contains(q, row.action)
            and _contains(q, view.action)
            for q in questions
        ):
            continue
        key = (row.role.casefold(), row.scope.casefold(), view.scope.casefold())
        _, _, _, actions, sources = pending.setdefault(
            key, (section, row.role, view, [], list(visibility.source_references))
        )
        if row.action not in actions:
            actions.append(row.action)
        sources.extend(item.source_references)
    for section, role, view, actions, sources in pending.values():
        action_list = " or ".join(actions)
        question = (
            f"Can {role} {action_list} records outside the scope they can "
            f"{view.action} "
            f"({view.scope})? If so, how can they act without viewing those records?"
        )
        section.statements.append(
            ContextPackageStatementOutput(
                text=question,
                classification="open_item",
                source_references=list(dict.fromkeys(sources)),
            )
        )
