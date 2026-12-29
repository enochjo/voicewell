import ast
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet

from mypy.types import AnyType, Instance

from lint.breach import Breach
from lint.machines import COPIES, Seen, machines_in
from lint.moves_inside import badly_moved, moves_in
from lint.typed import TypedFile, functions_of, is_called, values_of
from lint.unions import Classes, fields_of, functions_in, is_a_record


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


def _badly_declared(home: Seen) -> Iterator[Breach]:
    called, ours = home.machine.called, home.classes.ours
    if not home.machine.name:
        line = min(home.classes.line_of[state] for state in home.machine.states)
        yield home.breach(line, f"{called} change into one another. Name them together, as type X = ...")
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
    given = _values_given(call)
    if seen.file.asked(call.func) in COPIES:
        return bool(seen.is_one(seen.file.type_of(given[0])))
    return any(seen.is_one(seen.file.type_of(each)) for each in given) and _gives_another(seen, call)


def _writes_one_down(seen: Seen, call: ast.Call) -> bool:
    given = seen.file.type_of(call)
    is_text = isinstance(given, Instance) and given.type.fullname in {"builtins.str", "builtins.bytes"}
    return is_text and any(seen.is_one(seen.file.type_of(each)) for each in _values_given(call))


def _goes_straight_out(seen: Seen, call: ast.Call) -> bool:
    outer = next(each for each in seen.file.around(call) if not isinstance(each, ast.Tuple | ast.Dict | ast.keyword))
    if not isinstance(outer, ast.Call):
        return False
    asked = seen.file.asked(outer.func)
    is_ours = any(asked.startswith(f"{file.module}.") for file in seen.classes.files)
    return not is_ours or isinstance(seen.file.type_of(outer.func), AnyType)


def _values_given(call: ast.Call) -> Sequence[ast.expr]:
    return [*call.args, *(named.value for named in call.keywords)]


def _hands_on_a_holder(seen: Seen, node: ast.expr) -> bool:
    is_handed_on = isinstance(seen.file.holders.get(node), ast.Call | ast.keyword) and not is_called(seen.file, node)
    return is_handed_on and any(_carries(seen, made.fullname, frozenset()) for made in seen.file.classes_said(node))


def _carries(seen: Seen, name: str, met: frozenset[str]) -> bool:
    made = seen.classes.ours.get(name)
    if made is None or name in met or not is_a_record(made):
        return False
    held = {each for kept in fields_of(made).values() for each in seen.classes.held_in(kept)}
    return bool(held & seen.machine.states) or any(_carries(seen, each, met | {name}) for each in held)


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
    outside = [Seen(file, machine, home.classes) for file in home.classes.files if file.module != machine.home]
    named = [move for move in moves_in(home) if move.name]
    deciding = {move.name for move in named if move.leads_from == machine.states}
    alone = [deciding, *({move.name} for move in named if not move.leads_from)]
    for names in alone:
        askers = [each for one in outside for each in _askers(one, names)]
        for seen, line in askers[1:]:
            says = f"Another function asks {' and '.join(sorted(names))} already, and saves what it gives. Have that one do it"
            yield seen.breach(line, says)
    others = {move.name for move in named if move.leads_from} - deciding if deciding else set[str]()
    says = f"This picks the next {machine.called} itself. Tell whatever moves it on what happened, and let that pick"
    yield from (seen.breach(line, says) for one in outside for seen, line in _askers(one, others))


def _askers(seen: Seen, names: AbstractSet[str]) -> Iterator[tuple[Seen, int]]:
    whole = {f"{seen.machine.home}.{name}" for name in names}
    asking = [node for node in values_of(seen.file) if seen.file.full_name(node) in whole]
    for line in dict.fromkeys(_line_of_its_function(seen.file, node) for node in asking):
        yield seen, line


def _line_of_its_function(file: TypedFile, node: ast.expr) -> int:
    within = (each for each in file.around(node) if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef))
    return next((each.lineno for each in within), 1)
