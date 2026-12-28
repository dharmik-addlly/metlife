"""Keep mechanical line wrapping out of the model's repair loop."""

import ast
import unittest

from core.v1.services.build.python_layout import (
    normalize_python_layout,
    wrap_long_python_strings,
)
from core.v1.services.build.schemas import BuildProject, ProjectFile, TaskImplementation

_INDENT = " " * 32
_SOURCE = (
    "audit = {\n"
    f'{_INDENT}"event": "Scanned dormant and queued for Gate G3 review",\n'
    "}\n"
)


class PythonLayoutTests(unittest.TestCase):
    def test_adjacent_japanese_fragments_fit_native_display_width(self):
        text = "送信待ちのメッセージです。" * 3
        source = f'wording = (\n{_INDENT}"{text}"\n{_INDENT}"完了"\n)\n'
        self.assertLess(len(source.splitlines()[1]), 88)
        wrapped = wrap_long_python_strings(source)
        self.assertNotEqual(wrapped, source)
        self.assertEqual(ast.dump(ast.parse(wrapped)), ast.dump(ast.parse(source)))
        self.assertEqual(wrap_long_python_strings(wrapped), wrapped)
        for line in wrapped.splitlines():
            self.assertLessEqual(len(line) + sum(not c.isascii() for c in line), 88)

    def test_long_single_docstring_keeps_its_value(self):
        source = '"' + "申請" * 40 + '"\n'
        self.assertEqual(
            ast.dump(ast.parse(wrap_long_python_strings(source))),
            ast.dump(ast.parse(source)),
        )

    def test_adjacent_fragments_after_operator_or_before_comma(self):
        for source in (
            'text = (\n    cached\n    or "' + "案内" * 23 + '"\n    "続き"\n)\n',
            'write(\n    "first "\n    "' + "word " * 18 + '",\n)\n',
        ):
            result = wrap_long_python_strings(source)
            self.assertNotEqual(result, source)
            self.assertEqual(ast.dump(ast.parse(source)), ast.dump(ast.parse(result)))
            self.assertEqual(wrap_long_python_strings(result), result)

    def test_one_character_over_the_limit_wraps_without_altering_the_ast(self):
        self.assertEqual(len(_SOURCE.splitlines()[1]), 89)
        wrapped = wrap_long_python_strings(_SOURCE)
        self.assertNotEqual(wrapped, _SOURCE)
        self.assertLessEqual(max(map(len, wrapped.splitlines())), 88)
        self.assertEqual(ast.dump(ast.parse(wrapped)), ast.dump(ast.parse(_SOURCE)))
        self.assertEqual(wrap_long_python_strings(wrapped), wrapped)

    def test_leaves_unsupported_layout_to_native_checks(self):
        for source in (
            'f"' + "X" * 100 + '{user_id}"\n',
            'data = "' + "X" * 100 + '"\n',
            'data = """' + "X " * 60 + '\n"""\n',
            'broken = {"x": "' + "Audit string " * 10 + '"\n',
        ):
            with self.subTest(source=source):
                self.assertEqual(wrap_long_python_strings(source), source)

    def test_long_formatted_values_preserve_fields_and_evaluation_order(self):
        for expression in (
            'f"Proposed {journey}: {reason}; confidence {confidence:.2f}"',
            'f"Customer {name!r} requested another appointment with {user.email}"',
            'f"前回のご希望を確認しました。ご担当者様は {agent} です。"',
            'f"Escaped {{value}} from {first()} and {second():.{digits}f} is complete"',
        ):
            with self.subTest(expression=expression):
                source = f"record(\n{' ' * 24}evidence={expression},\n)\n"
                result = wrap_long_python_strings(source)
                self.assertNotEqual(source, result)
                self.assertEqual(
                    ast.dump(ast.parse(source)), ast.dump(ast.parse(result))
                )
                self.assertEqual(result, wrap_long_python_strings(result))
                self.assertLessEqual(
                    max(
                        len(line) + sum(not c.isascii() for c in line)
                        for line in result.splitlines()
                    ),
                    88,
                )

    def test_project_preserves_protected_assets_and_executable_flags(self):
        protected = ProjectFile(path="protected.py", content=_SOURCE)
        executable = ProjectFile(path="audit.py", content=_SOURCE, executable=True)
        project = BuildProject(
            title="Audit",
            runtime_id="react-fastapi",
            files=[protected, executable],
            tasks=[
                TaskImplementation(
                    task_id="TASK-009",
                    paths=[executable.path],
                    requirement_ids=["REQ-009"],
                    explanation="Record the audit event.",
                )
            ],
            limitations=[],
        )
        paths = frozenset({protected.path})
        normalized = normalize_python_layout(project, paths)
        self.assertEqual(normalized.files[0], protected)
        self.assertTrue(normalized.files[1].executable)
        self.assertNotEqual(normalized.files[1].content, _SOURCE)
        self.assertIs(normalize_python_layout(normalized, paths), normalized)
