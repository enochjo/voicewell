import ast
from collections import defaultdict
from collections.abc import Iterator, Mapping
from itertools import combinations
from pathlib import PurePath

from lint.rules import stands_in
from lint.waiting import changes_by_method

_MOST_HANDS = 4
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
        hands: defaultdict[str, list[str]] = defaultdict(list)
        for method, facts in changes_by_method(keeper).items():
            for fact in facts:
                hands[fact].append(method)
        for fact, methods in hands.items():
            if len(methods) > _MOST_HANDS:
                yield (
                    f"{path}:{keeper.lineno}: many-hands: {len(methods)} methods of {keeper.name} change {fact}: "
                    f"{', '.join(methods)}. What must follow a change is soon left out of one. Let at most {_MOST_HANDS} "
                    "change it, each doing all that follows, or move it to a class of its own"
                )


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
