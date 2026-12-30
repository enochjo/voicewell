import ast
import functools
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from mypy.types import Instance

from lint.asks import asked_by, deployed, that_ask
from lint.breach import Breach
from lint.catch_all import LEAVES
from lint.machines import Machine, ids_of, kept_in, key_of, machine_of, machines_in, states_of
from lint.origins import given_to
from lint.rules import stands_in
from lint.typed import FUNCTIONS, Function, TypedFile, names_in, only_asks, values_given, values_in
from lint.unions import Classes, is_a_record

_BLOCKS = ("body", "orelse", "finalbody")

type _Deployed = Mapping[str, tuple[TypedFile, Function]]


def told_only_sometimes(classes: Classes) -> Iterator[Breach]:
    functions = deployed(classes)
    for machine in machines_in(classes):
        telling = _that_tell(functions, machine)
        asking = _that_ask(classes, functions, machine)
        for file, function in functions.values():
            if not machine.is_home_of(file.module):
                yield from _WhoTells(classes, machine, file, function).breaches(telling, asking=asking)
        yield from _said_in_two_places(classes, machine)


def _that_tell(functions: _Deployed, machine: Machine) -> AbstractSet[str]:
    telling, grown = {f"{machine.home}.after"}, True
    while grown:
        more = {
            name
            for name, (file, function) in functions.items()
            if name not in telling
            and any(_tells_at_once(file, function, call, telling=telling) for call in _calls_in(function))
        }
        telling, grown = telling | more, bool(more)
    return telling


def _tells_at_once(file: TypedFile, function: Function, call: ast.Call, *, telling: AbstractSet[str]) -> bool:
    return file.asked(call.func) in telling and not _waits_between(function, function, call)


def _that_ask(classes: Classes, functions: _Deployed, machine: Machine) -> AbstractSet[str]:
    keys = ids_of(classes, machine)
    asking = {
        name
        for name, (file, function) in functions.items()
        if any(read.home == machine.home or read.key in keys for read in _reads_in(classes, file, function))
    }
    return that_ask(classes, asking)


@dataclass(frozen=True)
class _Read:
    home: str | None
    key: str | None


@functools.cache
def _reads_in(classes: Classes, file: TypedFile, function: Function) -> AbstractSet[_Read]:
    return {_read_at(classes, file, node) for node in ast.walk(function)} - {_NOTHING_READ}


def _reads_one(classes: Classes, file: TypedFile, node: ast.AST, *, machine: Machine) -> bool:
    read = _read_at(classes, file, node)
    return read.home == machine.home or read.key in ids_of(classes, machine)


def _read_at(classes: Classes, file: TypedFile, node: ast.AST) -> _Read:
    if not isinstance(node, ast.expr) or only_asks(file, node):
        return _NOTHING_READ
    held = file.type_of(node)
    if (machine := machine_of(classes, held)) is not None:
        return _Read(machine.home, None)
    is_kept = isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load)
    if not is_kept or (held is not None and any(classes.one_of(each) & states_of(classes) for each in kept_in(held))):
        return _NOTHING_READ
    return _Read(None, key_of(held))


_NOTHING_READ = _Read(None, None)


@dataclass(frozen=True, eq=False)
class _WhoTells:
    classes: Classes
    machine: Machine
    file: TypedFile
    function: Function

    def breaches(self, telling: AbstractSet[str], *, asking: AbstractSet[str]) -> Iterator[Breach]:
        for call in _calls_in(self.function):
            if self.file.asked(call.func) not in telling:
                continue
            about = self._that_say_which(call)
            picked = [
                each.test for given in values_given(call) for each in ast.walk(given) if isinstance(each, ast.IfExp)
            ]
            alone = [each.value for each in _steps_before(self.file, call) if isinstance(each, ast.Expr)]
            checks = [each for each in alone if isinstance(each, ast.Call) and self._may_refuse(each)]
            for test in (*_tests_before(self.file, call), *picked, *checks):
                asks = self._asks(test, asking=asking, about=about) or self._finds_but_never_tells(test, call)
                if asks and not _waits_between(self.function, test, call):
                    says = (
                        f"{ast.unparse(test)} decides whether the {self.machine.called} hears of this, or what it hears. Tell it every "
                        "time, and let the state it is in say what follows"
                    )
                    yield self.machine.breach("saved", self.file, test.lineno, says=says)
                    break

    def _finds_but_never_tells(self, test: ast.expr, call: ast.Call) -> bool:
        told = frozenset[str]().union(*map(names_in, values_given(call)))
        for node in ast.walk(test):
            match node:
                case ast.Compare(left=found, ops=[ast.Is() | ast.IsNot()], comparators=[ast.Constant(value=None)]):
                    name = found.target.id if isinstance(found, ast.NamedExpr) else ast.unparse(found)
                    sources = [found.value] if isinstance(found, ast.NamedExpr) else [found]
                    sources += self._set_to(found.id) if isinstance(found, ast.Name) else []
                    if any(map(self._answers_of_one, sources)) and name not in told:
                        return True
                case _:
                    pass
        return False

    def _answers_of_one(self, source: ast.expr) -> bool:
        if not isinstance(source, ast.Call) or self._is_one(source):
            return False
        home = self.file.asked(source.func).rpartition(".")[0]
        return self.machine.is_home_of(home) and any(map(self._is_one, values_given(source)))

    def _may_refuse(self, check: ast.Call) -> bool:
        _, function = deployed(self.classes).get(self.file.asked(check.func), (None, None))
        return function is not None and any(isinstance(node, ast.Raise) for node in ast.walk(function))

    def _that_say_which(self, call: ast.Call) -> AbstractSet[str]:
        given = [value for value in values_given(call) if not self._is_an_event(value)]
        named = {node.id for value in given for node in ast.walk(value) if isinstance(node, ast.Name)} - {"self"}
        loops = [each for each in self.file.around(call) if isinstance(each, ast.For | ast.AsyncFor)]
        together = [names_in(loop.target) for loop in loops]
        return named.union(*(names for names in together if names & named))

    def _is_an_event(self, value: ast.expr) -> bool:
        held = self.file.type_of(value)
        return held is not None and bool(self.classes.one_of(held) & self.machine.events)

    def _asks(self, node: ast.expr, *, asking: AbstractSet[str], about: AbstractSet[str]) -> bool:
        match node:
            case ast.Compare(left=found, ops=[ast.Is() | ast.IsNot()], comparators=[ast.Constant(value=None)]):
                return self._was_picked(found, asking=asking, about=about) or (
                    not self._finds_one(found) and self._asks(found, asking=asking, about=about)
                )
            case ast.Compare(left=which, ops=[ast.In() | ast.NotIn()], comparators=[among]):
                is_which = bool(names_in(which) & about)
                return is_which and any(self._reaches_one(each, asking) for each in ast.walk(among))
            case ast.Compare(left=one, ops=[ast.Eq()], comparators=[other]) if {
                *names_in(one),
                *names_in(other),
            } & about:
                return any(self._is_among_those_asked(name, asking) for name in names_in(one) | names_in(other))
            case ast.NamedExpr(value=value):
                return self._asks(value, asking=asking, about=about)
            case ast.Name(id=name) if not self._is_one(node):
                return (
                    any(
                        self._asks(value, asking=asking, about=about)
                        for value in self._set_to(name)
                        if value is not node
                    )
                    if not self._finds_one(node)
                    else False
                )
            case ast.Call() if not asked_by(self.file, node).isdisjoint(asking) or any(map(self._is_one, node.args)):
                return self._is_given(node, about)
            case _ if self._is_one(node):
                return self._is_given(node, about)
            case _:
                inner = [each for each in ast.iter_child_nodes(node) if isinstance(each, ast.expr)]
                return any(self._asks(each, asking=asking, about=about) for each in inner)

    def _was_picked(self, found: ast.expr, *, asking: AbstractSet[str], about: AbstractSet[str]) -> bool:
        sources = self._set_to(found.id) if isinstance(found, ast.Name) else [found]
        inside = [each for source in sources for each in ast.walk(source)]
        picked = [test for each in inside if isinstance(each, ast.comprehension) for test in each.ifs]
        asked = [each for each in sources if isinstance(each, ast.Call) and self._gives_a_record(each)]
        return any(self._asks(test, asking=asking, about=about) for test in picked) or any(
            not asked_by(self.file, each).isdisjoint(asking) and self._is_given(each, about) for each in asked
        )

    def _gives_a_record(self, call: ast.Call) -> bool:
        held = self.file.type_of(call)
        is_at_home = self.machine.is_home_of(self.file.asked(call.func).rpartition(".")[0])
        kinds = frozenset[str]() if held is None else self.classes.one_of(held) - self.machine.states
        return not is_at_home and any(is_a_record(self.classes.ours[kind]) for kind in kinds)

    def _is_among_those_asked(self, name: str, asking: AbstractSet[str]) -> bool:
        loops = [each for each in ast.walk(self.function) if isinstance(each, ast.For | ast.comprehension)]
        over = [loop.iter for loop in loops if name in names_in(loop.target)]
        return any(isinstance(each, ast.Call) and not asked_by(self.file, each).isdisjoint(asking) for each in over)

    def _is_given(self, node: ast.expr, about: AbstractSet[str]) -> bool:
        named = names_in(node) - {"self"}
        behind = {each for name in named for value in self._set_to(name) for each in names_in(value)}
        return bool((named | behind) & about)

    def _reaches_one(self, node: ast.AST, asking: AbstractSet[str]) -> bool:
        if not isinstance(node, ast.expr):
            return False
        if isinstance(node, ast.Name):
            return any(self._reaches_one(each, asking) for value in self._set_to(node.id) for each in ast.walk(value))
        return _reads_one(self.classes, self.file, node, machine=self.machine) or not asking.isdisjoint(
            asked_by(self.file, node)
        )

    def _is_one(self, node: ast.expr) -> bool:
        return machine_of(self.classes, self.file.type_of(node)) is self.machine

    def _finds_one(self, node: ast.expr) -> bool:
        held = self.file.type_of(node)
        return held is not None and any(
            isinstance(one, Instance) and (one.type.is_newtype or is_a_record(one.type)) for one in values_in(held)
        )

    def _set_to(self, name: str) -> Sequence[ast.expr]:
        return [
            value for each in ast.walk(self.function) for value in given_to(name, each) if name not in names_in(value)
        ]


@functools.cache
def _calls_in(function: Function) -> Sequence[ast.Call]:
    to_read, found = list[ast.AST](function.body), list[ast.Call]()
    while to_read:
        node = to_read.pop()
        if isinstance(node, ast.Call):
            found.append(node)
        if not isinstance(node, FUNCTIONS):
            to_read.extend(ast.iter_child_nodes(node))
    return found


def _waits_between(function: Function, since: ast.AST, until: ast.expr) -> bool:
    begun = (0, 0) if since is function else (getattr(since, "lineno", 0), getattr(since, "col_offset", 0))
    ended = (until.end_lineno or until.lineno, until.end_col_offset or 0)
    return any(
        isinstance(node, ast.Await) and begun <= (node.lineno, node.col_offset) < ended for node in ast.walk(function)
    )


def _tests_before(file: TypedFile, call: ast.Call) -> Iterator[ast.expr]:
    inner: ast.AST = call
    for outer in file.around(call):
        match outer:
            case ast.If(test=test) | ast.IfExp(test=test) | ast.While(test=test) if inner is not test:
                yield test
            case ast.match_case(guard=ast.expr() as guard) if inner is not guard:
                yield guard
            case ast.For(iter=ast.Call(func=ast.Name(id="range")) as over) if inner is not over:
                yield over
            case ast.ListComp(generators=loops) | ast.SetComp(generators=loops) | ast.GeneratorExp(generators=loops):
                yield from (test for loop in loops for test in loop.ifs)
            case ast.Match(subject=subject) if inner is not subject:
                yield subject
            case ast.BoolOp(values=values):
                yield from values[: values.index(inner)] if isinstance(inner, ast.expr) else ()
            case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.Lambda():
                break
            case _:
                pass
        inner = outer
    yield from _left_early(_steps_before(file, call))


def _left_early(before: Iterator[ast.stmt]) -> Iterator[ast.expr]:
    for step in before:
        match step:
            case ast.Assert(test=test):
                yield test
            case ast.If(test=test) | ast.While(test=test) | ast.Match(subject=test) if any(
                isinstance(node, LEAVES) for node in ast.walk(step)
            ):
                yield test
            case _:
                pass


def _steps_before(file: TypedFile, call: ast.Call) -> Iterator[ast.stmt]:
    inner: ast.AST = call
    for outer in file.around(call):
        for block in (getattr(outer, name, None) for name in _BLOCKS):
            if isinstance(block, list) and inner in block:
                yield from block[: block.index(inner)]
        if isinstance(outer, FUNCTIONS):
            return
        inner = outer


def _said_in_two_places(classes: Classes, machine: Machine) -> Iterator[Breach]:
    first = dict[str, str]()
    for file in classes.files:
        if stands_in(file.path) or machine.is_home_of(file.module):
            continue
        for call in (node for node in file.nodes if isinstance(node, ast.Call)):
            said = {made.fullname for made in file.classes_said(call.func)} & machine.events
            for event in said:
                place = f"{file.path}:{call.lineno}"
                if first.setdefault(event, place) != place:
                    says = (
                        f"{first[event]} says {event.rpartition('.')[2]} already. Have both go through the function that says it, or, if "
                        "something else happened, name an event for that"
                    )
                    yield machine.breach("machines", file, call.lineno, says=says)
