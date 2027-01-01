import ast
import builtins
import re
from collections.abc import Iterator, Mapping
from pathlib import PurePath
from typing import override

from lint.python_shapes import saved_records
from lint.rules import stands_in

_SETTING = re.compile(r"[A-Z][A-Z\d]*(?:_[A-Z\d]+)+")
_TOPS = frozenset({"main", "command", "__main__", "adapter"})
_ANY_FAILURE = "Exception"
_FEWEST_NAMES = 2
_TAKES_A_SIGN_OFF = frozenset({"removeprefix", "removesuffix", "strip", "lstrip", "rstrip", "replace"})
_ONE_PLACE = "Let one place meet it, and give the others its answer"
_TRIED = "Wrap the work in tried(), of shared/tasks.py"


def kept_twice(python: Mapping[PurePath, str]) -> Iterator[str]:
    trees = {path: ast.parse(body) for path, body in python.items()}
    yield from _facts_kept_twice(trees)
    yield from _fields_as_text(trees)
    yield from _settings_as_text(trees)
    yield from _failures_met_twice(trees)
    yield from _numbers_as_text(trees)


def _program(path: PurePath) -> str:
    if path.parts[:2] != ("src", "voicewell"):
        return str(path)
    inside = path.with_suffix("").parts[2:]
    if inside[-1] in _TOPS:
        return "/".join(inside)
    return "/".join(inside[:2]) if inside[0] == "shared" or "trials" in inside else inside[0]


def _classes(tree: ast.Module) -> Iterator[ast.ClassDef]:
    return (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef))


def _fields(record: ast.ClassDef) -> list[str]:
    return [
        field.target.id
        for field in record.body
        if isinstance(field, ast.AnnAssign) and isinstance(field.target, ast.Name)
    ]


def _facts_kept_twice(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    first: dict[tuple[str, str], tuple[PurePath, str]] = {}
    for path, tree in trees.items():
        for keeper in _classes(tree):
            for fact, line in _facts(keeper):
                kept_in, by = first.setdefault((_program(path), fact), (path, keeper.name))
                if (kept_in, by) != (path, keeper.name):
                    yield f"{path}:{line}: facts: {by} in {kept_in} keeps {fact} too. Keep one fact in one, or name each for what it is"


def _facts(keeper: ast.ClassDef) -> Iterator[tuple[str, int]]:
    for node in its_own(keeper):
        match node:
            case (
                ast.Assign(targets=[ast.Attribute(value=ast.Name(id="self"), attr=fact)], value=value)
                | ast.AnnAssign(target=ast.Attribute(value=ast.Name(id="self"), attr=fact), value=ast.expr() as value)
            ) if _is_yes_or_no(value):
                yield fact.strip("_"), node.lineno
            case _:
                pass


def its_own(node: ast.AST) -> Iterator[ast.AST]:
    for inner in ast.iter_child_nodes(node):
        if not isinstance(inner, ast.ClassDef):
            yield inner
            yield from its_own(inner)


def _is_yes_or_no(value: ast.expr) -> bool:
    if isinstance(value, ast.Call):
        return ast.unparse(value.func).rpartition(".")[2] in {"Event", "create_future"}
    return isinstance(value, ast.Constant) and isinstance(value.value, bool)


def _fields_as_text(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    records = {
        (_program(path), frozenset(fields)): f"{record.name} in {path}"
        for path, tree in trees.items()
        for record in _classes(tree)
        if len(fields := _fields(record)) >= _FEWEST_NAMES
    }
    for path, tree in trees.items():
        for node in ast.walk(tree):
            match node:
                case ast.Dict(keys=listed) | ast.List(elts=listed) | ast.Tuple(elts=listed) | ast.Set(elts=listed):
                    named = [each.value for each in listed if isinstance(each, ast.Constant)]
                    record = records.get((_program(path), frozenset(map(str, named))))
                    if record is not None and len(named) == len(listed):
                        yield f"{path}:{node.lineno}: fields: This repeats the names {record} gives its fields. Use the record"
                case _:
                    pass


def _settings_as_text(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    declared = {
        field.upper(): f"{record.name} in {path}"
        for path, tree in trees.items()
        for record in _classes(tree)
        for field in _fields(record)
    }
    first: dict[str, tuple[PurePath, int]] = {}
    for path, tree in trees.items():
        for node in ast.walk(tree):
            for name, line in _looked_up(node):
                kept_in, at = first.setdefault(name, (path, line))
                if name in declared:
                    yield (
                        f"{path}:{line}: settings: {declared[name]} declares {name}. Write it with as_environment and "
                        "read it with read_settings"
                    )
                elif _program(kept_in) != _program(path):
                    yield f"{path}:{line}: settings: {kept_in}:{at} says {name} too. Declare it in a record that both use"


def _looked_up(node: ast.AST) -> Iterator[tuple[str, int]]:
    match node:
        case ast.Subscript(slice=key) | ast.Call(func=ast.Attribute(attr="get"), args=[key, *_]):
            keys = [key]
        case ast.Dict(keys=named):
            keys = [each for each in named if each is not None]
        case _:
            keys = []
    for key in keys:
        if isinstance(key, ast.Constant) and isinstance(key.value, str) and _SETTING.fullmatch(key.value):
            yield key.value, key.lineno


def _failures_met_twice(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    met: dict[tuple[str, str], tuple[PurePath, int]] = {}
    for path, tree in trees.items():
        if path.stem in _TOPS:
            continue
        for handler, mend in _met(tree):
            for failure in _failures(handler):
                kept_in, at = met.setdefault((_program(path), failure), (path, handler.lineno))
                if (kept_in, at) != (path, handler.lineno):
                    yield f"{path}:{handler.lineno}: failures: {kept_in}:{at} meets {failure} too. {mend}"


def _met(tree: ast.Module) -> Iterator[tuple[ast.ExceptHandler, str]]:
    for attempt in (node for node in ast.walk(tree) if isinstance(node, ast.Try)):
        waits = any(isinstance(node, ast.Await) for each in attempt.body for node in ast.walk(each))
        for handler in (each for each in attempt.handlers if not _passes_it_on(each)):
            yield handler, _TRIED if waits and _ANY_FAILURE in _failures(handler) else _ONE_PLACE


def _passes_it_on(handler: ast.ExceptHandler) -> bool:
    return any(isinstance(node, ast.Raise) for node in handler.body)


def _failures(handler: ast.ExceptHandler) -> list[str]:
    caught = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    named = [ast.unparse(each).rpartition(".")[2] for each in caught if each is not None]
    return [name for name in named if name == _ANY_FAILURE or not hasattr(builtins, name)]


def _numbers_as_text(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    saved = saved_records(trees)
    for path, tree in trees.items():
        if path.stem == "adapter" or stands_in(path):
            continue
        at_home = {
            id(node)
            for record in _classes(tree)
            if record.name in saved or _writes_itself(record)
            for node in ast.walk(record)
        }
        for node in (each for each in ast.walk(tree) if id(each) not in at_home):
            match node:
                case ast.Call(func=ast.Name(id="Decimal" | "int" | "float"), args=[text]) if _had_a_sign(text):
                    yield (
                        f"{path}:{node.lineno}: numbers: This reads a number back out of words. Hand over the number "
                        "itself. Only the class whose __str__ writes it reads what someone typed, and only a saved "
                        "record reads its own old words"
                    )
                case _:
                    pass


def _writes_itself(record: ast.ClassDef) -> bool:
    return any(isinstance(each, ast.FunctionDef) and each.name == "__str__" for each in record.body)


def _had_a_sign(text: ast.expr) -> bool:
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in _TAKES_A_SIGN_OFF
        and bool(node.args)
        for node in ast.walk(text)
    )


def formats_written_twice(python: Mapping[PurePath, str]) -> Iterator[str]:
    first: dict[str, tuple[PurePath, int]] = {}
    for path, body in python.items():
        for choice in (node for node in ast.walk(ast.parse(body)) if isinstance(node, ast.IfExp)):
            if isinstance(choice.body, ast.JoinedStr) or isinstance(choice.orelse, ast.JoinedStr):
                line = choice.lineno
                kept_in, at = first.setdefault(ast.dump(_Nameless().visit(choice)), (path, line))
                if kept_in != path:
                    yield f"{path}:{line}: formats: {kept_in}:{at} writes the same text by the same condition. Write it in one function"


class _Nameless(ast.NodeTransformer):
    @override
    def visit(self, node: ast.AST) -> ast.AST:
        if isinstance(node, ast.Name | ast.Attribute | ast.Subscript):
            return ast.Name("")
        return self.generic_visit(node)
