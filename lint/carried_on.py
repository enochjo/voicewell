import ast
import functools
from collections.abc import Iterator
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from lint.changeable import SEVERAL, changed_at, may_change
from lint.typed import FUNCTIONS, AnyFunction, TypedFile

_LASTS = (ast.Await, ast.AsyncFor, ast.AsyncWith)


@dataclass(frozen=True)
class Changing:
    place: str
    line: int
    does: str


def held_by_an_inner_one(file: TypedFile, function: AnyFunction) -> Iterator[Changing]:
    outer = [each for each in file.around(function) if isinstance(each, FUNCTIONS)]
    if not outer:
        return
    own, around = _named_by(function), frozenset[str]().union(*map(_named_by, outer))
    for node in ast.walk(function):
        if isinstance(node, ast.Nonlocal | ast.Global):
            yield from (Changing(f"{file.module}.{name}", node.lineno, "is kept between calls") for name in node.names)
        if (
            isinstance(node, ast.Name)
            and node.id in around - own
            and _may_differ_later(file, node, function, of=outer[-1])
        ):
            place = f"{file.module}.{name_of(outer[-1])}.{node.id}"
            yield Changing(place, node.lineno, "is held for later by what is made here")


def _may_differ_later(file: TypedFile, held: ast.Name, inner: AnyFunction, *, of: AnyFunction) -> bool:
    since, own = inner.end_lineno or inner.lineno, {id(node) for node in ast.walk(inner)}
    names = [node for node in ast.walk(of) if isinstance(node, ast.Name) and node.id == held.id]
    is_set_later = any(isinstance(each.ctx, ast.Store) and each.lineno > since for each in names if id(each) not in own)
    changed = [each for node in ast.walk(of) for each in changed_at(node) if ast.unparse(each) == held.id]
    is_changed_later = any(each.lineno >= inner.lineno for each in changed)
    is_a_handle = not any(made.fullname in SEVERAL for made in file.classes_of(held))
    return is_set_later or (may_change(file.type_of(held)) and (is_changed_later or is_a_handle))


def name_of(function: AnyFunction) -> str:
    return "lambda" if isinstance(function, ast.Lambda) else function.name


@functools.cache
def _named_by(function: AnyFunction) -> AbstractSet[str]:
    given = {each.arg for each in ast.walk(function.args) if isinstance(each, ast.arg)}
    return given | {
        node.id for node in _own(function) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }


def _own(around: ast.AST) -> Iterator[ast.AST]:
    for node in ast.iter_child_nodes(around):
        yield node
        if not isinstance(node, (*FUNCTIONS, ast.ClassDef)):
            yield from _own(node)


def carried_round(file: TypedFile, function: AnyFunction) -> Iterator[Changing]:
    for loop in _own(function):
        if not isinstance(loop, ast.While | ast.For | ast.AsyncFor) or not _lasts(loop):
            continue
        before = _set_before(function, loop)
        turns = [*loop.body, *([loop.test] if isinstance(loop, ast.While) else [])]
        for node in (each for step in turns for each in (step, *_own(step))):
            for name in before & set(_changed_names(node)):
                place = f"{file.module}.{name_of(function)}.{name}"
                yield Changing(place, getattr(node, "lineno", 1), "is carried from one turn of a loop to the next")


def _lasts(loop: ast.While | ast.For | ast.AsyncFor) -> bool:
    is_endless = isinstance(loop, ast.While) and isinstance(loop.test, ast.Constant)
    return is_endless or any(isinstance(node, _LASTS) for node in (loop, *_own(loop)))


def _set_before(function: AnyFunction, loop: ast.stmt) -> AbstractSet[str]:
    inside = {id(node) for node in ast.walk(loop)}
    given = {each.arg for each in ast.walk(function.args) if isinstance(each, ast.arg)}
    return given | {
        node.id
        for node in _own(function)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and id(node) not in inside
    }


def _changed_names(node: ast.AST) -> Iterator[str]:
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
        yield node.id
    yield from (each.id for each in changed_at(node) if isinstance(each, ast.Name))
