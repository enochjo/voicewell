import ast
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from functools import reduce

from mypy.types import Instance

from lint.asks import asked_by, that_ask
from lint.breach import Breach
from lint.ids import ids_in
from lint.lasting import Lasting
from lint.machines import machine_of, states_of
from lint.moved_outside import Job
from lint.rules import stands_in
from lint.typed import values_in
from lint.unions import Classes
from lint.what_changes import READS_A_TABLE


@dataclass(frozen=True)
class _Known:
    has_waited: bool
    set_since: frozenset[str]
    is_left: bool
    old: frozenset[tuple[int, str]]


_AT_FIRST = _Known(has_waited=False, set_since=frozenset(), is_left=False, old=frozenset())


@dataclass(frozen=True, eq=False)
class _Waiting(Job):
    rows: AbstractSet[str]
    leave: AbstractSet[str]


def states_from_before_a_wait(classes: Classes, lasting: Lasting) -> Iterator[Breach]:
    home, _, _ = READS_A_TABLE.rpartition(".")
    asking = that_ask(classes, frozenset({READS_A_TABLE}))
    reads = frozenset({READS_A_TABLE, *(each for each in asking if not each.startswith(home))})
    for file in classes.files:
        for function in () if stands_in(file.path) else file.nodes:
            if isinstance(function, ast.AsyncFunctionDef):
                rows = _rows_in(Job(file, function, classes), reads)
                known = _through(
                    _Waiting(file, function, classes, rows, lasting.leave.keys() - lasting.for_good.keys()),
                    function.body,
                    _AT_FIRST,
                )
                for line, said in sorted(known.old):
                    says = (
                        f"{said} was read before this waited, and may have changed since. Read it after the wait, in the same "
                        "step that acts on it, and act only as it then allows. If the wait itself changed something, tell a machine"
                    )
                    yield Breach("machines", file.path, line, f"{file.module}.{function.name}", says)


def _rows_in(job: Job, reads: AbstractSet[str]) -> AbstractSet[str]:
    given = {
        node.id: {name for value in job.set_to(node.id) for each in ast.walk(value) for name in _named_by(job, each)}
        for node in ast.walk(job.function)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and not _is_an_id(job, node)
    }
    while more := {name for name, parts in given.items() if name not in reads and not parts.isdisjoint(reads)}:
        reads |= more
    return reads & given.keys()


def _named_by(job: Job, node: ast.AST) -> set[str]:
    return {node.id} if isinstance(node, ast.Name) else asked_by(job.file, node)


def _is_an_id(job: Job, node: ast.Name) -> bool:
    kinds = [] if (held := job.file.type_of(node)) is None else [*values_in(held)]
    return bool(ids_in(held)) and all(isinstance(each, Instance) and each.type.is_newtype for each in kinds)


def _through(job: _Waiting, steps: Sequence[ast.stmt], known: _Known) -> _Known:
    for step in steps:
        known = _step(job, step, known)
        if known.is_left:
            break
    return known


def _step(job: _Waiting, step: ast.stmt, known: _Known) -> _Known:
    match step:
        case ast.If(test=test, body=body, orelse=orelse):
            known = _read(job, test, known)
            return _either(known, [_through(job, body, known), _through(job, orelse, known)])
        case ast.While(test=begins, body=body) | ast.For(iter=begins, body=body) | ast.AsyncFor(iter=begins, body=body):
            waits = isinstance(step, ast.AsyncFor) or any(isinstance(node, ast.Await) for node in ast.walk(step))
            known = _read(job, begins, known)
            again = replace(known, has_waited=True, set_since=frozenset()) if waits else known
            again = _read(job, begins, again) if isinstance(step, ast.While) else again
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
            waits = isinstance(step, ast.AsyncWith)
            return _through(job, body, replace(known, has_waited=True, set_since=frozenset()) if waits else known)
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


def _read(job: _Waiting, node: ast.AST | None, known: _Known) -> _Known:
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
        case ast.Lambda(body=body):
            return _read(job, body, known)
        case _:
            for inner in _as_worked_out(node):
                known = _read(job, inner, known)
    if isinstance(node, ast.Name | ast.Attribute) and _holds_one(job, node):
        root = ast.unparse(node).partition(".")[0]
        if known.has_waited and root not in {"self", *known.set_since}:
            return replace(known, old=known.old | {(node.lineno, ast.unparse(node))})
    return known


def _holds_one(job: _Waiting, node: ast.expr) -> bool:
    held = job.file.type_of(node)
    if isinstance(node, ast.Attribute) or held is None:
        return machine_of(job.classes, held) is not None
    return ast.unparse(node) in job.rows or bool(job.classes.held_in(held) & (states_of(job.classes) | job.leave))


def _as_worked_out(node: ast.AST) -> list[ast.AST]:
    set_last = (ast.Assign, ast.AnnAssign, ast.NamedExpr, ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)
    inner = list(ast.iter_child_nodes(node))
    return inner[::-1] if isinstance(node, set_last) else inner
