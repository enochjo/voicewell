"""The comments check, on every Python, shell and TypeScript file git keeps. Run by scripts/check; prints each comment too long
or too wide, and each interface comment naming an issue or a decision record, and exits 1 if there is any."""

import ast
import io
import json
import re
import subprocess
import sys
import tokenize
from pathlib import Path

from checkout import ROOT, is_shell_script, kept_files

FUNCTION_LINES = 2
CLASS_OR_MODULE_LINES = 4
INSIDE_LINES_IN_A_ROW = 2
# In characters. Code is laid out at 120, but no formatter wraps a comment. Those that reviews refused had 165 to 286.
WIDEST_LINE = 160
A_COMMENTS_LINE = re.compile(r"\s*(#|//|/?\*)")
# An issue, pull request, spec or decision record by its number.
NUMBERED = re.compile(r"#\d{2,5}\b|\b(?:ADR|issue|spec)\s+#?\d+|\bdocs/adr/", re.IGNORECASE)
# Marks for a tool, not comments for a reader.
TOOL_MARK = re.compile(r"^#\s*(shellcheck|noqa|type:|pragma|fmt:)")
TYPESCRIPT = (".ts", ".tsx")
# Generated files are checked where they are generated from.
GENERATED = "// Generated from "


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
        breaches += numbered(f"{path.relative_to(ROOT)}:{first.lineno}", first.value.value)
        lines = (first.end_lineno or first.lineno) - first.lineno + 1
        limit = FUNCTION_LINES if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) else CLASS_OR_MODULE_LINES
        if lines > limit:
            name = getattr(node, "name", "the module")
            breaches.append(
                f"{path.relative_to(ROOT)}:{first.lineno}: {name}'s docstring has {lines} lines, over {limit}"
            )
    return breaches


def numbered(where: str, comment: str) -> list[str]:
    return [f"{where}: an interface comment names {found[0]}" for found in NUMBERED.finditer(comment)]


def lines_too_wide(path: Path, source: str) -> list[str]:
    """Each line of `source` that starts as a comment, or in Python is in a docstring, and is too wide."""
    commented = {number for number, line in enumerate(source.splitlines(), start=1) if A_COMMENTS_LINE.match(line)}
    if path.suffix == ".py":
        for node in ast.walk(ast.parse(source, filename=str(path))):
            match node:
                case ast.Expr(value=ast.Constant(value=str())):
                    commented |= set(range(node.lineno, (node.end_lineno or node.lineno) + 1))
                case _:
                    pass
    return [
        f"{path.relative_to(ROOT)}:{number}: a comment's line has {len(line)} characters, over {WIDEST_LINE}"
        for number, line in enumerate(source.splitlines(), start=1)
        if number in commented and len(line) > WIDEST_LINE
    ]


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


def typescript_breaches(paths: list[Path]) -> list[str]:
    if not paths:
        return []
    read = subprocess.run(
        ["node", "scripts/checks/typescript_comments.mjs", *map(str, paths)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    breaches = []
    limits = {"module": CLASS_OR_MODULE_LINES, "class": CLASS_OR_MODULE_LINES, "function": FUNCTION_LINES}
    for path, runs in json.loads(read).items():
        named = Path(path).relative_to(ROOT)
        for run in runs:
            if run["of"] in limits:
                breaches += numbered(f"{named}:{run['line']}", run["text"])
            limit = limits.get(run["of"], INSIDE_LINES_IN_A_ROW)
            if run["lines"] <= limit:
                continue
            if run["of"] in ("inside", "setting"):
                breaches.append(f"{named}:{run['line']}: {run['lines']} comment lines in a row, over {limit}")
            else:
                whose = f"{run['name']}'s" if run.get("name") else f"the {run['of']}'s"
                breaches.append(f"{named}:{run['line']}: {whose} comment has {run['lines']} lines, over {limit}")
    return breaches


def check_comments() -> int:
    breaches = []
    files = kept_files()
    typescript = [
        ROOT / name
        for name in files
        if name.endswith(TYPESCRIPT) and not (ROOT / name).read_text().startswith(GENERATED)
    ]
    breaches += typescript_breaches(typescript)
    for path in typescript:
        breaches += lines_too_wide(path, path.read_text())
    for name in files:
        path = ROOT / name
        if name.endswith(".py"):
            source = path.read_text()
            breaches += docstring_breaches(path, source)
            breaches += runs_over_limit(path, python_comment_lines(source))
            breaches += lines_too_wide(path, source)
        elif is_shell_script(name):
            breaches += runs_over_limit(path, shell_comment_lines(path.read_text()))
            breaches += lines_too_wide(path, path.read_text())
    for breach in breaches:
        print(breach)
    return 1 if breaches else 0


if __name__ == "__main__":
    sys.exit(check_comments())
