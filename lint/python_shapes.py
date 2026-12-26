import ast
import re
import unicodedata
from collections.abc import Collection, Iterator, Mapping
from pathlib import PurePath

_CONSTANT = re.compile(r"[A-Z][A-Z\d_]*")
_WORD = re.compile(r"\w+")
_CALLED_BY_NAME = {"main", "MEMORY_MB"}
_LENGTHS_OF_TIME = ("_WITHIN", "_AFTER", "_EVERY", "_FOR")
_STANDS_IN = {"adapter.py", "fake.py", "replay.py", "stepped.py"}
_LANGUAGES = PurePath("src/voicewell/shared/languages.py")
_FAKED = PurePath("src/voicewell/faked_voicewell")
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def misshapes(
    python: Mapping[PurePath, str], *, others: Mapping[PurePath, str], tests: Collection[PurePath]
) -> Iterator[str]:
    trees = {path: ast.parse(body) for path, body in python.items()}
    shipped = {path: tree for path, tree in trees.items() if path not in tests}
    fakes = {path: tree for path, tree in trees.items() if path.name in _STANDS_IN}
    yield from _names_only_their_own_file_uses({**shipped, **fakes}, trees=trees, others=others)
    yield from _constants_kept_twice(trees)
    yield from _second_fakes(trees, tests)
    for path, tree in shipped.items():
        yield from _left_out_inputs(path, tree)
        yield from _fields_listed_by_hand(path, tree)
        yield from _lengths_without_a_unit(path, tree)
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


def _names_only_their_own_file_uses(
    offering: Mapping[PurePath, ast.Module], *, trees: Mapping[PurePath, ast.Module], others: Mapping[PurePath, str]
) -> Iterator[str]:
    said = {word for body in others.values() for word in _WORD.findall(body)}
    used = {name for tree in trees.values() for name in _names_taken_from_others(tree)}
    for path, tree in offering.items():
        for name, line in _offered(tree):
            if name not in said and used.isdisjoint((module, name) for module in _ways_to_import(path)):
                yield f"{path}:{line}: hidden: No other file uses {name}. Name it _{name}"


def _ways_to_import(path: PurePath) -> list[str]:
    parts = path.parent.parts if path.name == "__init__.py" else (*path.parent.parts, path.stem)
    return [".".join(parts[start:]) for start in range(len(parts))]


def _offered(tree: ast.Module) -> Iterator[tuple[str, int]]:
    for node in tree.body:
        match node:
            case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) | ast.AnnAssign(target=ast.Name(id=name)):
                named = [name]
            case ast.Assign(targets=targets):
                named = [each.id for target in targets for each in ast.walk(target) if isinstance(each, ast.Name)]
            case _:
                named = []
        for name in named:
            if not name.startswith(("_", "pytest_")) and name not in _CALLED_BY_NAME:
                yield name, node.lineno


def _names_taken_from_others(tree: ast.Module) -> Iterator[tuple[str, str]]:
    modules = {}
    for node in ast.walk(tree):
        match node:
            case ast.ImportFrom(module=str(module), names=names):
                for each in names:
                    yield module, each.name
                    modules[each.asname or each.name] = f"{module}.{each.name}"
            case ast.Import(names=names):
                modules.update({each.asname or each.name: each.name for each in names})
            case _:
                pass
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and (read_from := ast.unparse(node.value)) in modules:
            yield modules[read_from], node.attr


def _fields_listed_by_hand(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict) and len(node.keys) > 2:
            listed = [ast.unparse(key) if key else "" for key in node.keys]
            if listed == [repr(ast.unparse(value).removeprefix("self.")) for value in node.values] and all(
                isinstance(value, ast.Attribute) for value in node.values
            ):
                yield f"{path}:{node.lineno}: fields: A field added later is forgotten here. Call dataclasses.asdict"


def _lengths_without_a_unit(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for name, line, value in _constants(tree):
        is_a_number = isinstance(value, ast.Constant) and isinstance(value.value, int | float)
        if is_a_number and name.endswith(_LENGTHS_OF_TIME):
            yield f"{path}:{line}: units: {name} doesn't say its unit. Make it a timedelta, or end its name in _SECONDS"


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
