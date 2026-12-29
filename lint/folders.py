from collections import Counter
from collections.abc import Collection, Iterator, Mapping
from pathlib import PurePath

import grimp

from lint.rules import MOST_LINES

_OURS = frozenset({"src", "scripts", "lint", "phone_page"})
_SAYS_NOTHING = frozenset(
    {
        *(
            "base",
            "common",
            "general",
            "handler",
            "handlers",
            "helper",
            "helpers",
            "lib",
            "libs",
            "manager",
            "managers",
        ),
        *("misc", "stuff", "tool", "toolbox", "toolkit", "tools", "util", "utilities", "utils", "various"),
    }
)
_PACKAGE = "__init__.py"
_STANDS_BESIDE = frozenset({"adapter.py", "fake.py"})
_HOOKS = "hooks"


def misfiled(paths: Collection[PurePath], lengths: Mapping[PurePath, int]) -> Iterator[str]:
    ours = [path for path in paths if path.parts[0] in _OURS]
    held = Counter(each.parent for each in {inner for path in ours for inner in (path, *path.parents)})
    for path in ours:
        if held[path.parent] == 1 and path.parent.name != _HOOKS:
            yield f"{path}:1: folders: {path.parent}/ holds this alone. Move it up a folder"
        for part in {*path.parent.parts, path.name.partition(".")[0]} & _SAYS_NOTHING:
            yield f"{path}:1: folders: {part} says nothing of what this does. Name it for its job"

    yield from _split_for_nothing(ours, lengths)


def _split_for_nothing(ours: Collection[PurePath], lengths: Mapping[PurePath, int]) -> Iterator[str]:
    for package in (path for path in ours if path.name == _PACKAGE):
        beside = [path for path in ours if package.parent in path.parents and path != package]
        together = sum(lengths.get(path, 0) for path in (package, *beside))
        for path in beside if len(beside) == 1 and together <= MOST_LINES else ():
            if path.suffix == ".py" and path.name not in _STANDS_BESIDE:
                yield (
                    f"{path}:1: folders: {package.parent}/ holds this and __init__.py alone, {together} lines together. Make "
                    f"the two one file, {package.parent}.py"
                )


def used_further_in(graph: grimp.ImportGraph) -> Iterator[tuple[str, str]]:
    for module in sorted(graph.modules):
        folder = f"{module.rpartition('.')[0]}."
        if folder == "." or ".test_" in module or graph.find_children(module):
            continue
        users = {user for user in graph.find_modules_that_directly_import(module) if ".test_" not in user}
        inner = {user.removeprefix(folder).partition(".")[0] if user.startswith(folder) else "" for user in users}
        if len(inner) == 1 and (one := next(iter(inner))) and graph.find_children(f"{folder}{one}"):
            yield module, f"{folder}{one}"
