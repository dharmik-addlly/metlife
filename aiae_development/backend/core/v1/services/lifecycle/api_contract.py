"""Select an explicitly named OpenAPI operation from an already authorized upload.

Keep path parameters, denial responses, global security and every referenced
local component. Fall back to the entire source when reference scope is unclear.
"""

import json
import re
from dataclasses import dataclass, fields

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.context.source_extractors import (
    UNTRUSTED_SOURCE_NOTICE,
    label_untrusted_text,
)

_VERBS = frozenset(
    ["get", "put", "post", "delete", "patch", "head", "options", "trace"]
)
_ENDPOINT = re.compile(
    r"\b(GET|PUT|POST|DELETE|PATCH|HEAD|OPTIONS|TRACE)\s+(/[^\s`'\"]*)", re.I
)


@dataclass(frozen=True, slots=True)
class ContractSource(AISource):
    """Identify the complete selected operation or schema and its local dependencies."""

    locations: tuple[str, ...] = ()


def _pointer(document: dict, ref: str) -> list[str]:
    """Resolve the entire local JSON pointer and identify its enclosing component."""
    if not isinstance(ref, str) or not ref.startswith("#/") or "%" in ref:
        raise ValueError
    parts = ref[2:].split("/")
    decoded = []
    for part in parts:
        if re.search(r"~(?![01])", part):
            raise ValueError
        decoded.append(part.replace("~1", "/").replace("~0", "~"))
    value = document
    for key in decoded:
        value = (
            value[int(key)]
            if isinstance(value, list) and re.fullmatch(r"0|[1-9]\d*", key)
            else value[key]
        )
    return decoded


def _location(*parts: str) -> str:
    """Encode the source path as an RFC 6901 pointer."""
    return "/" + "/".join(part.replace("~", "~0").replace("/", "~1") for part in parts)


def _component_pointer(document: dict, ref: str) -> tuple[str, str]:
    """Require a resolved local OpenAPI component before narrowing the operation."""
    decoded = _pointer(document, ref)
    if len(decoded) < 3 or decoded[0] != "components":
        raise ValueError
    return decoded[1], decoded[2]


def _dependencies(document: dict, value: object) -> set[tuple[str, str]]:
    """Collect spec-defined component references, including security names."""
    found = set()
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, list):
            pending.extend(item)
        if not isinstance(item, dict):
            continue
        if set(item) & {
            "$id",
            "$dynamicRef",
            "$recursiveRef",
            "operationRef",
            "discriminator",
        }:
            raise ValueError
        if any(key.startswith("x-") for key in item):
            # The extension may name a component outside standard reference syntax.
            raise ValueError
        if "$ref" in item:
            found.add(_component_pointer(document, item["$ref"]))
        if "links" in item and item["links"]:
            raise ValueError
        if "security" in item:
            for alternatives in item["security"]:
                if not isinstance(alternatives, dict):
                    raise ValueError
                found.update(("securitySchemes", scheme) for scheme in alternatives)
        pending.extend(item.values())
    return found


def _openapi(doc: dict, method: str, path: str) -> tuple[dict, list[str]]:
    """Retain an operation, its path parameters, security rules and local components."""
    if not str(doc.get("openapi", "")).startswith("3."):
        raise ValueError
    operation = doc["paths"][path]
    if not isinstance(operation.get(method), dict) or "$ref" in operation:
        raise ValueError
    selected = {k: v for k, v in operation.items() if k not in _VERBS or k == method}
    result = {k: v for k, v in doc.items() if k not in {"paths", "components"}}
    if result.get("webhooks"):
        raise ValueError
    result["paths"] = {path: selected}
    locations = [_location("paths", path, key) for key in selected]
    refs = _dependencies(doc, result)
    used = {}
    while refs:
        group, identifier = refs.pop()
        if identifier in used.setdefault(group, {}):
            continue
        component = doc["components"][group][identifier]
        used[group][identifier] = component
        locations.append(_location("components", group, identifier))
        refs.update(_dependencies(doc, component))
    if used:
        result["components"] = used
    return result, locations


def _schema_dependencies(document: dict, value: object) -> set[tuple[str, str]]:
    """Resolve property and definition references inside the original schema."""
    pending = [value]
    refs = set()
    while pending:
        item = pending.pop()
        if isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, dict):
            if item.keys() & {
                "$id",
                "$anchor",
                "$dynamicRef",
                "$recursiveRef",
                "$dynamicAnchor",
                "$recursiveAnchor",
            }:
                raise ValueError
            if "$ref" in item:
                path = _pointer(document, item["$ref"])
                if len(path) < 2 or path[0] not in {
                    "properties",
                    "definitions",
                    "$defs",
                }:
                    raise ValueError
                refs.add((path[0], path[1]))
            pending.extend(item.values())
    return refs


def _schema(doc: dict, pointer: str) -> tuple[dict, list[str]]:
    """Keep the named property, every required sibling and constraints from the root."""
    if doc.get("type") != "object":
        raise ValueError
    # Compositions, conditionals, dependencies and custom vocabularies can bind
    # multiple properties. They require the complete root for interpretation.
    known = {
        "$schema",
        "type",
        "properties",
        "required",
        "definitions",
        "$defs",
        "description",
        "title",
        "$comment",
        "additionalProperties",
    }
    if doc.keys() - known or not isinstance(
        doc.get("additionalProperties", True), bool
    ):
        raise ValueError
    subset = _pointer(doc, pointer)
    if len(subset) < 2 or subset[0] != "properties":
        raise ValueError
    root = {
        key: val
        for key, val in doc.items()
        if key not in {"properties", "definitions", "$defs"}
    }
    required = doc.get("required", [])
    if not isinstance(required, list) or any(
        not isinstance(key, str) for key in required
    ):
        raise ValueError
    refs = {("properties", key) for key in [subset[1], *required]}
    locations = []
    while refs:
        group, key = refs.pop()
        selected = root.setdefault(group, {})
        if key in selected:
            continue
        selected[key] = doc[group][key]
        locations.append(_location(group, key))
        refs.update(_schema_dependencies(doc, selected[key]))
    return root, locations


def endpoint_projection(source: AISource, query: str) -> AISource:
    """Select one explicit endpoint or schema property with its dependencies."""
    if not source.display_name.lower().endswith(".json") or not isinstance(
        source.content, str
    ):
        return source
    endpoints = _ENDPOINT.findall(query)
    pointers = re.findall(r"#/properties/[^\s`'\"]+", query)
    if len(endpoints) + len(pointers) != 1 or re.search(
        r"\b(?:all|every|entire|compare)\b", query, re.I
    ):
        return source
    text = source.content
    prefix = UNTRUSTED_SOURCE_NOTICE + "\n\nBEGIN SOURCE DATA\n"
    wrapped = text.startswith(prefix) and text.endswith("\nEND SOURCE DATA")
    if wrapped:
        text = text[len(prefix) : -len("\nEND SOURCE DATA")]
    try:
        doc = json.loads(text)
        if not isinstance(doc, dict):
            return source
        if endpoints:
            method, path = endpoints[0]
            result, locations = _openapi(doc, method.lower(), path.rstrip(".,;?!"))
        else:
            result, locations = _schema(doc, pointers[0].rstrip(".,;?!"))
        content = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    except KeyError, IndexError, TypeError, ValueError, AttributeError, RecursionError:
        return source
    if wrapped:
        content = label_untrusted_text(content)
    if len(content.encode()) >= len(source.content.encode()):
        return source
    values = {f.name: getattr(source, f.name) for f in fields(AISource)}
    return ContractSource(
        **(values | {"content": content, "cacheable": False}),
        locations=tuple(sorted(locations)),
    )
