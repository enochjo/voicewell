import ast
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from itertools import combinations
from pathlib import PurePath

from lint.rules import stands_in
from lint.waiting import changes_by_method

_MOST_HANDS = 4
_ONE_CHANGE = ast.Assign | ast.AnnAssign | ast.AugAssign | ast.Delete | ast.Expr
_VERSION = "version"


def changed_in_many_places(python: Mapping[PurePath, str]) -> Iterator[str]:
    trees = {path: ast.parse(body) for path, body in python.items()}
    ours = {path: tree for path, tree in trees.items() if not stands_in(path)}
    for path, tree in ours.items():
        yield from _by_many_hands(path, tree)
        yield from _together(path, tree)
    yield from _based_on_another_version(ours)
    yield from _settled_twice(ours)


def _classes(tree: ast.Module) -> list[ast.ClassDef]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]


def _by_many_hands(path: PurePath, tree: ast.Module) -> Iterator[str]:
    for keeper in _classes(tree):
        hands = _hands_on(keeper)
        for fact, methods in hands.items():
            if len(methods) > _MOST_HANDS:
                yield (
                    f"{path}:{keeper.lineno}: many-hands: {len(methods)} methods of {keeper.name} change {fact}: "
                    f"{', '.join(methods)}. One that only sets it counts as those who call it. What must follow a change is soon left out of one. Let at most {_MOST_HANDS} "
                    "change it, each doing all that follows, or move it to a class of its own"
                )


def _hands_on(keeper: ast.ClassDef) -> Mapping[str, Sequence[str]]:
    changes = changes_by_method(keeper)
    methods = {each.name: each for each in keeper.body if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef)}
    only_set = {name for name, facts in changes.items() if facts and _only_sets(methods[name])}
    hands: defaultdict[str, dict[str, None]] = defaultdict(dict)
    for name, facts in changes.items():
        for fact in facts:
            hands[fact] |= dict.fromkeys(_who_decides(name, methods, only_set))
    return {fact: [*deciders] for fact, deciders in hands.items()}


def _only_sets(method: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return method.name.startswith("_") and len(method.body) == 1 and isinstance(method.body[0], _ONE_CHANGE)


def _who_decides(
    name: str, methods: Mapping[str, ast.FunctionDef | ast.AsyncFunctionDef], only_set: AbstractSet[str]
) -> list[str]:
    if name not in only_set:
        return [name]
    askers = [other for other, method in methods.items() if other != name and name in _asked_of_itself(method)]
    return [decider for asker in askers for decider in _who_decides(asker, methods, only_set - {name})] or [name]


def _asked_of_itself(method: ast.AST) -> set[str]:
    return {
        node.attr
        for node in ast.walk(method)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self"
    }


def _together(path: PurePath, tree: ast.Module) -> Iterator[str]:
    first: dict[tuple[str, str], int] = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and ast.unparse(node.func) == "replace"):
            continue
        changed = sorted(f"{each.arg}={ast.unparse(each.value)}" for each in node.keywords if each.arg is not None)
        again = [at for pair in combinations(changed, 2) if (at := first.setdefault(pair, node.lineno)) != node.lineno]
        if again:
            yield (
                f"{path}:{node.lineno}: changed-together: Line {again[0]} changes the same fields together. Change them in "
                "one function, so that none is forgotten"
            )


def _based_on_another_version(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    changes = {
        change.name: (path, fields.index(_VERSION))
        for path, tree in trees.items()
        for change in _classes(tree)
        if _VERSION in (fields := [name for name, _ in _fields(change)])
        and "None" in dict(_fields(change))[_VERSION].split(" | ")
    }
    homes = {path for path, _ in changes.values()}
    for path, tree in trees.items():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            made = ast.unparse(node.func).rpartition(".")[2]
            home, place = changes.get(made, (None, len(node.args)))
            is_changed = made == "replace" and path not in homes
            given = [each.value for each in node.keywords if each.arg == _VERSION] or node.args[place : place + 1]
            says_which = any(not (isinstance(each, ast.Constant) and each.value is None) for each in given)
            if says_which and (is_changed or home not in {None, path}):
                yield (
                    f"{path}:{node.lineno}: based-on: This says which version a change is based on, and one found while "
                    "writing always counts as current. Have the module that declares the change say it, from what was read"
                )


def _fields(record: ast.ClassDef) -> list[tuple[str, str]]:
    return [
        (field.target.id, ast.unparse(field.annotation))
        for field in record.body
        if isinstance(field, ast.AnnAssign) and isinstance(field.target, ast.Name)
    ]


def _settled_twice(trees: Mapping[PurePath, ast.Module]) -> Iterator[str]:
    ours = {made.name for tree in trees.values() for made in _classes(tree)}
    first: dict[str, tuple[PurePath, int]] = {}
    for path, tree in trees.items():
        for node in ast.walk(tree):
            match node:
                case ast.IfExp(
                    test=ast.Call(func=ast.Name(id="isinstance"), args=[ast.Name(id=answer), ast.Name(id=kind)]),
                    orelse=ast.Name(id=rest),
                ) if rest == answer and kind in ours:
                    settled_in, at = first.setdefault(kind, (path, node.lineno))
                case _:
                    continue
            if settled_in != path:
                yield (
                    f"{path}:{node.lineno}: settled-twice: {settled_in}:{at} takes a {kind} out of an answer and hands on "
                    "the rest too. Give the whole answer to one function that both ask"
                )
