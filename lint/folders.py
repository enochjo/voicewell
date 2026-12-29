from collections import Counter
from collections.abc import Collection, Iterator
from pathlib import PurePath

import grimp

_OURS = frozenset({"src", "scripts", "lint", "phone_page"})
_SAYS_NOTHING = frozenset({"util", "utils", "helper", "helpers", "common", "misc", "lib", "libs", "stuff", "general"})
_HOOKS = "hooks"


def misfiled(paths: Collection[PurePath]) -> Iterator[str]:
    ours = [path for path in paths if path.parts[0] in _OURS]
    held = Counter(each.parent for each in {inner for path in ours for inner in (path, *path.parents)})
    for path in ours:
        if held[path.parent] == 1 and path.parent.name != _HOOKS:
            yield f"{path}:1: folders: {path.parent}/ holds this alone. Move it up a folder"
        for part in {*path.parent.parts, path.name.partition(".")[0]} & _SAYS_NOTHING:
            yield f"{path}:1: folders: {part} says nothing of what this does. Name it for its job"


def used_further_in(graph: grimp.ImportGraph) -> Iterator[tuple[str, str]]:
    for module in sorted(graph.modules):
        folder = f"{module.rpartition('.')[0]}."
        if folder == "." or ".test_" in module or graph.find_children(module):
            continue
        users = {user for user in graph.find_modules_that_directly_import(module) if ".test_" not in user}
        inner = {user.removeprefix(folder).partition(".")[0] if user.startswith(folder) else "" for user in users}
        if len(inner) == 1 and (one := next(iter(inner))) and graph.find_children(f"{folder}{one}"):
            yield module, f"{folder}{one}"
