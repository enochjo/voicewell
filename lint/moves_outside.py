import ast
from collections.abc import Iterator
from collections.abc import Set as AbstractSet

from mypy.types import AnyType

from lint.breach import Breach
from lint.machines import COPIES, Seen, machines_in, several_kept
from lint.moves_inside import badly_moved, moves_in
from lint.rules import stands_in
from lint.typed import TypedFile, functions_of, is_called, values_given, values_of
from lint.unions import Classes, fields_of, functions_in, is_a_record

_WRITES_DOWN = frozenset(
    {
        *("builtins.repr", "builtins.str", "dataclasses.asdict", "dataclasses.astuple", "json.dumps"),
        "voicewell.shared.wire.written",
    }
)


def broken_machines(classes: Classes) -> Iterator[Breach]:
    for machine in machines_in(classes):
        home = next(Seen(file, machine, classes) for file in classes.files if file.module == machine.home)
        yield from _badly_declared(home)
        yield from badly_moved(home)
        for file in classes.files:
            if file.module != machine.home:
                yield from _made_outside(Seen(file, machine, classes))
                yield from _moved_outside(Seen(file, machine, classes))
        yield from _asked_twice(home)
    for file in classes.files:
        if not stands_in(file.path):
            yield from _kept_without_a_machine(file, classes)


def _kept_without_a_machine(file: TypedFile, classes: Classes) -> Iterator[Breach]:
    for kept in several_kept(file, classes):
        if not any(kept.kinds <= machine.states for machine in machines_in(classes)):
            says = (
                f"{kept.fact} is one of several kinds, and nothing says which may follow which. Give it a machine, as "
                "voicewell.front_desk.sessions.life is, that says what each leads to"
            )
            yield Breach("machines", file.path, kept.line, f"{file.module}.{kept.fact}", says)


def _badly_declared(home: Seen) -> Iterator[Breach]:
    called, ours = home.machine.called, home.classes.ours
    if not home.machine.name:
        line = min(home.classes.line_of[state] for state in home.machine.states)
        yield home.breach(line, f"{called} change into one another. Name them together, as type X = ...")
    for line, made in home.file.classes.items():
        only_says_what_is = is_a_record(made) or made.is_protocol or made.is_enum
        if not only_says_what_is and not made.is_newtype:
            says = (
                f"{made.name} stands beside the moves of {called}, and could move one by itself. Leave only records and "
                "functions here, and keep what changes in a module that asks this one"
            )
            yield home.breach(line, says)
    for state in sorted(home.machine.states):
        if "dataclass" not in ours[state].metadata:
            says = f"{ours[state].name} is a state of {called}, and can be changed in place. Make it a frozen dataclass"
            yield home.breach(home.classes.line_of[state], says)
        elif ours[state].module_name != home.machine.home:
            says = f"{ours[state].name} is a state of {called}, declared in {ours[state].module_name}. Declare all in one module"
            yield home.breach(1, says)


def _made_outside(seen: Seen) -> Iterator[Breach]:
    says = f"Only {seen.machine.home} makes a state of {seen.machine.called}. Tell it what happened, and let it decide"
    lines = {node.lineno for node in values_of(seen.file) if seen.is_named_by(node) or _hands_on_a_holder(seen, node)}
    calls = [node for node in seen.file.nodes if isinstance(node, ast.Call)]
    lines |= {call.lineno for call in calls if _makes_one(seen, call)}
    yield from (seen.breach(line, says) for line in sorted(lines))
    for call in calls:
        if _writes_one_down(seen, call) and not _goes_straight_out(seen, call):
            says = f"This hands on a {seen.machine.called} as text, and any text could take its place. Write it down where it is saved"
            yield seen.breach(call.lineno, says)


def _makes_one(seen: Seen, call: ast.Call) -> bool:
    if seen.is_named_by(call.func):
        return True
    given = values_given(call)
    if seen.file.asked(call.func) in COPIES:
        return bool(seen.is_one(seen.file.type_of(given[0])))
    return any(seen.is_one(seen.file.type_of(each)) for each in given) and _gives_another(seen, call)


def _writes_one_down(seen: Seen, call: ast.Call) -> bool:
    holds_one = any(seen.is_one(seen.file.type_of(each)) for each in values_given(call))
    return holds_one and seen.file.asked(call.func) in _WRITES_DOWN


def _goes_straight_out(seen: Seen, call: ast.Call) -> bool:
    outer = next(each for each in seen.file.around(call) if not isinstance(each, ast.Tuple | ast.Dict | ast.keyword))
    if not isinstance(outer, ast.Call):
        return False
    asked = seen.file.asked(outer.func)
    is_ours = any(asked.startswith(f"{file.module}.") for file in seen.classes.files)
    return not is_ours or isinstance(seen.file.type_of(outer.func), AnyType)


def _hands_on_a_holder(seen: Seen, node: ast.expr) -> bool:
    is_handed_on = isinstance(seen.file.holders.get(node), ast.Call | ast.keyword) and not is_called(seen.file, node)
    return is_handed_on and any(seen.carries(made.fullname, frozenset()) for made in seen.file.classes_said(node))


def _gives_another(seen: Seen, call: ast.Call) -> bool:
    is_asked_at_home = seen.file.asked(call.func).rpartition(".")[0] == seen.machine.home
    return not is_asked_at_home and bool(seen.is_one(seen.file.type_of(call)))


def _moved_outside(seen: Seen) -> Iterator[Breach]:
    signed = [(function.lineno, seen.file.signature(function)) for function in functions_of(seen.file)]
    lines = {line for line, signature in signed if signature is not None and seen.is_moved_by(signature)}
    for node in values_of(seen.file):
        held = seen.file.type_of(node)
        if held is not None and not is_called(seen.file, node) and any(map(seen.is_moved_by, functions_in(held))):
            lines.add(node.lineno)
    for line, made in seen.file.classes.items():
        if any(seen.is_moved_by(each) for held in fields_of(made).values() for each in functions_in(held)):
            lines.add(line)
    says = f"Only {seen.machine.home} moves {seen.machine.called} on. Hand over what happened, not what follows from it"
    yield from (seen.breach(line, says) for line in sorted(lines))


def _asked_twice(home: Seen) -> Iterator[Breach]:
    machine = home.machine
    others = [file for file in home.classes.files if file.module != machine.home and file.path.name != "fake.py"]
    outside = [Seen(file, machine, home.classes) for file in others]
    named = [move for move in moves_in(home) if move.name]
    deciding = {move.name for move in named if move.leads_from and move.leads_to == machine.states}
    alone = [deciding, *({move.name} for move in named if not move.leads_from)]
    for names in alone:
        askers = [each for one in outside for each in _askers(one, names)]
        for seen, line in askers[1:]:
            says = f"Another function asks {' and '.join(sorted(names))} already, and saves what it gives. Have that one do it"
            yield seen.breach(line, says)
    steps = {move.name for move in named if move.leads_from} - deciding if deciding else set[str]()
    says = f"This picks the next {machine.called} itself. Tell whatever moves it on what happened, and let that pick"
    yield from (seen.breach(line, says) for one in outside for seen, line in _askers(one, steps))


def _askers(seen: Seen, names: AbstractSet[str]) -> Iterator[tuple[Seen, int]]:
    whole = {f"{seen.machine.home}.{name}" for name in names}
    asking = [node for node in values_of(seen.file) if seen.file.full_name(node) in whole]
    for line in dict.fromkeys(_line_of_its_function(seen.file, node) for node in asking):
        yield seen, line


def _line_of_its_function(file: TypedFile, node: ast.expr) -> int:
    within = (each for each in file.around(node) if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef))
    return next((each.lineno for each in within), 1)
