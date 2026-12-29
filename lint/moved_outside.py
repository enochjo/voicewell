import ast
import functools
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from mypy.types import CallableType

from lint.breach import Breach
from lint.changeable import CHANGES
from lint.machines import BEGINS, MOVES, Machine, kept_in, machine_of, machines_in, states_of
from lint.origins import Origins, given_to
from lint.rules import stands_in
from lint.typed import (
    FUNCTIONS,
    Function,
    TypedFile,
    functions_of,
    is_text,
    values_given,
    values_in,
    values_of,
)
from lint.unions import Classes, answer_of, fields_of

_WRITES_DOWN = "voicewell.shared.wire.written"
_ASKED_ONCE = frozenset({MOVES, BEGINS})
_COPIES = frozenset({"dataclasses.replace", "copy.replace", "copy.copy", "copy.deepcopy"})
_TAKES_OUT = frozenset({"clear", "pop", "popitem"})
_MAY_BE_SKIPPED = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.BoolOp, ast.match_case, ast.ExceptHandler)


@dataclass(frozen=True, eq=False)
class Job:
    file: TypedFile
    function: Function
    classes: Classes

    def set_to(self, name: str) -> Sequence[ast.expr]:
        return [value for node in ast.walk(self.function) for value in given_to(name, node)]

    def asks(self, node: ast.expr, machine: Machine) -> bool:
        if not isinstance(node, ast.Call) or self.file.classes_said(node.func):
            return False
        home, _, name = self.file.asked(node.func).rpartition(".")
        gives_one = machine_of(self.classes, self.file.type_of(node)) is machine
        takes_one = any(machine_of(self.classes, self.file.type_of(each)) is machine for each in values_given(node))
        return (
            gives_one
            and machine.is_home_of(home)
            and (name in _ASKED_ONCE or not (takes_one or _is_told_text(self.file, node)))
        )

    def was_given(self, value: ast.expr, machine: Machine) -> bool:
        match value:
            case ast.Call(func=writes, args=[state], keywords=[]) if self.file.asked(writes) == _WRITES_DOWN:
                return self.was_given(state, machine)
            case ast.Name(id=name):
                set_to = self.set_to(name)
                return bool(set_to) and all(self.asks(each, machine) for each in set_to)
            case _:
                return self.asks(value, machine)

    def told_to(self, machine: Machine) -> Sequence[ast.Call]:
        calls = [node for node in ast.walk(self.function) if isinstance(node, ast.Call)]
        return [call for call in calls if self.file.asked(call.func) == f"{machine.home}.after"]


def _is_told_text(file: TypedFile, call: ast.Call) -> bool:
    return any(is_text(file.type_of(each)) and not isinstance(each, ast.Constant) for each in values_given(call))


def job_around(classes: Classes, file: TypedFile, node: ast.AST) -> Job | None:
    around = (each for each in file.around(node) if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef))
    function = next(around, None)
    return None if function is None else Job(file, function, classes)


def states_moved_otherwise(classes: Classes) -> Iterator[Breach]:
    for file in classes.files:
        machines = [machine for machine in machines_in(classes) if not machine.is_home_of(file.module)]
        yield from _made(classes, file, machines)
        if not stands_in(file.path):
            yield from _moved(classes, file)
            origins = Origins(file)
            for node in file.nodes:
                yield from _kept(classes, file, node, origins=origins)
    for machine in machines_in(classes):
        yield from _asked_twice(classes, machine)


def _made(classes: Classes, file: TypedFile, machines: Sequence[Machine]) -> Iterator[Breach]:
    unions = _named_after(classes)
    for call in (node for node in file.nodes if isinstance(node, ast.Call) and node.args):
        for machine in machines:
            if (picks := _picks_the_next(classes, file, call, machine=machine)) is not None:
                says = f"This {picks} {machine.called} itself. Tell {machine.home}.after what happened, and keep what that gives"
                yield machine.breach("machines", file, call.lineno, says=says)
    for node in values_of(file):
        named = {made.fullname for made in file.classes_said(node)} | {*unions.get(file.full_name(node), ())}
        for machine in machines:
            if named & machine.states:
                says = f"Only {machine.home} makes a {machine.called}. Tell its after what happened, and keep what that gives"
                yield machine.breach("machines", file, node.lineno, says=says)


def _picks_the_next(classes: Classes, file: TypedFile, call: ast.Call, *, machine: Machine) -> str | None:
    held = [kind for each in values_given(call) if (kind := file.type_of(each)) is not None]
    if not any(classes.one_of(each) & machine.states for each in held):
        return None
    if ast.unparse(call.func) == "type" or file.asked(call.func) in _COPIES:
        return "makes another"
    home, _, name = file.asked(call.func).rpartition(".")
    gives_one = machine_of(classes, file.type_of(call)) is machine
    return "picks the next" if gives_one and machine.is_home_of(home) and name != MOVES else None


@functools.cache
def _named_after(classes: Classes) -> Mapping[str, frozenset[str]]:
    return {union.name: union.members & states_of(classes) for union in classes.named_unions}


def _moved(classes: Classes, file: TypedFile) -> Iterator[Breach]:
    for function in functions_of(file):
        signature = file.signature(function)
        machine = None if signature is None else _moved_by(classes, signature)
        if machine is not None and not machine.is_home_of(file.module):
            says = f"This takes a {machine.called} and gives one, and only {machine.home}.after may. Take what happened, and tell it that"
            yield machine.breach("machines", file, function.lineno, says=says)
        for one in machines_in(classes):
            if (
                signature is not None
                and not one.is_home_of(file.module)
                and _swaps_what_happened(classes, signature, one)
            ):
                says = f"This gives another thing that happened to a {one.called} for the one it is told. Hand on what happened as it is"
                yield one.breach("machines", file, function.lineno, says=says)


def _swaps_what_happened(classes: Classes, signature: CallableType, machine: Machine) -> bool:
    gives = classes.one_of(answer_of(signature)) & machine.events
    return bool(gives) and any(classes.one_of(held) & machine.events for held in signature.arg_types)


def _moved_by(classes: Classes, signature: CallableType) -> Machine | None:
    machine = machine_of(classes, answer_of(signature))
    takes = [machine_of(classes, each) for held in signature.arg_types for each in kept_in(held)]
    return machine if machine in takes else None


def _asked_twice(classes: Classes, machine: Machine) -> Iterator[Breach]:
    first = dict[str, str]()
    for file, call in _that_ask(classes).get(machine.home, ()):
        within = next((each for each in file.around(call) if isinstance(each, FUNCTIONS)), None)
        asked, place = file.asked(call.func), f"{file.path}:{1 if within is None else within.lineno}"
        if not machine.is_home_of(file.module) and first.setdefault(asked, place) != place:
            says = f"{first[asked]} asks {asked} already, and keeps what it gives. Have that one do it"
            yield machine.breach("machines", file, call.lineno, says=says)


@functools.cache
def _that_ask(classes: Classes) -> Mapping[str, Sequence[tuple[TypedFile, ast.Call]]]:
    homes, found = {machine.home for machine in machines_in(classes)}, dict[str, list[tuple[TypedFile, ast.Call]]]()
    for file in classes.files:
        for call in (node for node in file.nodes if isinstance(node, ast.Call)) if file.path.name != "fake.py" else ():
            home, _, asked = file.asked(call.func).rpartition(".")
            if home in homes and asked in _ASKED_ONCE:
                found.setdefault(home, []).append((file, call))
    return found


def _kept(classes: Classes, file: TypedFile, node: ast.AST, *, origins: Origins) -> Iterator[Breach]:
    for place, value in _stored_or_taken(node):
        job, machine = job_around(classes, file, node), _kept_at(classes, file, place)
        if job is None or machine is None or not _is_its_own(origins, place):
            continue
        told = job.told_to(machine)
        if value is not None and not _is_begun_so(job, value, machine):
            if not job.was_given(value, machine):
                says = (
                    f"{ast.unparse(value)} may not be what {machine.home} gave. Tell its after what happened to the {machine.called} "
                    "kept here, and keep the answer as it is"
                )
                yield machine.breach("saved", file, value.lineno, says=says)
            elif told and not _moves_on_what_is_at(job, place, told[0]):
                says = f"This keeps in {ast.unparse(place)} what became of something else. Tell after of what is kept there"
                yield machine.breach("saved", file, value.lineno, says=says)
        elif value is None and not told:
            says = f"This takes a {machine.called} away, and {machine.home} was never told why. Tell it, and let it answer None"
            yield machine.breach("saved", file, place.lineno, says=says)
        yield from always_told(job, node, machine)


def _stored_or_taken(node: ast.AST) -> Iterator[tuple[ast.expr, ast.expr | None]]:
    match node:
        case ast.Assign(targets=targets, value=value):
            for target in targets:
                if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple):
                    yield from zip(target.elts, value.elts, strict=False)
                else:
                    yield target, value
        case ast.AnnAssign(target=target, value=ast.expr() as value) | ast.AugAssign(target=target, value=value):
            yield target, value
        case ast.Delete(targets=targets):
            yield from ((target, None) for target in targets)
        case ast.Call(func=ast.Attribute(value=held, attr=does), args=given) if does in CHANGES:
            yield held, None if does in _TAKES_OUT else given[-1] if given else None
        case _:
            pass


def _kept_at(classes: Classes, file: TypedFile, place: ast.expr) -> Machine | None:
    match place:
        case ast.Subscript(value=held) | (ast.Attribute() as held):
            fields = (
                [fields_of(made).get(held.attr) for made in file.classes_of(held.value)]
                if isinstance(held, ast.Attribute)
                else [file.type_of(held)]
            )
            inside = (each for kept in fields if kept is not None for each in kept_in(kept))
            return next((found for each in inside if (found := machine_of(classes, each)) is not None), None)
        case _:
            return None


def _is_its_own(origins: Origins, place: ast.expr) -> bool:
    return any(origins.is_itself(owner) for owner, _ in origins.comes_from(place, frozenset()))


def _is_begun_so(job: Job, value: ast.expr, machine: Machine) -> bool:
    if job.function.name != "__init__":
        return False
    match value:
        case ast.Dict(values=held):
            return all(job.asks(each, machine) for each in held)
        case ast.DictComp(value=held):
            return job.asks(held, machine)
        case ast.Call(func=made, args=[] | [ast.Name(id="dict")]):
            return any(
                kind.fullname in {"builtins.dict", "collections.defaultdict"} for kind in job.file.classes_said(made)
            )
        case _:
            return job.asks(value, machine)


def _moves_on_what_is_at(job: Job, place: ast.expr, told: ast.Call) -> bool:
    before = told.args[0]
    if isinstance(before, ast.Name):
        before = next(iter(job.set_to(before.id)), before)
    here = ast.unparse(place)
    if not isinstance(place, ast.Subscript):
        return ast.unparse(before) == here
    return ast.unparse(before) in {here, f"{ast.unparse(place.value)}.get({ast.unparse(place.slice)})"}


def always_told(job: Job, saves: ast.AST, machine: Machine) -> Iterator[Breach]:
    for ask in job.told_to(machine):
        given = {each.arg for each in job.function.args.args if _is_what_happened(job, each, machine)}
        for told in ask.args[1:2]:
            names = {node.id for node in ast.walk(told) if isinstance(node, ast.Name)} & given
            if names and (not isinstance(told, ast.Name) or job.set_to(told.id)):
                says = f"{ast.unparse(told)} isn't what happened as this was told it. Hand {min(names)} to {machine.home}.after as it is"
                yield machine.breach("saved", job.file, told.lineno, says=says)
        inside = [each for each in job.file.around(ask) if each in ast.walk(job.function) and each is not job.function]
        skipped = [each for each in inside if isinstance(each, _MAY_BE_SKIPPED)]
        follows = isinstance(ask.args[0], ast.Name) and any(
            job.asks(each, machine) for each in job.set_to(ask.args[0].id)
        )
        if any(isinstance(each, FUNCTIONS) for each in inside) or (skipped and not follows):
            says = f"{machine.home} is told only sometimes here, so what happened may be lost. Tell it every time"
            yield machine.breach("saved", job.file, ask.lineno, says=says)
    for test in _decides_whether(job, saves):
        if not _asks_only_what_it_gave(job, test, machine):
            says = f"{ast.unparse(test)} decides whether to keep what {machine.home} gave. Keep it every time, or unless it is the same as before"
            yield machine.breach("saved", job.file, test.lineno, says=says)


def _is_what_happened(job: Job, given: ast.arg, machine: Machine) -> bool:
    signature = job.file.signature(job.function)
    held = {} if signature is None else dict(zip(signature.arg_names, signature.arg_types, strict=True))
    return given.arg in held and bool(job.classes.one_of(held[given.arg]) & machine.events)


def _decides_whether(job: Job, saves: ast.AST) -> Iterator[ast.expr]:
    yield from (each.test for each in job.file.around(saves) if isinstance(each, ast.If))
    for node in ast.walk(job.function):
        leaves = isinstance(node, ast.If) and any(isinstance(each, ast.Return | ast.Raise) for each in ast.walk(node))
        if isinstance(node, ast.If) and leaves and node.lineno < getattr(saves, "lineno", 0):
            yield node.test


def _asks_only_what_it_gave(job: Job, test: ast.expr, machine: Machine) -> bool:
    match test:
        case ast.Compare(left=one, ops=[ast.Is() | ast.IsNot()], comparators=[other]):
            is_none = isinstance(other, ast.Constant) and other.value is None
            is_one = machine_of(job.classes, job.file.type_of(other)) is machine
            return _may_be_one(job, one, machine) and (is_none or is_one)
        case _:
            return False


def _may_be_one(job: Job, node: ast.expr, machine: Machine) -> bool:
    if job.was_given(node, machine):
        return True
    held = job.file.type_of(node)
    return (
        held is not None
        and not is_text(held)
        and machine_of(job.classes, held) is machine
        and bool(list(values_in(held)))
    )
