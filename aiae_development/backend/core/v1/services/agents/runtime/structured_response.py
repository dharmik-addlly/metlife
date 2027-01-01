"""Validate model JSON and produce value-free diagnostics for review and repair.

Original response text belongs to restricted evidence storage. Workflow events
contain the contract identity, validation rule and redacted location.
"""

import hashlib
import json
import re
from functools import cache
from typing import Any

from pydantic import BaseModel, ValidationError

from core.v1.services.agents.prompts import render_prompt
from utils.v1.errors import ProviderUnavailableError


def validation_summary(error: BaseException) -> str | None:
    """Expose validation categories and trusted locations, never task content."""
    if not isinstance(error, ProviderUnavailableError):
        return None
    if error.error_code not in {
        "provider_invalid_response",
        "provider_output_truncated",
    }:
        return None
    if isinstance(error, StructuredResponseError):
        issues = error.diagnostics["issues"]
        schema = error.diagnostics["schema"]
        if issues and "path" in issues[0]:
            path = ".".join(str(part) for part in issues[0]["path"])
            return (
                f"{schema} failed schema validation at {path}."
                if path
                else (f"{schema} failed schema validation.")
            )
        return f"{schema} failed response validation ({error.diagnostics['category']})."
    if getattr(error, "validation_locations", None):
        return error.message
    if hasattr(error, "review"):
        # Only expose a validated, positional requirement reference. Raw
        # findings, examples and corrections stay in restricted evidence.
        for finding in getattr(error.review, "findings", ()):
            match = re.fullmatch(
                r"/requirements/([0-9]{1,6})/"
                r"(implementation_details|acceptance_scenarios|description)"
                r"(?:/[0-9]{1,6}(?:/(?:detail|given|when|then))?)?",
                getattr(finding, "location", "") or "",
            )
            if match:
                owner = f"REQ-{int(match[1]) + 1:03d}"
                if owner == getattr(finding, "item_key", None):
                    section = match[2].replace("_", " ")
                    return (
                        f"Review paused at {owner} ({section}). "
                        "Check the approved conditions and expected outcomes "
                        "before retrying this step."
                    )
        return "The independent review found evidence or coverage gaps."
    if hasattr(error, "diagnostics"):
        return "The automated review returned an incomplete or invalid verdict."
    return "The generated output failed a stage validation check."


def rejection_key(error: BaseException) -> str | None:
    """Compare exact failures privately, including the input and candidate identity."""
    if not isinstance(error, ProviderUnavailableError):
        return None
    if error.error_code != "provider_invalid_response":
        return None
    detail = getattr(error, "detail", None)
    if not isinstance(detail, str) or not detail:
        return None
    candidate = getattr(error, "rejected_candidate_hash", None)
    if isinstance(error, StructuredResponseError):
        candidate = error.diagnostics.get("response_sha256")
    if not candidate:
        return None
    return hashlib.sha256(
        json.dumps(
            [
                type(error).__name__,
                getattr(error, "validation_input_hash", None),
                candidate,
                detail,
            ],
            ensure_ascii=True,
        ).encode()
    ).hexdigest()


class StructuredResponseError(ProviderUnavailableError):
    """Preserve the stable API code and a bounded, safe description of the failure."""

    recoverable_response = True
    input_token_count: int | None = None
    output_token_count: int | None = None
    cached_input_token_count: int | None = None

    def __init__(
        self,
        schema: type[BaseModel],
        category: str,
        message: str,
        issues: tuple | list = (),
        raw: str | None = None,
        *,
        response_source: str = "visible_text",
    ) -> None:
        """Keep raw text separate from diagnostics exposed to the workflow."""
        code = (
            "provider_output_truncated"
            if category == "truncated"
            else "provider_invalid_response"
        )
        super().__init__(code, message=message)
        self.diagnostics = {
            "category": category,
            "schema": schema.__name__,
            "schema_sha256": schema_digest(schema),
            "response_source": response_source,
            "issues": list(issues),
        }
        self.raw_response = raw
        if raw is not None:
            self.diagnostics["response_sha256"] = hashlib.sha256(
                raw.encode()
            ).hexdigest()
        self.detail = render_prompt(
            "shared/provider_messages",
            "schema_correction",
            schema=schema.__name__,
            issues=json.dumps(self.diagnostics, ensure_ascii=True),
        )


@cache
def schema_digest(schema: type[BaseModel]) -> str:
    """Identify the exact response contract across prompt and deployment changes."""
    canonical = json.dumps(schema.model_json_schema(), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


@cache
def schema_field_names(schema: type[BaseModel]) -> frozenset[str]:
    """Keep model-controlled map keys and unknown field names out of telemetry."""
    names = set()

    def visit(value: Any) -> None:
        """Collect declared names across nested object schemas."""
        if isinstance(value, dict):
            names.update(value.get("properties", {}))
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(schema.model_json_schema())
    return frozenset(names)


def length_hint(limit: int, unit: str) -> str:
    """Describe a schema bound identically during generation and correction."""
    return f"at most {limit} {unit}{'' if limit == 1 else 's'}"


def schema_error(
    schema: type[BaseModel],
    cause: ValidationError,
    raw: str | None,
    response_source: str,
) -> StructuredResponseError:
    """Expose only declared paths and trusted validation rules."""
    fields = schema_field_names(schema)
    issues = []
    expected = {
        "extra_forbidden": "only fields declared by the schema",
        "missing": "a required field",
        "literal_error": "a declared literal value",
        "enum": "a declared enum value",
        "string_type": "string",
        "int_type": "integer",
        "float_type": "number",
        "list_type": "array",
        "dict_type": "object",
        "model_type": "object",
        "bool_type": "boolean",
        "uuid_parsing": "UUID",
        "string_pattern_mismatch": "the declared string format",
    }
    for item in cause.errors(include_url=False)[:20]:
        location = [
            x if isinstance(x, int) or x in fields else "<unknown>" for x in item["loc"]
        ]
        rule = expected.get(item["type"], "the declared schema constraint")
        # Never copy arbitrary validator context into telemetry or prompts.
        limit = item.get("ctx", {}).get("max_length")
        if type(limit) is int and item["type"] in {"too_long", "string_too_long"}:
            rule = length_hint(
                limit, "item" if item["type"] == "too_long" else "character"
            )
        issues.append(
            {
                "path": location,
                "issue": item["type"],
                "expected": rule,
                "actual_type": "missing"
                if item["type"] == "missing"
                else type(item.get("input")).__name__,
            }
        )
    return StructuredResponseError(
        schema,
        "schema",
        "The generated fields did not match the required format.",
        issues,
        raw,
        response_source=response_source,
    )


def parse_response(
    raw: str, schema: type[BaseModel], *, response_source: str = "visible_text"
) -> BaseModel:
    """Check lossless JSON syntax before applying Pydantic's JSON type semantics."""

    def distinct_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        """Reject duplicates before a dictionary can overwrite the first value."""
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("duplicate_field")
            obj[key] = value
        return obj

    def reject_constant(_value: str) -> None:
        """Reject non-standard numeric constants in JSON text."""
        raise ValueError("nonfinite_number")

    original = raw if response_source == "visible_text" else None
    try:
        json.loads(
            raw, object_pairs_hook=distinct_object, parse_constant=reject_constant
        )
    except (ValueError, RecursionError) as exc:
        issue = (
            str(exc)
            if str(exc) in {"duplicate_field", "nonfinite_number"}
            else "invalid_json"
        )
        raise StructuredResponseError(
            schema,
            "json",
            "The generated response was not a single valid JSON document.",
            [{"path": [], "issue": issue}],
            original,
            response_source=response_source,
        ) from exc
    try:
        return schema.model_validate_json(raw, strict=True, extra="forbid")
    except ValidationError as exc:
        raise schema_error(schema, exc, original, response_source) from exc
