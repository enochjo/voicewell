import ast
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePath

from lint.files import module_of
from lint.one_place import its_own
from lint.rules import is_test, stands_in
from lint.waiting import begun_as, changes_by_method, changes_in, decides, ever_waits, kinds_held, other_names

_DRAWS_LOTS = "default_rng"
_SEEDS = "seeds"
_FEWEST_WITH_AN_ORDER = 2

type _Spot = tuple[int, int]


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

    def changes_within(self, part: ast.AST, *, called: Mapping[str, str]) -> set[str]:
        asked = [_fact_of(node, {}) for node in ast.walk(part)]
        by_others = {fact for name in asked if name is not None for fact in self.changes.get(name, ())}
        return by_others.union(changes_in(part, begun_as(self.node), called=called))

    def _reached(self, method: str) -> set[str]:
        reached, further = set[str](), {method}
        while further:
            reached |= further
            used = [_fact_of(node, {}) for name in further for node in ast.walk(self.methods[name])]
            further = {name for name in used if name is not None and name in self.methods} - reached
        return reached

    def helpers_reached(self, name: str) -> list[ast.FunctionDef]:
        reached = self._reached(name) if name in self.methods else ()
        return [each for other in reached if isinstance(each := self.methods[other], ast.FunctionDef)]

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
        kinds = kinds_held(holder.node).items()
        named = {fact: self._named(kind, within=module_of(holder.path)) for fact, kind in kinds}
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
    yield from _never_met({path: body for path, body in python.items() if is_test(path)})


def _told_in_parts(holder: _Class, held: Mapping[str, _Class]) -> Iterator[str]:
    for method in (node for node in its_own(holder.node) if isinstance(node, ast.AsyncFunctionDef)):
        waits = [each for step in _steps(method) if (each := _waited_until(step)) is not None]
        for fact, decider in held.items() if waits else ():
            used = list(_used_of(fact, method))
            through = [
                (at, member)
                for at, name in _used_of(None, method)
                for helper in holder.helpers_reached(name)
                for _, member in _used_of(fact, helper)
            ]
            needed = {member for _, member in used} | _needed_apart([*used, *through], waits)
            if len(needed) > 1:
                yield (
                    f"{holder.path}:{method.lineno}: told-in-parts: {method.name} waits, and needs "
                    f"{' and '.join(sorted(needed))} of {decider.node.name}, which others may tell in between. "
                    "Tell it once what happened, and let it hand back what to ask next"
                )


def _used_of(fact: str | None, method: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[tuple[_Spot, str]]:
    called = dict(other_names(method))
    for step in _steps(method):
        if isinstance(step, ast.Attribute):
            is_of_itself = ast.unparse(step.value) == "self"
            if is_of_itself if fact is None else _fact_of(step.value, called) == fact:
                yield (step.lineno, step.col_offset), step.attr


def _waited_until(step: ast.AST) -> _Spot | None:
    match step:
        case ast.Await(end_lineno=int(line), end_col_offset=int(column)):
            return line, column
        case ast.AsyncFor() | ast.AsyncWith():
            return step.lineno, step.col_offset
        case _:
            return None


def _needed_apart(used: Sequence[tuple[_Spot, str]], waits: Sequence[_Spot]) -> set[str]:
    needed = set[str]()
    for wait in waits:
        before, after = ({name for at, name in used if (at < wait) is is_before} for is_before in (True, False))
        if before and after:
            needed |= before | after
    return needed


def _changes_only_if_read(keeper: _Class) -> Iterator[str]:
    for name, method in keeper.methods.items():
        if any("contextmanager" in ast.unparse(each) for each in method.decorator_list):
            continue
        called = dict(other_names(method))
        changed = sorted({fact for part in _read_later(method) for fact in keeper.changes_within(part, called=called)})
        if changed:
            yield (
                f"{keeper.path}:{method.lineno}: changes-if-read: {name} changes {' and '.join(changed)} only as far as "
                "someone reads what it gives. Return a list"
            )


def _read_later(method: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[ast.AST]:
    for step in _steps(method):
        match step:
            case ast.Yield() | ast.YieldFrom():
                yield method
            case ast.Return(value=ast.GeneratorExp() | ast.Call(func=ast.Name(id="map" | "filter")) as later):
                yield later
            case _:
                pass


def _never_played(code: _Code) -> Iterator[str]:
    users = defaultdict[_Class, list[_Class]](list)
    for user in (each for each in code.deciding if ever_waits(each.node)):
        for decider in code.held_or_built_by(user):
            users[decider].append(user)
    for decider, its in users.items():
        changing = [name for name, facts in decider.changes.items() if facts and not name.startswith("_")]
        if len(changing) >= _FEWEST_WITH_AN_ORDER and code.played.isdisjoint({decider, *its}):
            yield (
                f"{decider.path}:{decider.node.lineno}: never-played: {' and '.join(changing)} of {decider.node.name} "
                f"may come in any order while {its[0].node.name} waits, and no test tries them so. Build either one "
                "where a test draws lots with default_rng"
            )


def _never_met(tests: Mapping[PurePath, str]) -> Iterator[str]:
    for path, body in tests.items():
        tree = ast.parse(body)
        kept = {name for part in tree.body if _SEEDS in _called_in(part) for name in _set_by(part)}
        for test in (node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)):
            plays = [part for part in test.body if _takes_seeds(part, kept)]
            each_alone = any(_takes_seeds(each, kept) for each in test.decorator_list)
            if each_alone or (plays and not _says_what_was_met(test.body[test.body.index(plays[0]) :], plays=plays)):
                yield (
                    f"{path}:{test.lineno}: never-met: {test.name} passes even if its random orders never meet what it is "
                    "about. Play every seed in one test, and assert at its end, with ==, which situations they met together"
                )


def _takes_seeds(part: ast.AST, kept: AbstractSet[str]) -> bool:
    return _SEEDS in _called_in(part) or any(isinstance(n, ast.Name) and n.id in kept for n in ast.walk(part))


def _set_by(part: ast.stmt) -> list[str]:
    match part:
        case ast.Assign(targets=targets):
            return [target.id for target in targets if isinstance(target, ast.Name)]
        case ast.AnnAssign(target=ast.Name(id=name)):
            return [name]
        case _:
            return []


def _says_what_was_met(after: Sequence[ast.stmt], *, plays: Sequence[ast.stmt]) -> bool:
    told = {name for part in plays for name in _names_read(part)}
    return any(
        not told.isdisjoint(_names_read(side)) or _SEEDS in _called_in(side)
        for part in after
        for side in _compared(part)
        if not _is_a_count(side)
    )


def _compared(part: ast.stmt) -> list[ast.expr]:
    match part:
        case ast.Assert(test=ast.Compare(left=left, ops=[ast.Eq()], comparators=[right])):
            return [left, right]
        case _:
            return []


def _is_a_count(side: ast.expr) -> bool:
    return isinstance(side, ast.Call) and isinstance(side.func, ast.Name) and side.func.id == "len"


def _names_read(part: ast.AST) -> set[str]:
    called = {id(node.func) for node in ast.walk(part) if isinstance(node, ast.Call)}
    return {node.id for node in ast.walk(part) if isinstance(node, ast.Name) and id(node) not in called}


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
