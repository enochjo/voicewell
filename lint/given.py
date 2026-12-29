import ast
import re
from collections.abc import Iterator, Sequence

from mypy.types import Instance, Type

from lint.asked import Job, job_around
from lint.beside import said_of_one
from lint.breach import Breach
from lint.machines import COPIES, HOLDS_BY_KEY, Seen, kept_in, machines_in
from lint.origins import Origins
from lint.rules import stands_in
from lint.saved import done_only_sometimes
from lint.typed import TypedFile, functions_of, is_text, values_in
from lint.unions import Classes, fields_of, is_a_record
from lint.waiting import CHANGES

_REMEMBERS = re.compile(r"\b(?:cache|lru_cache|cached_property)\b")
_KEPT_TWICE = (
    "This keeps a {} a second time, and the two can disagree. Ask what keeps it, each time you need it, and keep anything "
    "new in the state itself"
)
_TAKES_OUT = frozenset({"clear", "pop", "popitem"})


def states_kept_otherwise(classes: Classes) -> Iterator[Breach]:
    for file in classes.files:
        if stands_in(file.path):
            continue
        origins, machines = Origins(file), [Seen(file, machine, classes) for machine in machines_in(classes)]
        for node in file.nodes:
            if not isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign | ast.Delete | ast.Call):
                continue
            job = job_around(classes, file, node)
            if job is not None and job.function.name != "__init__":
                for seen in machines:
                    yield from _kept(seen, job, node, origins=origins)
                    yield from _altered(seen, job, node, origins=origins)
            if isinstance(node, ast.Call) and job is not None:
                yield from _put_in_a_record(job, node)
        yield from _remembered(file, machines)


def _kept(seen: Seen, job: Job, node: ast.stmt | ast.Call, *, origins: Origins) -> Iterator[Breach]:
    for target, value in _stored(node):
        held = _type_of_what_is_in(seen.file, target)
        if held is not None and _is_its_own(origins, target):
            is_kept_here = any(map(seen.is_one, kept_in(held)))
            if is_kept_here and _is_one_place(target, held):
                yield from _not_what_was_given(seen, job, value, target=target)
            elif is_kept_here:
                yield from _changed_in_bulk(seen, job, node, does="=")
            else:
                yield from _kept_beside(seen, job, target, value=value)


def _altered(seen: Seen, job: Job, node: ast.stmt | ast.Call, *, origins: Origins) -> Iterator[Breach]:
    for changed, does in _changed(node):
        held = seen.file.type_of(changed)
        if held is not None and _is_its_own(origins, changed):
            if any(map(seen.is_one, kept_in(held))):
                yield from _changed_in_bulk(seen, job, node, does=does)
            elif does not in _TAKES_OUT and _brings_one(seen, held):
                yield job.breach("beside", node.lineno, says=_KEPT_TWICE.format(seen.machine.called))


def _kept_beside(seen: Seen, job: Job, target: ast.expr, *, value: ast.expr) -> Iterator[Breach]:
    types = (_type_of_what_is_in(seen.file, target), seen.file.type_of(value))
    if any(_brings_one(seen, each) for each in types):
        yield job.breach("beside", target.lineno, says=_KEPT_TWICE.format(seen.machine.called))
    elif isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Attribute) and job.home_of(value) is None:
        of_one = said_of_one(seen.classes, seen.file, target.slice)
        if of_one is not None:
            says = f"This says more of one {of_one}, beside its state, and the two can disagree. Keep it in the state itself"
            yield job.breach("beside", target.lineno, says=says)


def _brings_one(seen: Seen, held: Type | None) -> bool:
    return held is not None and (
        bool(seen.holds(held)) or any(seen.carries(name, frozenset()) for name in seen.classes.held_in(held))
    )


def _remembered(file: TypedFile, machines: Sequence[Seen]) -> Iterator[Breach]:
    for function in functions_of(file):
        marks = [] if isinstance(function, ast.Lambda) else [ast.unparse(mark) for mark in function.decorator_list]
        if any(_REMEMBERS.search(mark) for mark in marks) and (signature := file.signature(function)) is not None:
            for seen in machines:
                if _brings_one(seen, signature.ret_type):
                    yield Breach(
                        "beside", file.path, function.lineno, file.module, _KEPT_TWICE.format(seen.machine.called)
                    )


def _stored(node: ast.stmt | ast.Call) -> Iterator[tuple[ast.expr, ast.expr]]:
    match node:
        case ast.Assign(targets=targets, value=value):
            for target in targets:
                if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple):
                    yield from zip(target.elts, value.elts, strict=False)
                else:
                    yield target, value
        case ast.AnnAssign(target=target, value=ast.expr() as value):
            yield target, value
        case _:
            pass


def _changed(node: ast.stmt | ast.Call) -> Iterator[tuple[ast.expr, str]]:
    match node:
        case ast.Delete(targets=targets):
            yield from ((target.value, "del") for target in targets if isinstance(target, ast.Subscript))
        case ast.AugAssign(target=target):
            yield target, "update"
        case ast.Call(func=ast.Attribute(value=held, attr=does)) if does in CHANGES:
            yield held, does
        case _:
            pass


def _type_of_what_is_in(file: TypedFile, target: ast.expr) -> Type | None:
    match target:
        case ast.Subscript(value=held):
            return file.type_of(held)
        case ast.Attribute(value=owner, attr=fact):
            return next((fields_of(made).get(fact) for made in file.classes_of(owner)), None)
        case _:
            return None


def _is_one_place(target: ast.expr, held: Type) -> bool:
    by_key = (isinstance(value, Instance) and value.type.fullname in HOLDS_BY_KEY for value in values_in(held))
    return isinstance(target, ast.Subscript) or not any(by_key)


def _is_its_own(origins: Origins, held: ast.expr) -> bool:
    return any(origins.is_itself(owner) for owner, _ in origins.comes_from(held, frozenset()))


def _not_what_was_given(seen: Seen, job: Job, value: ast.expr, *, target: ast.expr) -> Iterator[Breach]:
    if not job.was_given(value):
        says = (
            f"{ast.unparse(value)} may not be what {seen.machine.home} gave. Tell its {_decides(seen)} what happened to the "
            f"{seen.machine.called} kept here, and keep the answer as it is"
        )
        yield job.breach("saved", value.lineno, says=says)
    elif isinstance(target, ast.Subscript) and not _moves_on_what_is_here(job, target):
        says = (
            f"This moves on the {seen.machine.called} of something else. Hand over what is kept under "
            f"{ast.unparse(target.slice)}, as it is kept here"
        )
        yield job.breach("saved", value.lineno, says=says)
    elif job.first_ask is not None:
        yield from done_only_sometimes(job, value, job.first_ask)


def _moves_on_what_is_here(job: Job, target: ast.Subscript) -> bool:
    here, key = ast.unparse(target.value), ast.unparse(target.slice)
    before = None if job.first_ask is None else job.first_ask.args[0]
    if isinstance(before, ast.Name):
        before = next(iter(job.set_to(before.id)), None)
    return before is not None and ast.unparse(before) in {f"{here}.get({key})", f"{here}[{key}]"}


def _changed_in_bulk(seen: Seen, job: Job, node: ast.stmt | ast.Call, *, does: str) -> Iterator[Breach]:
    is_taken_out = does in {"del", *_TAKES_OUT}
    if is_taken_out and job.first_ask is not None and job.asks(job.first_ask) == seen.machine.home:
        return
    says = (
        f"This takes a {seen.machine.called} away, and {seen.machine.home} was never asked. Tell it what happened, and let it "
        "answer None"
        if is_taken_out
        else f"This changes several of {seen.machine.called} at once. Tell {seen.machine.home} what happened to each"
    )
    yield job.breach("saved", node.lineno, says=says)


def _decides(seen: Seen) -> str:
    home = next(file for file in seen.classes.files if file.module == seen.machine.home)
    return next(
        (
            node.name
            for node in home.tree.body
            if isinstance(node, ast.FunctionDef) and (signature := home.signature(node)) is not None
            if frozenset[str]().union(*map(seen.is_one, signature.arg_types)) == seen.machine.states
            if seen.is_one(signature.ret_type)
        ),
        "after",
    )


def _put_in_a_record(job: Job, call: ast.Call) -> Iterator[Breach]:
    made = [each for each in job.file.classes_said(call.func) if is_a_record(each)]
    if job.file.asked(call.func) in COPIES and call.args:
        made = [each for each in job.file.classes_of(call.args[0]) if is_a_record(each)]
        given = [(each.arg, each.value) for each in call.keywords]
    elif made:
        given = [
            *zip(fields_of(made[0]), call.args, strict=False),
            *((each.arg, each.value) for each in call.keywords),
        ]
    else:
        return
    if not made or made[0].module_name in job.called or made[0].fullname in job.homes:
        return
    for name, value in given:
        home = job.home_of(value)
        if home is not None and not is_text(job.file.type_of(value)) and not job.was_given(value):
            says = (
                f"The {name} put in this {made[0].name} is {ast.unparse(value)}, which {home} may have given to another. Put in "
                "what it gave, or what was saved, of this one"
            )
            yield job.breach("saved", value.lineno, says=says)
