import ast
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePath

from lint.files import module_of
from lint.one_place import its_own
from lint.rules import stands_in
from lint.waiting import begun_as, changes_by_method, decides, ever_waits, other_names

_KIND = re.compile(r"= (\w+)\(|\w: '?(\w+)")
_DRAWS_LOTS = "default_rng"
_COME_IN_AN_ORDER = 2


@dataclass(frozen=True, eq=False)
class _Class:
    path: PurePath
    node: ast.ClassDef

    @cached_property
    def methods(self) -> Mapping[str, ast.FunctionDef | ast.AsyncFunctionDef]:
        return {part.name: part for part in self.node.body if isinstance(part, ast.FunctionDef | ast.AsyncFunctionDef)}

    @cached_property
    def changes(self) -> Mapping[str, AbstractSet[str]]:
        by_itself = changes_by_method(self.node)
        return {
            name: {fact for each in self._reached(name) for fact in by_itself.get(each, ())} for name in self.methods
        }

    def _reached(self, method: str) -> set[str]:
        reached, further = set[str](), {method}
        while further:
            reached |= further
            used = [_fact_of(node, {}) for name in further for node in ast.walk(self.methods[name])]
            further = {name for name in used if name is not None and name in self.methods} - reached
        return reached

    @cached_property
    def is_a_decider(self) -> bool:
        return decides(self.path) and not ever_waits(self.node) and any(self.changes.values())


class _Code:
    def __init__(self, python: Mapping[PurePath, str]) -> None:
        trees = {path: ast.parse(body) for path, body in python.items()}
        self._imported = {
            (module_of(path), each.asname or each.name): (node.module, each.name)
            for path, tree in trees.items()
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None and node.module != module_of(path)
            for each in node.names
        }
        self._classes = {
            (module_of(path), node.name): _Class(path, node)
            for path, tree in trees.items()
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
        }
        self.deciding = [each for each in self._classes.values() if decides(each.path)]
        self.played = self._played(
            {module_of(path): _called_in(tree) for path, tree in trees.items() if stands_in(path)}
        )

    def _played(self, called: Mapping[str, AbstractSet[str]]) -> set[_Class]:
        draw_lots = {module for module, names in called.items() if _DRAWS_LOTS in names}
        imported = {
            module
            for (user, _), (source, name) in self._imported.items()
            if user in draw_lots
            for module in (source, f"{source}.{name}")
        }
        built = {self._named(name, within=module) for module in draw_lots | imported for name in called.get(module, ())}
        return {each for each in built if each is not None}

    def _named(self, name: str, *, within: str) -> _Class | None:
        place = within, name
        while place in self._imported and place not in self._classes:
            place = self._imported[place]
        return self._classes.get(place)

    def held_by(self, holder: _Class) -> dict[str, _Class]:
        kinds = ((fact, _KIND.search(begun)) for fact, begun in begun_as(holder.node).items())
        named = {fact: self._named(kind[1] or kind[2], within=module_of(holder.path)) for fact, kind in kinds if kind}
        return {fact: each for fact, each in named.items() if each is not None and each.is_a_decider}

    def held_or_built_by(self, user: _Class) -> set[_Class]:
        built = (self._named(name, within=module_of(user.path)) for name in _called_in(user.node))
        return {*self.held_by(user).values(), *(each for each in built if each is not None and each.is_a_decider)}


def badly_decided(python: Mapping[PurePath, str]) -> Iterator[str]:
    code = _Code(python)
    for each in code.deciding:
        yield from _told_in_parts(each, code.held_by(each))
        yield from _changes_only_if_read(each)
    yield from _never_played(code)


def _told_in_parts(holder: _Class, held: Mapping[str, _Class]) -> Iterator[str]:
    for method in (node for node in its_own(holder.node) if isinstance(node, ast.AsyncFunctionDef)):
        called, used, steps = dict(other_names(method)), defaultdict[str | None, set[str]](set), list(_steps(method))
        for step in steps:
            if isinstance(step, ast.Attribute):
                used[_fact_of(step.value, called)].add(step.attr)
        if any(isinstance(step, ast.Await | ast.AsyncFor | ast.AsyncWith) for step in steps):
            for fact, decider in held.items():
                if len(used[fact]) > 1:
                    yield (
                        f"{holder.path}:{method.lineno}: told-in-parts: {method.name} waits, and needs "
                        f"{' and '.join(sorted(used[fact]))} of {decider.node.name}, which others may tell in between. "
                        "Tell it once what happened, and let it hand back what to ask next"
                    )


def _changes_only_if_read(keeper: _Class) -> Iterator[str]:
    for name, method in keeper.methods.items():
        is_read = any(isinstance(step, ast.Yield | ast.YieldFrom) for step in _steps(method))
        is_a_context = any("contextmanager" in ast.unparse(each) for each in method.decorator_list)
        if is_read and not is_a_context and (changed := sorted(keeper.changes[name])):
            yield (
                f"{keeper.path}:{method.lineno}: changes-if-read: {name} changes {' and '.join(changed)} only as far as "
                "someone reads what it yields. Return a list"
            )


def _never_played(code: _Code) -> Iterator[str]:
    users = defaultdict[_Class, list[_Class]](list)
    for user in (each for each in code.deciding if ever_waits(each.node)):
        for decider in code.held_or_built_by(user):
            users[decider].append(user)
    for decider, its in users.items():
        changing = [name for name, facts in decider.changes.items() if facts and not name.startswith("_")]
        if len(changing) >= _COME_IN_AN_ORDER and code.played.isdisjoint({decider, *its}):
            yield (
                f"{decider.path}:{decider.node.lineno}: never-played: {' and '.join(changing)} of {decider.node.name} "
                f"may come in any order while {its[0].node.name} waits, and no test tries them so. Build either one "
                "where a test draws lots with default_rng"
            )


def _steps(method: ast.AST) -> Iterator[ast.AST]:
    for inner in ast.iter_child_nodes(method):
        if not isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            yield inner
            yield from _steps(inner)


def _fact_of(value: ast.AST, called: Mapping[str, str]) -> str | None:
    match value:
        case ast.Attribute(value=ast.Name(id="self"), attr=fact):
            return fact
        case ast.Name(id=name):
            return called.get(name)
        case _:
            return None


def _called_in(tree: ast.AST) -> set[str]:
    return {
        node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute | ast.Name)
    }
