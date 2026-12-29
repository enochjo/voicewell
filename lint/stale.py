import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from functools import reduce

from lint.breach import Breach
from lint.machines import machine_of, states_of
from lint.moved_outside import Job
from lint.rules import stands_in
from lint.unions import Classes


@dataclass(frozen=True)
class _Known:
    has_waited: bool
    set_since: frozenset[str]
    is_left: bool
    old: frozenset[tuple[int, str]]


_AT_FIRST = _Known(has_waited=False, set_since=frozenset(), is_left=False, old=frozenset())


def states_from_before_a_wait(classes: Classes) -> Iterator[Breach]:
    for file in classes.files:
        for function in () if stands_in(file.path) else file.nodes:
            if isinstance(function, ast.AsyncFunctionDef):
                job = Job(file, function, classes)
                known = _through(job, function.body, _AT_FIRST)
                for line, said in sorted(known.old):
                    says = f"{said} was read before this waited, and may have changed since. Ask for it again after the wait"
                    yield Breach("machines", file.path, line, f"{file.module}.{function.name}", says)


def _through(job: Job, steps: Sequence[ast.stmt], known: _Known) -> _Known:
    for step in steps:
        known = _step(job, step, known)
        if known.is_left:
            break
    return known


def _step(job: Job, step: ast.stmt, known: _Known) -> _Known:
    match step:
        case ast.If(test=test, body=body, orelse=orelse):
            known = _read(job, test, known)
            return _either(known, [_through(job, body, known), _through(job, orelse, known)])
        case ast.While(test=begins, body=body) | ast.For(iter=begins, body=body) | ast.AsyncFor(iter=begins, body=body):
            waits = isinstance(step, ast.AsyncFor) or any(isinstance(node, ast.Await) for node in ast.walk(step))
            known = _read(job, begins, known)
            again = replace(known, has_waited=True, set_since=frozenset()) if waits else known
            return _either(known, [_through(job, body, again), again])
        case ast.Match(subject=subject, cases=cases):
            known = _read(job, subject, known)
            return _either(known, [_through(job, case.body, _read(job, case.guard, known)) for case in cases])
        case ast.Try(body=body, handlers=handlers, finalbody=last):
            tried = _through(job, body, known)
            ways = [tried, *(_through(job, each.body, replace(tried, is_left=False)) for each in handlers)]
            return _through(job, last, _either(known, ways))
        case ast.With(items=items, body=body) | ast.AsyncWith(items=items, body=body):
            for item in items:
                known = _read(job, item, known)
            return _through(job, body, known)
        case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
            return known
        case _:
            leaves = isinstance(step, ast.Return | ast.Raise | ast.Continue | ast.Break)
            return replace(_read(job, step, known), is_left=leaves)


def _either(known: _Known, ways: Sequence[_Known]) -> _Known:
    old = frozenset(each for way in ways for each in way.old)
    going_on = [way for way in ways if not way.is_left]
    if not going_on:
        return replace(known, is_left=True, old=old)
    joined = reduce(
        lambda one, other: replace(
            one, has_waited=one.has_waited or other.has_waited, set_since=one.set_since & other.set_since
        ),
        going_on,
    )
    return replace(joined, old=old)


def _read(job: Job, node: ast.AST | None, known: _Known) -> _Known:
    match node:
        case None:
            return known
        case ast.IfExp(test=test, body=body, orelse=orelse):
            known = _read(job, test, known)
            return _either(known, [_read(job, body, known), _read(job, orelse, known)])
        case ast.Await(value=value):
            return replace(_read(job, value, known), has_waited=True, set_since=frozenset())
        case ast.Name(id=name, ctx=ast.Store()):
            return replace(known, set_since=known.set_since | {name})
        case ast.Lambda():
            return known
        case _:
            for inner in _as_worked_out(node):
                known = _read(job, inner, known)
    if isinstance(node, ast.Name | ast.Attribute) and _holds_one(job, node):
        root = ast.unparse(node).partition(".")[0]
        if known.has_waited and root not in {"self", *known.set_since}:
            return replace(known, old=known.old | {(node.lineno, ast.unparse(node))})
    return known


def _holds_one(job: Job, node: ast.expr) -> bool:
    held = job.file.type_of(node)
    is_a_place = isinstance(node, ast.Attribute)
    return machine_of(job.classes, held) is not None or (
        held is not None and not is_a_place and bool(job.classes.held_in(held) & states_of(job.classes))
    )


def _as_worked_out(node: ast.AST) -> list[ast.AST]:
    set_last = (ast.Assign, ast.AnnAssign, ast.NamedExpr, ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)
    inner = list(ast.iter_child_nodes(node))
    return inner[::-1] if isinstance(node, set_last) else inner
