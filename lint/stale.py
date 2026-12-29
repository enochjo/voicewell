import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from functools import reduce

from lint.asked import Job, job_around
from lint.breach import Breach
from lint.rules import stands_in
from lint.typed import values_given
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
                    yield job.breach("machines", line, says=says)


def states_handed_to_later(classes: Classes) -> Iterator[Breach]:
    for file in classes.files:
        for node in () if stands_in(file.path) else file.nodes:
            job = job_around(classes, file, node)
            if job is None:
                continue
            for name in _kept_for_later(job, node):
                says = f"{name} is kept here for later, when it may have changed. Ask for it when it is needed"
                yield job.breach("machines", getattr(node, "lineno", 1), says=says)


def _kept_for_later(job: Job, node: ast.AST) -> Iterator[str]:
    match node:
        case ast.Call(func=asked) if "functools.partial" in job.file.full_name(asked):
            yield from (ast.unparse(each) for each in values_given(node) if job.home_of(each) is not None)
        case ast.Lambda(args=given, body=body):
            its_own = {each.arg for each in ast.walk(given) if isinstance(each, ast.arg)}
            for each in ast.walk(body):
                if isinstance(each, ast.Name) and each.id not in its_own and job.home_of(each) is not None:
                    yield each.id
        case ast.Nonlocal(names=names):
            stored = [each for each in job.file.nodes if isinstance(each, ast.Name) and each.id in names]
            yield from {each.id for each in stored if job.home_of(each) is not None}
        case _:
            pass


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
    if isinstance(node, ast.Name | ast.Attribute) and job.home_of(node) is not None:
        root = ast.unparse(node).partition(".")[0]
        if known.has_waited and root not in {"self", *known.set_since}:
            return replace(known, old=known.old | {(node.lineno, ast.unparse(node))})
    return known


def _as_worked_out(node: ast.AST) -> list[ast.AST]:
    set_last = (ast.Assign, ast.AnnAssign, ast.NamedExpr, ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)
    inner = list(ast.iter_child_nodes(node))
    return inner[::-1] if isinstance(node, set_last) else inner
