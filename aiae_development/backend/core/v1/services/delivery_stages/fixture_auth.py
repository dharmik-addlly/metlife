"""Prepare generated sign-in fixtures from explicit approved preconditions.

Bind account setup to the rows loaded by each test case and keep invalid
sign-in attempts separate from the credentials used to seed those rows.
"""

import hashlib
import json
import re
import secrets
from collections import defaultdict
from collections.abc import Iterator

from pwdlib.exceptions import HashVerificationError
from pwdlib.hashers.argon2 import Argon2Hasher

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.delivery_stages.fixture_repair import row_consumers
from core.v1.services.delivery_stages.schemas import (
    CaseFixture,
    SyntheticDataset,
    SyntheticTable,
)
from core.v1.services.prototype.validation import invalid

_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")
_PASSWORD = re.compile(
    r"""\bpassword(?: verifier derived from)?[:=]?\s+"""
    r"""(?:'([^'\n]+)'|"([^"\n]+)"|([^\s,'")]+?)(?=[,)]|\.$|$))""",
    re.I,
)
_ACTIVE = re.compile(r"\b(?:with|has) an active (?:user)?session\b", re.I)
_TIMED = re.compile(
    r"\b(?:clock|inactivity|timeout|last_activity_at|expires?|expiry|expiration|"
    r"expired)\b|\d+\s*(?:minutes?|seconds?|hours?)\b|\d{4}-\d\d-\d\dT",
    re.I,
)
_FRESH = (
    "At setup, issue a fresh authenticated session for the selected account "
    "and set last_activity_at to the authentication clock at sign-in."
)
_HASHER = Argon2Hasher()
_REFERENCE_ONLY = "@reference-only"


def _credential(line: str) -> tuple[str, str] | None:
    """Read one unambiguous existing account, never later test actions."""
    if not re.search(r"\b(?:exists|is registered)\b", line, re.I) or re.search(
        r"\b(?:no|not|invalid|corrupt|expired|disabled)\b", line, re.I
    ):
        return None
    emails = _EMAIL.findall(line)
    matches = _PASSWORD.findall(line)
    if len(emails) != 1 or len(matches) != 1:
        return None
    quoted, double, bare = matches[0]
    password = quoted or double or bare
    if bare and (bare.isalpha() or bare.endswith(".")):
        return None
    if 1 <= len(password) <= 128:
        return emails[0], password
    return None


def _verifier(password: str, value: object) -> str:
    """Reuse a correct stored seed without accepting model-supplied cost settings."""
    if isinstance(value, str) and len(value) <= 256 and _HASHER.identify(value):
        try:
            if not _HASHER.check_needs_rehash(value) and _HASHER.verify(
                password, value
            ):
                return value
        except ValueError, HashVerificationError:
            pass
    return _HASHER.hash(password)


def _accounts(table: SyntheticTable) -> tuple[int, int] | None:
    """Locate the email and verifier columns when each has a unique match."""
    columns = set(table.columns)
    emails = columns & {"email", "email_address"}
    hashes = columns & {"password_hash", "password_verifier"}
    if len(emails) == len(hashes) == 1:
        return table.columns.index(emails.pop()), table.columns.index(hashes.pop())
    return None


def _prepare_reference_account(
    table: SyntheticTable, row: list, has_login: bool, cached: str | None = None
) -> bool:
    """Give historical actors a verifier without a usable sign-in credential."""
    verifiers = set(table.columns) & {"password_hash", "password_verifier"}
    position = row.index(_REFERENCE_ONLY)
    if (
        has_login
        or len(row) != len(table.columns)
        or len(verifiers) != 1
        or not {"username", "email", "email_address"}.intersection(table.columns)
        or row.count(_REFERENCE_ONLY) != 1
        or table.columns[position] not in verifiers
    ):
        return False
    row[position] = cached or _HASHER.hash(secrets.token_urlsafe(32))
    return True


def _setup_rows(
    case: CaseFixture, tables: dict[str, SyntheticTable]
) -> Iterator[tuple[SyntheticTable, int]]:
    """Yield shared account rows or the isolated case's one-based row references."""
    if case.seed_mode == "shared":
        for table in tables.values():
            if _accounts(table):
                for number in range(1, len(table.rows) + 1):
                    yield table, number
    else:
        for ref in case.rows:
            table = tables.get(ref.entity_id)
            if table and ref.row <= len(table.rows):
                yield table, ref.row


def _active_session(table: SyntheticTable, number: int) -> bool:
    """Check whether the selected fixture row represents an active session."""
    return {"session_id", "session_status", "last_activity_at"} <= set(
        table.columns
    ) and table.rows[number - 1][table.columns.index("session_status")] == "active"


def _approved_credentials(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Use the same prerequisite boundaries for planning and credential binding."""
    setup, steps, _ = text.partition("\n- **Preconditions:**\n")[2].partition(
        "\n- **Steps:**"
    )
    if not steps:
        return "", []
    return setup, [pair for line in setup.splitlines() if (pair := _credential(line))]


def seed_account_cases(cases: dict[str, str]) -> dict[str, list[str]]:
    """Expose eligible case and account names to the writer without any secrets."""
    return {
        key: sorted({email for email, _ in pairs})
        for key, text in cases.items()
        if (pairs := _approved_credentials(text)[1])
    }


def seed_account_message(cases: dict[str, str]) -> AIMessage:
    """Supply approved account identifiers for just these test cases."""
    return AIMessage(
        "user",
        render_prompt(
            "synthetic_test_data/fixture_messages",
            "seed_accounts",
            accounts=json.dumps(seed_account_cases(cases), ensure_ascii=False),
        ),
    )


def build_snapshot_cases(dataset: SyntheticDataset, cases: dict[str, str]) -> set[str]:
    """Limit Build-only account snapshots to setups with no password prerequisite."""
    if not any(_accounts(table) for table in dataset.tables):
        return set()
    return {
        key
        for key, text in cases.items()
        if not re.search(r"\bpassword\b", text.partition("**Steps:**")[0], re.I)
    }


def _case_bindings(
    case: CaseFixture, text: str, tables: dict[str, SyntheticTable]
) -> Iterator[tuple[tuple[str, int], str]]:
    """Bind approved values only to rows the case loads, never to negative inputs."""
    setup, pairs = _approved_credentials(text)
    if not setup:
        return
    active = False
    for table, number in _setup_rows(case, tables):
        row = table.rows[number - 1]
        if len(row) != len(table.columns):
            continue
        active |= _active_session(table, number)
        if columns := _accounts(table):
            for email, password in pairs:
                if row[columns[0]] == email:
                    yield (table.entity_id, number), password
    # A patch may remove the active session or introduce a controlled clock.
    current = case.execution_input or ""
    if current == _FRESH or current.startswith(_FRESH + " "):
        current = current[len(_FRESH) + 1 :]
        case.execution_input = current or None
    if (
        active
        and case.seed_mode == "isolated"
        and _ACTIVE.search(setup)
        and not _TIMED.search(setup + "\n" + current)
    ):
        case.execution_input = _FRESH + (" " + current if current else "")


def prepare_fixture_auth(
    dataset: SyntheticDataset,
    cases: dict[str, str],
    *,
    runtime_accounts: set[tuple[str, int]] = frozenset(),
    preview: bool = False,
    verifiers: dict[tuple[str, int, str], str] | None = None,
) -> None:
    """Bind approved credentials to loaded rows and recheck all accounts at the end.

    For private isolated previews the caller may retain derived verifiers by
    original row digest for this draft only. Never retain the source password.
    """
    if dataset.origin != "generated":
        return
    selected = None
    if preview:
        # A private preview can inspect only the rows its isolated cases load.
        # The final pass still checks every account, including unclaimed rows.
        selected = {
            (ref.entity_id, ref.row)
            for case in dataset.scenario_coverage
            if isinstance(case, CaseFixture)
            for ref in case.rows
        }
    tables = {table.entity_id: table for table in dataset.tables}
    passwords = defaultdict(set)
    for case in dataset.scenario_coverage:
        if isinstance(case, CaseFixture) and case.disposition == "fixture":
            for key, value in _case_bindings(case, cases.get(case.test_id, ""), tables):
                passwords[key].add(value)

    issues: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for table in tables.values():
        columns = _accounts(table)
        for number, row in enumerate(table.rows, 1):
            key = (table.entity_id, number)
            if selected is not None and key not in selected:
                continue
            values = passwords.get(key, set())
            cached = identity = None
            if verifiers is not None and (
                _REFERENCE_ONLY in row
                or "@seed-password" in row
                or (
                    values
                    and columns
                    and len(row) == len(table.columns)
                    and isinstance(row[columns[1]], str)
                    and row[columns[1]].startswith("$argon2id$")
                )
            ):
                digest = hashlib.sha256(
                    json.dumps([table.columns, row]).encode()
                ).hexdigest()
                identity = (*key, digest)
                cached = verifiers.get(identity)
            if _REFERENCE_ONLY in row:
                index = row.index(_REFERENCE_ONLY)
                if not _prepare_reference_account(table, row, bool(values), cached):
                    issues[
                        "Use @reference-only only in the verifier of a supporting "
                        "account that never signs in."
                    ].append(key)
                elif identity is not None:
                    verifiers[identity] = row[index]
                continue
            if "@seed-password" in row and (
                not columns
                or len(row) != len(table.columns)
                or row[columns[1]] != "@seed-password"
                or row.count("@seed-password") != 1
            ):
                issues[
                    "Use @seed-password only in the verifier column alongside "
                    "an email. Otherwise use application setup."
                ].append(key)
                continue
            if not columns or len(row) != len(table.columns):
                continue
            verifier = columns[1]
            value = row[verifier]
            if value == "@seed-password" and not values and key in runtime_accounts:
                # A Build-only snapshot represents the account before the test.
                # Its live credential is issued by the test's public registration
                # step, never recovered from the snapshot or used in production.
                row[verifier] = _HASHER.hash(secrets.token_urlsafe(32))
                continue
            if value == "@seed-password" and len(values) != 1:
                issues[
                    "Each row needs a unique approved account password. Use "
                    "case-specific runtime registration for sign-in accounts "
                    "without an explicit approved password. Update dependent rows "
                    "and case references together. Use @reference-only solely "
                    "for accounts that never sign in."
                ].append(key)
            if (
                len(values) == 1
                and isinstance(value, str)
                and (value == "@seed-password" or value.startswith("$argon2id$"))
            ):
                row[verifier] = _verifier(next(iter(values)), cached or value)
                if identity is not None:
                    verifiers[identity] = row[verifier]
    if issues:
        # The revision protocol scopes only when every line has known owners.
        # An orphan row needs the complete catalog and baseline.
        notes = []
        fixtures = [c for c in dataset.scenario_coverage if isinstance(c, CaseFixture)]
        shared = any(c.seed_mode == "shared" for c in fixtures)
        covered = {(ref.entity_id, ref.row) for c in fixtures for ref in c.rows}
        for reason, rows in issues.items():
            owners = (
                row_consumers(dataset, set(rows))
                if shared or covered.issuperset(rows)
                else set()
            )
            prefix = ", ".join(sorted(owners)) + ": " if owners else ""
            labels = ", ".join(f"{table_id} row {number}" for table_id, number in rows)
            notes.append(f"{prefix}{labels}. {reason}")
        invalid("\n".join(notes))
