"""Reduce provider grammar complexity without relaxing local output validation.

Gemini can reject nested bounded collections before generation. On a 400 response,
omit upper size bounds from the wire schema only; the original Pydantic model still
validates every returned value and retains all application limits.
"""

from pydantic import BaseModel


def compact_schema(schema: type[BaseModel]) -> dict | None:
    """Return a smaller transport schema only when upper bounds were removed."""
    changed = False

    def visit(value: object) -> object:
        """Remove only transport upper bounds, retaining all other schema nodes."""
        nonlocal changed
        if isinstance(value, dict):
            result = {}
            for key, child in value.items():
                if key in {"maxItems", "maxLength"}:
                    changed = True
                else:
                    result[key] = visit(child)
            return result
        if isinstance(value, list):
            return [visit(child) for child in value]
        return value

    result = visit(schema.model_json_schema())
    return result if changed else None
