"""The comment-length check (CODING_STANDARDS.md, An interface comment states its promise, briefly; An inside comment
says why, in a line). Run by scripts/check; prints each comment over its length and exits 1 if any is."""

import ast
import io
import re
import subprocess
import sys
import tokenize
from pathlib import Path

from project_settings import ROOT

FUNCTION_LINES = 2
CLASS_OR_MODULE_LINES = 4
INSIDE_LINES_IN_A_ROW = 2
SHELL_FIRST_LINE = re.compile(r"^#!.*[/ ](ba)?sh( |$)")
# Marks for a tool, not comments for a reader.
TOOL_MARK = re.compile(r"^#\s*(shellcheck|noqa|type:|pragma|fmt:)")


def kept_files() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "src", "scripts"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [ROOT / path for path in listed.splitlines() if (ROOT / path).is_file()]


def docstring_breaches(path: Path, source: str) -> list[str]:
    breaches = []
    tree = ast.parse(source, filename=str(path))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) or not node.body:
            continue
        first = node.body[0]
        if not (
            isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str)
        ):
            continue
        lines = (first.end_lineno or first.lineno) - first.lineno + 1
        limit = FUNCTION_LINES if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) else CLASS_OR_MODULE_LINES
        if lines > limit:
            name = getattr(node, "name", "the module")
            breaches.append(
                f"{path.relative_to(ROOT)}:{first.lineno}: {name}'s docstring has {lines} lines, over {limit}"
            )
    return breaches


def runs_over_limit(path: Path, comment_lines: list[int]) -> list[str]:
    breaches = []
    start = previous = None
    for line in [*sorted(set(comment_lines)), None]:
        if line is not None and previous is not None and line == previous + 1:
            previous = line
            continue
        if start is not None and previous is not None and previous - start + 1 > INSIDE_LINES_IN_A_ROW:
            count = previous - start + 1
            breaches.append(
                f"{path.relative_to(ROOT)}:{start}: {count} comment lines in a row, over {INSIDE_LINES_IN_A_ROW}"
            )
        start = previous = line
    return breaches


def python_comment_lines(source: str) -> list[int]:
    return [
        token.start[0]
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT and not TOOL_MARK.match(token.string)
    ]


def shell_comment_lines(source: str) -> list[int]:
    return [
        number
        for number, line in enumerate(source.splitlines(), start=1)
        if number > 1 and line.lstrip().startswith("#") and not TOOL_MARK.match(line.lstrip())
    ]


def check_comment_lengths() -> int:
    breaches = []
    for path in kept_files():
        if path.suffix == ".py":
            source = path.read_text()
            breaches += docstring_breaches(path, source)
            breaches += runs_over_limit(path, python_comment_lines(source))
        elif path.suffix == ".sh" or (not path.suffix and SHELL_FIRST_LINE.match(path.read_text().split("\n", 1)[0])):
            breaches += runs_over_limit(path, shell_comment_lines(path.read_text()))
    for breach in breaches:
        print(breach)
    if breaches:
        print(
            "An interface comment states its promise, briefly, and an inside comment says why, in a line: cut each to "
            "what callers may rely on, or to the reason (CODING_STANDARDS.md)."
        )
    return 1 if breaches else 0


if __name__ == "__main__":
    sys.exit(check_comment_lengths())
