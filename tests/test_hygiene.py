"""Code hygiene gates that run with the tests: no unused imports, tidy files, documented modules."""

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY_FILES = sorted([*(ROOT / "airwise").glob("*.py"), ROOT / "server.py", *(ROOT / "tests").glob("*.py")])
WEB_FILES = [*(ROOT / "public").rglob("*.js"), *(ROOT / "public").glob("*.css"), *(ROOT / "public").glob("*.html"),
             *(ROOT / "scripts").glob("*.cjs"), *(ROOT / "tests" / "js").glob("*.js")]
SOURCE_FILES = sorted([*PY_FILES, *WEB_FILES])
MAX_SOURCE_LINE = 120
MAX_TEST_LINE = 140
MAX_FUNCTION_LINES = 45


def imported_names(tree: ast.AST) -> set[str]:
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {(a.asname or a.name).split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names |= {a.asname or a.name for a in node.names}
    return names - {"annotations"}


class HygieneTests(unittest.TestCase):
    def test_no_unused_imports(self):
        for path in PY_FILES:
            source = path.read_text("utf-8")
            used = {n.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Name)}
            used |= {n.value.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
            strings = re.findall(r"['\"]([\w.]+)['\"]", source)  # names used in string annotations
            for name in imported_names(ast.parse(source)):
                self.assertTrue(name in used or name in strings, f"{path.name}: unused import {name}")

    def test_library_modules_have_docstrings(self):
        for path in [*(ROOT / "airwise").glob("*.py"), ROOT / "server.py"]:
            self.assertTrue(ast.get_docstring(ast.parse(path.read_text("utf-8"))), path.name)

    def test_public_functions_and_classes_are_documented_or_tiny(self):
        for path in (ROOT / "airwise").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text("utf-8"))):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                    size = (node.end_lineno or node.lineno) - node.lineno
                    if size > 12 and not node.name.startswith(("do_", "log_")):
                        self.assertTrue(ast.get_docstring(node), f"{path.name}: {node.name} needs a docstring")

    def test_functions_stay_short(self):
        for path in (ROOT / "airwise").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text("utf-8"))):
                if isinstance(node, ast.FunctionDef):
                    size = (node.end_lineno or node.lineno) - node.lineno + 1
                    self.assertLessEqual(size, MAX_FUNCTION_LINES, f"{path.name}: {node.name} is {size} lines")

    def test_no_tabs_trailing_whitespace_or_long_lines(self):
        for path in SOURCE_FILES:
            for number, line in enumerate(path.read_text("utf-8").split("\n"), 1):
                where = f"{path.relative_to(ROOT)}:{number}"
                self.assertNotIn("\t", line, where)
                self.assertEqual(line, line.rstrip(), f"{where} trailing whitespace")
                if path.suffix == ".py":
                    limit = MAX_TEST_LINE if path.parent.name == "tests" else MAX_SOURCE_LINE
                    self.assertLessEqual(len(line), limit, f"{where} is {len(line)} characters")

    def test_files_end_with_one_newline(self):
        for path in SOURCE_FILES:
            text = path.read_text("utf-8")
            if text:
                self.assertTrue(text.endswith("\n") and not text.endswith("\n\n"), path.name)

    def test_no_debug_leftovers(self):
        for path in SOURCE_FILES:
            if path.name == "test_hygiene.py" or path.parent.name == "scripts":
                continue
            for pattern in (r"\bTODO\b", r"\bFIXME\b", r"breakpoint\(", r"console\.log", r"\bprint\("):
                if path.name == "server.py" and pattern == r"\bprint\(":
                    continue
                self.assertIsNone(re.search(pattern, path.read_text("utf-8")), f"{path.name}: {pattern}")


if __name__ == "__main__":
    unittest.main()
