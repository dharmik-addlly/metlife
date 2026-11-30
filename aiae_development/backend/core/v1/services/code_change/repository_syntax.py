"""Rank TypeScript search evidence using syntax from already authorized source.

Keep discovery excerpts separate from the full source used to plan and verify edits.
"""

import json
import re
from collections import defaultdict
from itertools import islice
from pathlib import PurePosixPath

from tree_sitter import Language, Node, Parser
from tree_sitter_typescript import language_tsx, language_typescript

_TYPESCRIPT = Language(language_typescript())
_LANGUAGES = {
    ".ts": _TYPESCRIPT,
    ".mts": _TYPESCRIPT,
    ".cts": _TYPESCRIPT,
    ".tsx": Language(language_tsx()),
}
_DECLARATIONS = {
    "abstract_class_declaration",
    "class_declaration",
    "enum_declaration",
    "function_declaration",
    "function_signature",
    "generator_function_declaration",
    "interface_declaration",
    "method_definition",
    "method_signature",
    "type_alias_declaration",
    "variable_declarator",
}
_REFERENCE_FIELDS = {
    "call_expression": "function",
    "new_expression": "constructor",
    "jsx_opening_element": "name",
    "jsx_self_closing_element": "name",
    "jsx_closing_element": "name",
}
_BLOCKS = _DECLARATIONS | {
    "export_statement",
    "expression_statement",
    "import_statement",
}
_PRIORITY = {"declaration": 0, "import": 1, "reference": 2, "code": 3, "text": 4}


def _contains(node: Node | None, start: int, end: int) -> bool:
    """Check whether a search hit falls within the named part of a syntax node."""
    return node is not None and node.start_byte <= start and end <= node.end_byte


def _locate(root: Node, start: int, end: int) -> tuple[str, Node]:
    """Classify a literal occurrence and find its nearest useful source block."""
    node = root.named_descendant_for_byte_range(start, end)
    block = None
    kind = "code"
    current = node
    while current is not None and current != root:
        category = current.type
        if block is None and category in _BLOCKS:
            block = current
        if category == "comment":
            return "text", current
        if category == "import_statement":
            kind = "import"
        elif kind == "code":
            field = (
                "name" if category in _DECLARATIONS else _REFERENCE_FIELDS.get(category)
            )
            if field and _contains(current.child_by_field_name(field), start, end):
                kind = "declaration" if category in _DECLARATIONS else "reference"
            elif category in {"string", "string_fragment", "template_string"}:
                kind = "text"
        current = current.parent
    return kind, block or node or root


def rank_syntax_matches(
    search: dict, files: list[dict[str, str]], queries: list[str]
) -> dict:
    """Annotate and rank retained matches without widening or replacing Git search."""
    if not queries or not search["matches"]:
        return search
    matches = [match.copy() for match in search["matches"]]
    by_path = defaultdict(dict)
    for match in matches:
        by_path[match["path"]][match["line"]] = match
    pattern = re.compile(
        b"|".join(
            re.escape(query.encode())
            for query in sorted(queries, key=len, reverse=True)
        )
    )
    for file in files:
        path = file["path"]
        language = _LANGUAGES.get(PurePosixPath(path).suffix.lower())
        if language is None or path not in by_path:
            continue
        source = file["content"].encode()
        root = Parser(language).parse(source).root_node
        partial_parse = root.has_error
        offset = 0
        for line, raw in enumerate(source.split(b"\n"), 1):
            match = by_path[path].get(line)
            if match is not None and raw.startswith(match["text"].encode()):
                candidates = (
                    _locate(root, offset + hit.start(), offset + hit.end())
                    for hit in islice(pattern.finditer(raw), 32)
                )
                best = min(
                    candidates, key=lambda item: _PRIORITY[item[0]], default=None
                )
                if best is not None:
                    kind, block = best
                    match["syntax"] = {
                        "kind": kind,
                        "block": block.type,
                        "start_line": block.start_point.row + 1,
                        "end_line": block.end_point.row + bool(block.end_point.column),
                        "partial_parse": partial_parse,
                    }
            offset += len(raw) + 1
    matches.sort(
        key=lambda match: _PRIORITY[match.get("syntax", {}).get("kind", "code")]
    )
    return search | {"matches": matches}


def discovery_view(evidence: dict, full_paths: set[str]) -> tuple[dict, set[str]]:
    """Show compact blocks during discovery and retain full evidence for planning."""
    matches_by_path = defaultdict(list)
    for match in evidence["search"]["matches"]:
        syntax = match.get("syntax")
        if syntax and not syntax["partial_parse"]:
            matches_by_path[match["path"]].append(match)

    visible_files, excerpt_paths = [], set()
    for file in evidence["files"]:
        path = file["path"]
        matches = matches_by_path.get(path)
        visible = file
        if matches and path not in full_paths:
            lines = file["content"].split("\n")
            excerpts = {}
            for match in matches:
                line, syntax = match["line"], match["syntax"]
                start = min(line, syntax["start_line"])
                end = max(line, syntax["end_line"])
                start, end = max(start, line - 6), min(end, line + 6)
                content = "\n".join(lines[start - 1 : end])
                if len(content) > 1600:
                    start = end = line
                    content = lines[line - 1]
                if len(content) > 1600:
                    break
                excerpts[start, end] = {
                    "start_line": start,
                    "end_line": end,
                    "content": content,
                }
            else:
                compact = {
                    "path": path,
                    "sha256": file["sha256"],
                    "excerpts": list(excerpts.values()),
                }
                if len(json.dumps(compact)) < len(json.dumps(file)):
                    visible = compact
                    excerpt_paths.add(path)
        visible_files.append(visible)
    return evidence | {"files": visible_files}, excerpt_paths
