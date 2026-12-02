"""Checks that every install naming the session's group also names torch-cuda, PyTorch's GPU build (scripts/check).

PyTorch isn't in the session's group but in torch-cpu or torch-cuda (pyproject.toml). An install that names the
session's group without torch-cuda gets no PyTorch from the lock file, and on RunPod's template that goes unnoticed,
since the template carries one. So every such command must also name torch-cuda.

Reads whole commands in the repository's tracked shell scripts and Python files: a shell command continued over
several lines, and a Python argument list or command string. Prints each command that names the session's group
without torch-cuda, with its file and first line, and exits 1 if there is any.
"""

import ast
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

SESSION_GROUP = re.compile(r"--group[= ]+session(?![\w-])")
CUDA_GROUP = re.compile(r"--group[= ]+torch-cuda(?![\w-])")


def shell_commands(text: str) -> Iterator[tuple[int, str]]:
    """Each command with the line it starts on, its continued lines joined; comment lines are skipped."""
    start, parts = 0, list[str]()
    for number, line in enumerate(text.splitlines(), start=1):
        if not parts:
            start = number
        if line.endswith("\\"):
            parts.append(line[:-1])
            continue
        command = " ".join([*parts, line])
        parts = []
        if not command.lstrip().startswith("#"):
            yield start, command


def python_commands(text: str) -> Iterator[tuple[int, str]]:
    """Each list's or tuple's strings joined by spaces, and each other string but docstrings, with its line."""
    tree = ast.parse(text)
    docstrings = {
        id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    in_lists: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.List | ast.Tuple):
            strings = [e for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            if strings:
                in_lists.update(id(string) for string in strings)
                yield node.lineno, " ".join(str(string.value) for string in strings)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in in_lists | docstrings:
            yield node.lineno, node.value


def is_shell_script(path: Path) -> bool:
    if path.suffix == ".sh":
        return True
    with path.open("rb") as file:
        first_line = file.readline()
    return first_line.startswith(b"#!") and first_line.rstrip().endswith((b"bash", b"/sh"))


def commands_missing_cuda() -> Iterator[str]:
    tracked = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True, text=True).stdout
    for name in sorted(filter(None, tracked.split("\0"))):
        path = Path(name)
        if not path.is_file():
            continue
        if path.suffix == ".py":
            commands = python_commands(path.read_text())
        elif is_shell_script(path):
            commands = shell_commands(path.read_text())
        else:
            continue
        for line, command in commands:
            if SESSION_GROUP.search(command) and not CUDA_GROUP.search(command):
                yield f"{name}:{line}: {command.strip()}"


if __name__ == "__main__":
    missing = list(commands_missing_cuda())
    print("\n".join(missing))
    sys.exit(1 if missing else 0)
