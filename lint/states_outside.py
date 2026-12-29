import ast
import functools
import re
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet

from mypy.nodes import TypeInfo
from mypy.types import CallableType, Instance, Overloaded, Type

from lint.breach import Breach
from lint.machines import Machine, ids_of, kept_in, key_of, machine_of, machines_in, places_of, states_of
from lint.origins import given_to
from lint.rules import stands_in
from lint.typed import FUNCTIONS, TypedFile, is_a_constant, is_yes_or_no, names_in, only_asks, values_given, values_in
from lint.unions import Classes, fields_of, is_a_record
from lint.what_is_saved import Saved, homes_saved

_ASK_BESIDE = "Ask a function beside {home}, which says yes or no, or gives a record"
_TIMES = frozenset({"datetime.datetime", "datetime.timedelta"})
_NAMES_A_TIME = re.compile(r"elapsed_\w+$")
_MONEY = frozenset({"voicewell.shared.money.Money"})
_RUNS_SQL = frozenset({"execute", "read"})
_PASSES_ON = (ast.IfExp, ast.NamedExpr, ast.Await, ast.Starred, ast.Tuple, ast.List, ast.comprehension, ast.BoolOp)
_TAKES_IT_WHOLE = (ast.Assign, ast.AnnAssign, ast.Return, ast.Yield, ast.Expr, ast.For, ast.AsyncFor, ast.withitem)
_COUNTS = frozenset({"bool", "float", "int", "str", "sum"})
_IN_A_ROW = (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)


def states_used_otherwise(classes: Classes, tables: Mapping[str, Saved]) -> Iterator[Breach]:
    yield from _kept_somewhere_else(classes, homes_saved(tables))
    for file in classes.files:
        if not stands_in(file.path):
            machines = [machine for machine in machines_in(classes) if not machine.is_home_of(file.module)]
            for node in file.nodes:
                yield from _used(classes, file, node, machines=machines)


def _used(classes: Classes, file: TypedFile, node: ast.AST, *, machines: Sequence[Machine]) -> Iterator[Breach]:
    match node:
        case ast.Match():
            yield from _answers_here(classes, file, node)
        case ast.MatchClass():
            yield from _taken_apart(file, node, machines)
        case ast.Name(id="repr" | "str" | "type") if _is_put_to_states(classes, file, node, machines=machines):
            says = f"{node.id} makes text or a class of each state here, where no type names each kind. Match on each"
            yield Breach("states", file.path, node.lineno, file.module, says)
        case ast.Call():
            yield from _counted(classes, file, node, machines=machines)
            yield from _kept_as_a_yes(classes, file, node)
        case ast.Compare(ops=[ast.Lt() | ast.LtE() | ast.Gt() | ast.GtE()]) if _tells_time(classes, file, node):
            says = (
                f"{ast.unparse(node)} says how far something has got by the clock, beside the machine that says so. Tell that "
                "machine that time passed, and ask it"
            )
            yield Breach("states", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
        case ast.Attribute(value=told) | ast.Subscript(value=told) | ast.Compare(left=told) if _is_a(
            file, told, _MONEY
        ):
            says = f"{ast.unparse(told)} is written for a person to read. Go by the cents it was written from"
            yield Breach("states", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
        case _:
            pass
    if isinstance(node, ast.expr) and not only_asks(file, node):
        machine = machine_of(classes, file.type_of(node))
        if machine is not None and machine in machines:
            yield from _done_with(classes, file, node, machine=machine)


def _tells_time(classes: Classes, file: TypedFile, compared: ast.Compare) -> bool:
    machines = machines_in(classes)
    is_told = any(machine.home.split(".")[:2] == file.module.split(".")[:2] for machine in machines)
    if not is_told or file.module.endswith(".adapter") or any(each.is_home_of(file.module) for each in machines):
        return False
    within = next((each for each in file.around(compared) if isinstance(each, FUNCTIONS)), file.tree)
    set_to = [value for node in ast.walk(within) for name in names_in(compared) for value in given_to(name, node)]
    parts = [each for one in (compared, *set_to) for each in ast.walk(one) if isinstance(each, ast.expr)]
    return any(_is_a(file, each, _TIMES) or _NAMES_A_TIME.search(ast.unparse(each)) for each in parts)


def _is_a(file: TypedFile, told: ast.expr, kinds: AbstractSet[str]) -> bool:
    values = [] if (held := file.type_of(told)) is None else values_in(held)
    return any(isinstance(one, Instance) and one.type.fullname in kinds for one in values)


def _is_put_to_states(classes: Classes, file: TypedFile, asked: ast.Name, *, machines: Sequence[Machine]) -> bool:
    call = next((each for each in file.around(asked) if isinstance(each, ast.Call)), None)
    held = [file.type_of(each) for each in values_given(call)] if call is not None and call.func is not asked else []
    states = frozenset[str]().union(*(machine.states for machine in machines))
    return any(classes.held_in(each) & states for each in held if each is not None)


def _done_with(classes: Classes, file: TypedFile, node: ast.expr, *, machine: Machine) -> Iterator[Breach]:
    how = _misused(classes, file, node, machine=machine)
    if how is not None:
        says = f"{ast.unparse(node)} is a {machine.called}, and this {how}. Match on it, or hand it on whole. {_ASK_BESIDE.format(home=machine.home)}"
        yield machine.breach("states", file, node.lineno, says=says)
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and _is_from_further_out(file, node):
        says = f"{node.id} is a {machine.called} kept here for later, when it may have changed. Ask for it when it is needed"
        yield machine.breach("machines", file, node.lineno, says=says)


def _misused(classes: Classes, file: TypedFile, node: ast.expr, *, machine: Machine) -> str | None:
    match file.holders[node]:
        case ast.Attribute(attr=name):
            return f"reads its {name}"
        case ast.Call() as call if call.func is not node:
            return _handed_to(classes, file, call, machine=machine)
        case ast.keyword() as named:
            return _handed_to(classes, file, file.holders[named], machine=machine)
        case ast.Compare():
            return _held_against(classes, file, node, machine=machine)
        case ast.If() | ast.While() | ast.Assert() | ast.UnaryOp():
            return "asks whether there is one"
        case ast.IfExp(test=test) if test is node:
            return "asks whether there is one"
        case ast.JoinedStr() | ast.FormattedValue():
            return "writes it as text"
        case ast.Match() | ast.Call() | ast.Subscript(ctx=ast.Load()) | ast.Lambda():
            return None if not isinstance(file.holders[node], ast.Lambda) else "answers with it later"
        case ast.Assign(targets=[ast.Attribute() | ast.Subscript() as place]) if not _is_kept_there(
            classes, file, place
        ):
            return f"keeps it in {ast.unparse(place)}, which any object may follow"
        case holder if isinstance(holder, (*_PASSES_ON, *_TAKES_IT_WHOLE, *_IN_A_ROW)):
            return None
        case _:
            return "does something else with it"


def _is_kept_there(classes: Classes, file: TypedFile, place: ast.expr) -> bool:
    held = place.value if isinstance(place, ast.Subscript) else place
    kinds = (
        [fields_of(made).get(held.attr) for made in file.classes_of(held.value)]
        if isinstance(held, ast.Attribute)
        else [file.type_of(held)]
    )
    return any(classes.held_in(kind) & states_of(classes) for kind in kinds if kind is not None)


def _handed_to(classes: Classes, file: TypedFile, call: ast.AST, *, machine: Machine) -> str | None:
    if not isinstance(call, ast.Call):
        return "hands it on among others"
    if file.asked(call.func) == "voicewell.shared.wire.written":
        return None if _goes_to_its_row(file, call) else "writes it as text away from its row"
    if ast.unparse(call.func) == "isinstance":
        named = {made.fullname for each in ast.walk(call.args[1]) for made in _classes_named(file, each)}
        return "tells its kind by isinstance" if named & machine.states else None
    held = file.type_of(call.func)
    asked = held.items[0] if isinstance(held, Overloaded) else held
    if not isinstance(asked, CallableType) or not any(classes.one_of(one) & machine.states for one in _wanted(asked)):
        return f"hands it to {ast.unparse(call.func)}, which takes anything"
    would_keep_it = asked.is_type_obj() and not is_a_record(asked.type_object())
    return f"hands it to a {asked.type_object().name}, which would keep it" if would_keep_it else None


def _goes_to_its_row(file: TypedFile, call: ast.Call) -> bool:
    outer = next(each for each in file.around(call) if not isinstance(each, ast.Tuple | ast.List))
    return isinstance(outer, ast.Call) and isinstance(outer.func, ast.Attribute) and outer.func.attr in _RUNS_SQL


def _wanted(asked: CallableType) -> Iterator[Type]:
    for held in asked.arg_types:
        yield from kept_in(held)


def _classes_named(file: TypedFile, node: ast.AST) -> Iterator[TypeInfo]:
    yield from file.classes_said(node) if isinstance(node, ast.expr) else ()


def _held_against(classes: Classes, file: TypedFile, node: ast.expr, *, machine: Machine) -> str | None:
    match file.holders[node]:
        case ast.Compare(left=one, ops=[ast.Is() | ast.IsNot()], comparators=[other]):
            against = other if one is node else one
            is_none = isinstance(against, ast.Constant) and against.value is None
            is_a_state = machine_of(classes, file.type_of(against)) is machine
            return None if is_none or is_a_state else "holds it against something"
        case _:
            return "holds it against something"


def _taken_apart(file: TypedFile, pattern: ast.MatchClass, machines: Sequence[Machine]) -> Iterator[Breach]:
    named = {made.fullname for made in file.classes_said(pattern.cls)}
    for machine in machines:
        if named & machine.states and (pattern.patterns or pattern.kwd_patterns):
            says = (
                f"This takes a {machine.called} apart. Name only its kind here. {_ASK_BESIDE.format(home=machine.home)}"
            )
            yield machine.breach("states", file, pattern.cls.lineno, says=says)


def _counted(classes: Classes, file: TypedFile, call: ast.Call, *, machines: Sequence[Machine]) -> Iterator[Breach]:
    machine = _answered_of(classes, file, call)
    if machine is None or machine not in machines:
        return
    match file.holders[call]:
        case (
            ast.Call(func=ast.Name(id="int" | "float" | "str" | "sum"))
            | ast.BinOp()
            | ast.Subscript()
            | ast.FormattedValue()
        ):
            is_counted = True
        case ast.IfExp(test=test, body=one, orelse=other) if test is call:
            is_counted = any(isinstance(each, ast.Constant) and isinstance(each.value, int) for each in (one, other))
        case _:
            is_counted = False
    if is_counted:
        says = f"This makes a number or a word of {ast.unparse(call)}, so what reads it can't tell which {machine.called} it is. Hand on the yes or no"
        yield machine.breach("states", file, call.lineno, says=says)


def _kept_as_a_yes(classes: Classes, file: TypedFile, call: ast.Call) -> Iterator[Breach]:
    if not file.classes_said(call.func) or ast.unparse(call.func) in _COUNTS:
        return
    within = next((each for each in file.around(call) if isinstance(each, FUNCTIONS)), file.tree)
    for given in values_given(call):
        named = given.id if isinstance(given, ast.Name) else ""
        for said in (given, *(value for node in ast.walk(within) for value in given_to(named, node))):
            machine = _answered_of(classes, file, said)
            if machine is not None and not machine.is_home_of(file.module):
                says = (
                    f"{ast.unparse(call.func)} would go on saying what {ast.unparse(said)} said of a {machine.called}, once that has "
                    "changed. Ask it where it is used"
                )
                yield machine.breach("states", file, given.lineno, says=says)


def _answered_of(classes: Classes, file: TypedFile, said: ast.expr) -> Machine | None:
    if not isinstance(said, ast.Call) or not is_yes_or_no(file.type_of(said)):
        return None
    held = (file.type_of(each) for each in values_given(said))
    return next((found for each in held if (found := machine_of(classes, each)) is not None), None)


def _answers_here(classes: Classes, file: TypedFile, match: ast.Match) -> Iterator[Breach]:
    machine = machine_of(classes, file.type_of(match.subject))
    if machine is None:
        return
    for case in match.cases:
        for node in (each for step in case.body for each in ast.walk(step)):
            made_up = _made_up(file, node, may_say_yes=machine.is_home_of(file.module))
            if made_up is not None:
                says = (
                    f"This makes up {ast.unparse(made_up)} for one kind of {machine.called}, so what reads it can't tell which. "
                    f"{_ASK_BESIDE.format(home=machine.home)}"
                )
                yield machine.breach("states", file, made_up.lineno, says=says)


def _made_up(file: TypedFile, node: ast.AST, *, may_say_yes: bool) -> ast.expr | None:
    match node:
        case (
            ast.Return(value=ast.expr() as made)
            | ast.Yield(value=ast.expr() as made)
            | ast.Assign(value=made)
            | ast.AnnAssign(value=ast.expr() as made)
            | ast.AugAssign(value=made)
        ):
            is_a_yes = isinstance(made, ast.Constant) and isinstance(made.value, bool)
            return made if (is_a_yes and not may_say_yes) or _is_made_up(file, made) else None
        case _:
            return None


def _is_made_up(file: TypedFile, value: ast.expr) -> bool:
    asked = {id(node.func) for node in ast.walk(value) if isinstance(node, ast.Call)}
    names = [node for node in ast.walk(value) if isinstance(node, ast.Name) and id(node) not in asked]
    said = [each.value for each in ast.walk(value) if isinstance(each, ast.Constant)]
    is_said = any(not isinstance(each, bool | None) for each in said) or any(is_a_constant(each.id) for each in names)
    return is_said and all(is_a_constant(each.id) or file.classes_said(each) for each in names)


def _is_from_further_out(file: TypedFile, used: ast.Name) -> bool:
    within = next((each for each in file.around(used) if isinstance(each, FUNCTIONS)), None)
    if within is None:
        return False
    return used.id not in _names_set_in(within) and any(
        used.id in _names_set_in(each) for each in file.around(within) if isinstance(each, FUNCTIONS)
    )


@functools.cache
def _names_set_in(function: ast.AST) -> AbstractSet[str]:
    given = {each.arg for each in ast.walk(function) if isinstance(each, ast.arg)}
    inner = [each for each in ast.walk(function) if isinstance(each, FUNCTIONS) and each is not function]
    skipped = {id(node) for each in inner for node in ast.walk(each)}
    return given - {each.arg for one in inner for each in ast.walk(one.args) if isinstance(each, ast.arg)} | {
        node.id
        for node in ast.walk(function)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and id(node) not in skipped
    }


def _kept_somewhere_else(classes: Classes, saved: AbstractSet[str]) -> Iterator[Breach]:
    machines = [machine for machine in machines_in(classes) if machine.in_order]
    ids = {key: machine for machine in machines if machine.home in saved for key in ids_of(classes, machine)}
    for machine in machines:
        places = places_of(classes, machine)
        for place in places:
            line = classes.line_of[place.keeper.fullname]
            of_another = ids.get(key_of(place.held))
            if is_a_record(place.keeper) or not any(
                classes.one_of(each) & machine.states for each in kept_in(place.held)
            ):
                says = (
                    f"{place.keeper.name} would go on holding its {place.name}, a {machine.called}, once that has changed. Hold what "
                    f"tells which one it is, and ask for its {machine.called} where it is used"
                )
            elif place is not places[0] or machine.home in saved:
                where = "a table" if machine.home in saved else f"{places[0].keeper.name}.{places[0].name}"
                says = f"{where} keeps each {machine.called} already, and the two can disagree. Ask what keeps it"
            elif of_another is not None:
                says = (
                    f"This keeps a {machine.called} of what has a {of_another.called} already, which a restart would forget. Make it a "
                    f"{of_another.called}, or a fact in one"
                )
            else:
                continue
            yield machine.breach("states", place.file, line, says=says)
