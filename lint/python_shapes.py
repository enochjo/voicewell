import ast
import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Iterator, Mapping
from pathlib import PurePath

_CONSTANT = re.compile(r"[A-Z][A-Z\d_]*")
_WORD = re.compile(r"\w+")
_STANDS_IN = {"adapter.py", "fake.py", "replay.py", "stepped.py"}
_LANGUAGES = PurePath("src/voicewell/shared/languages.py")
_FAKED = PurePath("src/voicewell/faked_voicewell")
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def misshapes(
    python: Mapping[PurePath, str], others: Mapping[PurePath, str], tests: Collection[PurePath]
) -> Iterator[str]:
    trees = {path: ast.parse(body) for path, body in python.items()}
    shipped = {path: tree for path, tree in trees.items() if path not in tests}
    yield from _constants_only_their_own_file_uses(shipped, {**python, **others})
    yield from _constants_kept_twice(trees)
    yield from _second_fakes(trees, tests)
    for path, tree in shipped.items():
        yield from _left_out_inputs(path, tree)
        if path != _LANGUAGES and not path.is_relative_to(_FAKED):
            yield from _marks_of_languages(path, tree)


def _constants(tree: ast.Module) -> Iterator[tuple[str, int, ast.expr]]:
    for node in tree.body:
        match node:
            case (
                ast.Assign(targets=[ast.Name(id=name)], value=value)
                | ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value)
            ) if _CONSTANT.fullmatch(name.lstrip("_")):
                yield name, node.lineno, value
            case _:
                pass


def _constants_only_their_own_file_uses(
    shipped: Mapping[PurePath, ast.Module], code: Mapping[PurePath, str]
) -> Iterator[str]:
    files_with = Counter(word for body in code.values() for word in set(_WORD.findall(body)))
    for path, tree in shipped.items():
        for name, line, _ in _constants(tree):
            if not name.startswith("_") and files_with[name] == 1:
                yield f"{path}:{line}: hidden: No other file uses {name}. Name it _{name}"


def _constants_kept_twice(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    first: dict[tuple[PurePath, str, str], tuple[PurePath, int]] = {}
    for path, tree in trees.items():
        for name, line, value in _constants(tree):
            kept = first.setdefault((path.parent, name.lstrip("_"), ast.dump(value)), (path, line))
            if kept[0] != path:
                yield f"{path}:{line}: names: {kept[0]}:{kept[1]} keeps the same {name}. Keep it in one file of the folder"


def _second_fakes(trees: Mapping[PurePath, ast.Module], tests: Collection[PurePath]) -> Iterator[str]:
    ports = {}
    for path, tree in trees.items():
        if path.name == "__init__.py" and path.parent / "fake.py" in trees:
            for port in _classes(tree):
                if "Protocol" in map(ast.unparse, port.bases) and _asked_of(port):
                    ports[port.name] = _asked_of(port)
    fakes = {fake.name for path, tree in trees.items() if path.name in _STANDS_IN for fake in _classes(tree)}
    for path in tests:
        if path.name in _STANDS_IN:
            continue
        for made in _classes(trees[path]):
            bases = set(map(ast.unparse, made.bases))
            stands_for = sorted(bases & fakes) or [port for port, asked in ports.items() if asked <= _asked_of(made)]
            if "Protocol" not in bases and stands_for:
                yield (
                    f"{path}:{made.lineno}: fakes: {made.name} is a second stand-in for {' and '.join(stands_for)}. "
                    "Give the port's one fake what this needs"
                )


def _classes(tree: ast.Module) -> list[ast.ClassDef]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]


def _asked_of(made: ast.ClassDef) -> set[str]:
    return {each.name for each in made.body if isinstance(each, _FUNCTIONS) and not each.name.startswith("_")}


def _left_out_inputs(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if not isinstance(node, _FUNCTIONS) or _is_override(node):
            continue
        for default in (*node.args.defaults, *node.args.kw_defaults):
            if isinstance(default, ast.Constant) and default.value is None:
                yield (
                    f"{path}:{default.lineno}: inputs: {node.name} does something else when this input is left out. "
                    "Require it, or write two functions"
                )


def _is_override(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(ast.unparse(marked).rpartition(".")[2] == "override" for marked in function.decorator_list)


def _marks_of_languages(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            marks = {mark for mark in node.value if ord(mark) > 127 and unicodedata.category(mark) == "Po"}
            if len(marks) > 1:
                yield (
                    f"{path}:{node.lineno}: languages: This lists the marks of some languages, and misses the others'. "
                    r"Match them by a Unicode property, such as \p{Terminal_Punctuation}"
                )
