import ast
import re
import tomllib
from collections.abc import Iterator, Mapping
from collections.abc import Set as AbstractSet
from pathlib import PurePath

import grimp

from lint.files import TOP
from lint.folders import used_further_in
from lint.rules import is_test
from lint.typed import module_of

_SHARED = "voicewell.shared"
_FEWEST_LINES = 15
_STANDS_ALONE = frozenset({"__init__.py", "__main__.py", "adapter.py", "command.py", "fake.py", "main.py"})


def misplaced(python: Mapping[PurePath, str]) -> Iterator[str]:
    graph = grimp.build_graph("voicewell", cache_dir=None)
    interfaces = _interfaces(graph)
    yield from _past_a_front_door(graph, interfaces)
    yield from _tested_elsewhere(graph, interfaces)
    outside = {path: body for path, body in python.items() if path.parts[0] != "src" and not is_test(path)}
    yield from _past_a_front_door_from_outside(outside, inner=graph.modules - interfaces)
    yield from _shared_with_nobody(graph, outside)
    yield from _too_small_to_stand_alone(graph, python)
    for module, folder in used_further_in(graph):
        yield f"{_place(module)}:1: folders: Only {folder} uses this. Move it in there"


def _interfaces(graph: grimp.ImportGraph) -> set[str]:
    named = tomllib.loads((TOP / "pyproject.toml").read_text())["tool"]["voicewell"]["seams"]["interfaces"]
    ports = {module.removesuffix(".fake") for module in graph.modules if module.endswith(".fake")}
    return ports.union(*(graph.find_matching_modules(expression) for expression in named))


def _past_a_front_door(graph: grimp.ImportGraph, interfaces: AbstractSet[str]) -> Iterator[str]:
    for module in sorted(graph.modules - interfaces):
        folder = module.rpartition(".")[0]
        for user in sorted(graph.find_modules_that_directly_import(module)):
            if folder and user != folder and not user.startswith((f"{folder}.", "voicewell.test_")):
                yield (
                    f"{_place(user)}:1: seams: This reaches past {folder} to {module}. Have {folder} offer what it needs, "
                    "or move what both use to the folder they share"
                )


def _past_a_front_door_from_outside(outside: Mapping[PurePath, str], *, inner: AbstractSet[str]) -> Iterator[str]:
    for path, body in outside.items():
        for node in ast.walk(ast.parse(body)):
            for module in sorted(inner & set(_imported_by(node))):
                folder = module.rpartition(".")[0]
                line = getattr(node, "lineno", 1)
                yield f"{path}:{line}: seams: This reaches past {folder} to {module}. Have {folder} offer it"


def _imported_by(node: ast.AST) -> list[str]:
    match node:
        case ast.ImportFrom(module=str(module), names=names):
            return [module, *(f"{module}.{each.name}" for each in names)]
        case ast.Import(names=names):
            return [each.name for each in names]
        case _:
            return []


def _tested_elsewhere(graph: grimp.ImportGraph, interfaces: AbstractSet[str]) -> Iterator[str]:
    for test in sorted(graph.modules):
        if not test.rpartition(".")[2].startswith("test_") or graph.find_children(test):
            continue
        program = test.replace(".test_", ".", 1).partition(".test_")[0]
        if program not in graph.modules:
            yield f"{_place(test)}:1: seams: No program beside this test has its name. Move it beside the one it plays"
        for imported in sorted(graph.find_modules_directly_imported_by(test)):
            if imported not in interfaces:
                yield (
                    f"{_place(test)}:1: seams: {imported} is no interface. Test through one that pyproject.toml lists "
                    "under tool.voicewell.seams, or through a port"
                )
            if imported.endswith((".main", ".command")) and not imported.startswith(f"{program}."):
                yield f"{_place(test)}:1: seams: {imported} starts another program. Move the test beside that one"


def _shared_with_nobody(graph: grimp.ImportGraph, outside: Mapping[PurePath, str]) -> Iterator[str]:
    for module in sorted(graph.find_children(_SHARED)):
        whole = {module, *graph.find_descendants(module)}
        importers = {user for part in whole for user in graph.find_modules_that_directly_import(part)} - whole
        folders = {user.split(".")[1] for user in importers}
        folders |= {path.parts[0] for path, body in outside.items() if re.search(rf"\b{re.escape(module)}\b", body)}
        users = sorted(folder for folder in folders if not folder.startswith("test_"))
        if len(users) <= 1:
            only = "".join(users) or "no program"
            yield f"{_place(module)}:1: folders: Only {only} uses this. Move it into the one folder that does"


def _too_small_to_stand_alone(graph: grimp.ImportGraph, python: Mapping[PurePath, str]) -> Iterator[str]:
    for path, body in python.items():
        if path.parts[:2] != ("src", "voicewell") or is_test(path) or path.name in _STANDS_ALONE:
            continue
        users = {user for user in graph.find_modules_that_directly_import(module_of(path)) if ".test_" not in user}
        lines = sum(bool(line.strip()) for line in body.splitlines())
        if len(users) == 1 and lines < _FEWEST_LINES:
            yield (
                f"{path}:1: folders: Only {min(users)} uses these {lines} lines. Write them there, as a file is one more "
                "thing to find"
            )


def _place(module: str) -> str:
    path = f"src/{module.replace('.', '/')}"
    return f"{path}/__init__.py" if (TOP / path).is_dir() else f"{path}.py"
