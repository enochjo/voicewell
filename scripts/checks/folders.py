"""The folders check: fails, naming each, when a file sits in a wider folder than what uses it needs, or a folder is
named for the kind of file it holds. It follows Voicewell's own Python imports and the relative ones of TypeScript."""

import os
import re
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

from checkout import ROOT, SEAM_TEST, kept_files
from shape import imported_names, is_module

KINDS = {"utils", "util", "helpers", "helper", "common", "misc", "types", "constants", "hooks", "components"}
# Folders for what several of the folders beside them use.
SHARED = {Path("src/voicewell/shared"), Path("phone_page/page/src/parts"), Path("phone_page/page/src/look")}
SCRIPTS = (".ts", ".tsx")
RELATIVE_IMPORT = re.compile(r"""(?:\bfrom|\bimport)\s*\(?\s*["'](\.[^"']*)["']""")


def users_of_each(files: list[str]) -> dict[Path, set[Path]]:
    """Each kept file, or folder with an `__init__.py`, and every file outside it that imports it or what is in it."""
    kept = {Path(path) for path in files}
    packages = {path.parent for path in kept if path.name == "__init__.py"}
    users: dict[Path, set[Path]] = defaultdict(set)
    for path in sorted(kept):
        for used in imports_of(path) & kept:
            filed = {used} - {used.parent / "__init__.py"} | packages.intersection(used.parents)
            for one in filed:
                if one != path and one not in path.parents:
                    users[one].add(path)
    return users


def imports_of(path: Path) -> set[Path]:
    if path == Path("pyproject.toml"):
        # Each command a person runs enters Voicewell by the module it is named with there.
        commands = tomllib.loads((ROOT / path).read_text())["project"]["scripts"].values()
        return {file for command in commands for file in files_of_module(command.partition(":")[0])}
    if path.suffix == ".py":
        return python_imports(path)
    return script_imports(path) if path.suffix in SCRIPTS else set()


def python_imports(path: Path) -> set[Path]:
    reached = set()
    for module, name in imported_names(str(path)):
        dotted = f"{module}.{name}" if is_module(f"{module}.{name}") else module
        reached |= files_of_module(dotted)
    return reached


def files_of_module(dotted: str) -> set[Path]:
    file = Path("src", *dotted.split("."))
    return {file / "__init__.py", file.with_name(f"{file.name}.py")}


def script_imports(path: Path) -> set[Path]:
    reached = set()
    for named in RELATIVE_IMPORT.findall((ROOT / path).read_text()):
        file = Path(os.path.normpath(path.parent / named))
        reached |= {file, *(file.with_name(file.name + suffix) for suffix in SCRIPTS)}
    return reached


def too_wide(users: dict[Path, set[Path]]) -> list[str]:
    breaches = []
    for filed, by in sorted(users.items()):
        home = filed.parent
        # A test beside what is shared says nothing about who needs it.
        needing = [user for user in by if home not in SHARED or not SEAM_TEST.search(str(user))]
        if not needing:
            continue
        needed = Path(os.path.commonpath([user.parent for user in needing]))
        only_one_side = home in SHARED and home.parent in needed.parents and needed != home
        if home in needed.parents or only_one_side:
            breaches.append(f"{filed} is used only in {needed}, so belongs there, not in {home}")
    return breaches


def named_for_a_kind(files: list[str]) -> list[str]:
    folders = {folder for path in files for folder in Path(path).parents if folder.name.lower() in KINDS}
    return [f"{folder} is named for the kind of file it holds, not its job" for folder in sorted(folders)]


if __name__ == "__main__":
    files = kept_files()
    breaches = [*named_for_a_kind(files), *too_wide(users_of_each(files))]
    print("\n".join(breaches))
    sys.exit(1 if breaches else 0)
