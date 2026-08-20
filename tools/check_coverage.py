from __future__ import annotations

import ast
import sys
import trace
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT / "journatron"
EXCLUDED_FILES = {SOURCE_ROOT / "__main__.py"}

if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))


def main() -> int:
    tracer = trace.Trace(count=True, trace=False, ignoredirs=[sys.prefix, sys.exec_prefix])
    result = tracer.runfunc(_run_tests)
    if not result.wasSuccessful():
        return 1
    counts = tracer.results().counts
    missing: dict[Path, list[int]] = {}
    total_lines = 0
    covered_lines = 0
    for path in sorted(SOURCE_ROOT.glob("*.py")):
        if path in EXCLUDED_FILES:
            continue
        executable = executable_lines(path)
        covered = {line for (filename, line), count in counts.items() if Path(filename).resolve() == path and count > 0}
        file_missing = sorted(executable - covered)
        total_lines += len(executable)
        covered_lines += len(executable) - len(file_missing)
        if file_missing:
            missing[path] = file_missing
    percent = 100.0 if total_lines == 0 else covered_lines / total_lines * 100
    print(f"Coverage: {covered_lines}/{total_lines} executable lines ({percent:.2f}%)")
    if missing:
        for path, lines in missing.items():
            rel = path.relative_to(PROJECT)
            print(f"{rel}: missing {', '.join(str(line) for line in lines)}")
        return 1
    return 0


def _run_tests() -> unittest.TestResult:
    suite = unittest.defaultTestLoader.discover(str(PROJECT / "tests"))
    runner = unittest.TextTestRunner(verbosity=1)
    return runner.run(suite)


def executable_lines(path: Path) -> set[int]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    lines = _statement_lines(tree)
    lines -= _module_assignment_lines(tree)
    lines -= _main_guard_lines(source)
    lines -= _no_cover_lines(source, tree)
    return {line for line in lines if _is_countable_source_line(source, line)}


def _statement_lines(tree: ast.AST) -> set[int]:
    ignored_docstrings = _docstring_lines(tree)
    lines: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Pass)):
            continue
        if node.lineno in ignored_docstrings:
            continue
        lines.add(node.lineno)
    return lines


def _docstring_lines(tree: ast.AST) -> set[int]:
    ignored: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not body or not isinstance(body, list):
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            ignored.update(range(first.lineno, getattr(first, "end_lineno", first.lineno) + 1))
    return ignored


def _module_assignment_lines(tree: ast.AST) -> set[int]:
    return {
        node.lineno
        for node in getattr(tree, "body", [])
        if isinstance(node, (ast.Assign, ast.AnnAssign))
    }


def _main_guard_lines(source: str) -> set[int]:
    tree = ast.parse(source)
    ignored: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and _is_main_guard(node.test):
            for child in node.body:
                ignored.update(range(child.lineno, getattr(child, "end_lineno", child.lineno) + 1))
            ignored.add(node.lineno)
    return ignored


def _no_cover_lines(source: str, tree: ast.AST) -> set[int]:
    source_lines = source.splitlines()
    ignored = {index + 1 for index, line in enumerate(source_lines) if "no cover" in line}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            line = source_lines[node.lineno - 1]
            if "no cover" in line:
                ignored.update(range(node.lineno, getattr(node, "end_lineno", node.lineno) + 1))
    return ignored


def _is_main_guard(node: ast.AST) -> bool:
    if not isinstance(node, ast.Compare) or len(node.ops) != 1 or len(node.comparators) != 1:
        return False
    left = node.left
    right = node.comparators[0]
    return (
        isinstance(node.ops[0], ast.Eq)
        and isinstance(left, ast.Name)
        and left.id == "__name__"
        and isinstance(right, ast.Constant)
        and right.value == "__main__"
    )


def _is_countable_source_line(source: str, line: int) -> bool:
    text = source.splitlines()[line - 1].strip()
    if not text or text in {"...", "pass"}:
        return False
    if text.startswith("#"):
        return False
    return True


if __name__ == "__main__":
    raise SystemExit(main())
