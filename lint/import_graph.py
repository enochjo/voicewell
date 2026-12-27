import re
import tomllib
from collections.abc import Iterator, Mapping
from pathlib import PurePath

import grimp

from lint.files import TOP
from lint.rules import is_test

_SHARED = "voicewell.shared"


def misplaced(python: Mapping[PurePath, str]) -> Iterator[str]:
    graph = grimp.build_graph("voicewell", cache_dir=None)
    yield from _past_an_interface(graph)
    outside = {path: body for path, body in python.items() if path.parts[0] != "src" and not is_test(path)}
    yield from _shared_with_nobody(graph, outside)


def _past_an_interface(graph: grimp.ImportGraph) -> Iterator[str]:
    named = tomllib.loads((TOP / "pyproject.toml").read_text())["tool"]["voicewell"]["seams"]["interfaces"]
    interfaces = {module for expression in named for module in graph.find_matching_modules(expression)}
    ports = {module.removesuffix(".fake") for module in graph.modules if module.endswith(".fake")}
    for test in sorted(graph.modules):
        if not test.rpartition(".")[2].startswith("test_") or graph.find_children(test):
            continue
        program = test.replace(".test_", ".", 1).partition(".test_")[0]
        if program not in graph.modules:
            yield f"{_place(test)}:1: seams: No program beside this test has its name. Move it beside the one it plays"
        for imported in sorted(graph.find_modules_directly_imported_by(test)):
            if imported not in interfaces | ports:
                yield (
                    f"{_place(test)}:1: seams: {imported} is no interface. Test through one that pyproject.toml lists "
                    "under tool.voicewell.seams, or through a port"
                )
            if imported.endswith((".main", ".command")) and not imported.startswith(f"{program}."):
                yield f"{_place(test)}:1: seams: {imported} starts another program. Move the test beside that one"


def _shared_with_nobody(graph: grimp.ImportGraph, outside: Mapping[PurePath, str]) -> Iterator[str]:
    for module in sorted(graph.find_children(_SHARED)):
        whole = {module, *graph.find_descendants(module)}
        importers = {user for part in whole for user in graph.find_modules_that_directly_import(part)}
        folders = {user.split(".")[1] for user in importers}
        folders |= {path.parts[0] for path, body in outside.items() if re.search(rf"\b{re.escape(module)}\b", body)}
        users = sorted(folder for folder in folders if folder != "shared" and not folder.startswith("test_"))
        if len(users) <= 1:
            only = "".join(users) or "no program"
            yield f"{_place(module)}:1: folders: Only {only} uses this. Move it into the one folder that does"


def _place(module: str) -> str:
    path = f"src/{module.replace('.', '/')}"
    return f"{path}/__init__.py" if (TOP / path).is_dir() else f"{path}.py"
