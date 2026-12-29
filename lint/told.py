import ast
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from lint.asked import Job
from lint.breach import Breach
from lint.catch_all import LEAVES
from lint.machines import Machine, Seen, machines_in
from lint.moves_inside import events_of, moves_in
from lint.rules import stands_in
from lint.typed import FUNCTIONS, Function, TypedFile, functions_by_name, values_given
from lint.unions import Classes, is_a_record

_BLOCKS = ("body", "orelse", "finalbody")


@dataclass(frozen=True)
class _Tells:
    file: TypedFile
    function: Function
    waits_first: bool


def told_otherwise(classes: Classes) -> Iterator[Breach]:
    functions = {
        name: (file, function)
        for name, (file, function) in functions_by_name(classes.files).items()
        if not stands_in(file.path)
    }
    for machine in machines_in(classes):
        home = next(Seen(file, machine, classes) for file in classes.files if file.module == machine.home)
        deciding = [move for move in moves_in(home) if move.leads_from == machine.states == move.leads_to and move.name]
        telling = _that_tell(functions, {f"{machine.home}.{move.name}" for move in deciding})
        picks = _that_pick(functions, machine, classes)
        for file, function in functions.values():
            if file.module != machine.home:
                yield from _told_only_sometimes(Seen(file, machine, classes), function, telling, picks=picks)
        events = {event for move in deciding for event in events_of(home, move.signature)}
        yield from _said_in_two_places(classes, machine, events=events)


def _that_tell(functions: Mapping[str, tuple[TypedFile, Function]], deciding: AbstractSet[str]) -> Mapping[str, _Tells]:
    telling = dict[str, _Tells]()
    grown = True
    while grown:
        grown = False
        for name, (file, function) in functions.items():
            if name in telling or name in deciding:
                continue
            for call in (node for node in _done_at_once(function) if isinstance(node, ast.Call)):
                asked = file.asked(call.func)
                if asked in deciding or asked in telling:
                    waits = _waits_between(function, function, call) or (
                        asked in telling and telling[asked].waits_first
                    )
                    telling[name] = _Tells(file, function, waits)
                    grown = True
                    break
    return telling


def _done_at_once(function: Function) -> Iterator[ast.AST]:
    to_read = list[ast.AST](function.body)
    while to_read:
        node = to_read.pop()
        yield node
        if not isinstance(node, FUNCTIONS):
            to_read.extend(ast.iter_child_nodes(node))


def _waits_between(function: Function, since: ast.AST, until: ast.expr) -> bool:
    begun = (since.lineno, since.col_offset) if isinstance(since, ast.stmt | ast.expr) else (0, 0)
    ended = (until.end_lineno or until.lineno, until.end_col_offset or 0)
    return any(
        isinstance(node, ast.Await) and begun <= (node.lineno, node.col_offset) < ended for node in ast.walk(function)
    )


def _told_only_sometimes(
    seen: Seen, function: Function, telling: Mapping[str, _Tells], *, picks: AbstractSet[str]
) -> Iterator[Breach]:
    job = Job(seen.file, function, seen.classes)
    for call in (node for node in ast.walk(function) if isinstance(node, ast.Call)):
        tells = telling.get(seen.file.asked(call.func))
        if tells is None or tells.waits_first:
            continue
        picked_by = [
            each.test for value in values_given(call) for each in ast.walk(value) if isinstance(each, ast.IfExp)
        ]
        for test in (*_tests_before(seen.file, call), *picked_by):
            about = _asks_of_the_state(seen, job, test) or _asks_a_list_of_them(job, test, picks)
            is_settled_here = test in picked_by or not _is_learnt(job, call, since=test)
            if about is not None and is_settled_here and not _waits_between(function, test, call):
                says = (
                    f"{about} decides whether {seen.machine.called} hears of this, so the machine isn't asked. Tell it every time, "
                    "and let the state it is in say what follows"
                )
                yield job.breach("saved", test.lineno, says=says)
                break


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
            case _:
                pass
        for block in (getattr(outer, name, None) for name in _BLOCKS):
            if isinstance(block, list) and inner in block:
                yield from _left_early(block[: block.index(inner)])
        if isinstance(outer, FUNCTIONS):
            return
        inner = outer


def _left_early(before: Sequence[ast.stmt]) -> Iterator[ast.expr]:
    for step in before:
        if isinstance(step, ast.If) and any(isinstance(node, LEAVES) for node in ast.walk(step)):
            yield step.test
        if isinstance(step, ast.Match) and any(isinstance(node, LEAVES) for node in ast.walk(step)):
            yield step.subject


def _asks_of_the_state(seen: Seen, job: Job, test: ast.expr) -> str | None:
    for node in ast.walk(test):
        if isinstance(node, ast.Name) and not seen.is_one(seen.file.type_of(node)):
            for value in job.set_to(node.id):
                if any(_is_told_apart(seen, each) for each in ast.walk(value)):
                    return node.id
        if _is_told_apart(seen, node) or (node is test and _is_one(seen, node)):
            return ast.unparse(test)
    return None


def _that_pick(
    functions: Mapping[str, tuple[TypedFile, Function]], machine: Machine, classes: Classes
) -> AbstractSet[str]:
    asked = {
        name: {file.asked(node.func) for node in ast.walk(function) if isinstance(node, ast.Call)}
        for name, (file, function) in functions.items()
    }
    picks = {
        name
        for name, (file, function) in functions.items()
        if any(_is_told_apart(Seen(file, machine, classes), node) for node in ast.walk(function))
    }
    while more := {name for name in asked if name not in picks and not asked[name].isdisjoint(picks)}:
        picks |= more
    return picks


def _asks_a_list_of_them(job: Job, test: ast.expr, picks: AbstractSet[str]) -> str | None:
    for node in ast.walk(test):
        if isinstance(node, ast.Compare) and isinstance(node.ops[0], ast.In | ast.NotIn):
            listed = [inner for side in node.comparators for inner in ast.walk(side)]
            known = [value for inner in listed if isinstance(inner, ast.Name) for value in job.set_to(inner.id)]
            calls = [each for held in (*listed, *known) for each in ast.walk(held) if isinstance(each, ast.Call)]
            if any(job.file.asked(call.func) in picks for call in calls):
                return ast.unparse(node)
    return None


def _is_one(seen: Seen, node: ast.AST) -> bool:
    return isinstance(node, ast.expr) and bool(seen.is_one(seen.file.type_of(node)))


def _is_told_apart(seen: Seen, node: ast.AST) -> bool:
    match node:
        case ast.Call():
            return any(_is_one(seen, each) for each in values_given(node)) and not _is_one(seen, node)
        case ast.Compare(left=left, comparators=others):
            sides = [left, *others]
            is_missing = any(isinstance(side, ast.Constant) and side.value is None for side in sides)
            reads = any(isinstance(side, ast.Attribute) and _is_one(seen, side.value) for side in sides)
            is_settled = any(isinstance(side, ast.Constant) for side in sides)
            return (any(_is_one(seen, side) for side in sides) and not is_missing) or (reads and is_settled)
        case ast.Attribute(value=owner):
            return _is_one(seen, owner) and isinstance(
                seen.file.holders.get(node), ast.If | ast.IfExp | ast.BoolOp | ast.UnaryOp
            )
        case _:
            return False


def _is_learnt(job: Job, call: ast.Call, *, since: ast.expr) -> bool:
    given = [value for each in values_given(call) for value in ast.walk(each)]
    known = [value for node in given if isinstance(node, ast.Name) for value in job.set_to(node.id)]
    later = [node for value in known if value.lineno >= since.lineno for node in ast.walk(value)]
    return any(
        isinstance(node, ast.Call) and not any(map(is_a_record, job.file.classes_said(node.func)))
        for node in (*given, *later)
    )


def _said_in_two_places(classes: Classes, machine: Machine, *, events: AbstractSet[str]) -> Iterator[Breach]:
    first = dict[str, str]()
    for file in classes.files:
        if stands_in(file.path) or file.module == machine.home:
            continue
        for call in (node for node in file.nodes if isinstance(node, ast.Call)):
            for given in values_given(call):
                held = file.type_of(given)
                said = frozenset[str]() if held is None else classes.one_of(held) & events
                place = f"{file.path}:{given.lineno}"
                if len(said) == 1 and first.setdefault(event := min(said), place) != place:
                    name = event.rpartition(".")[2]
                    says = (
                        f"{first[event]} says {name} already. Have both go through the function that says it, or, if something "
                        "else happened, name an event for that"
                    )
                    yield Breach("machines", file.path, given.lineno, machine.called, says)
