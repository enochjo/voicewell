import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from mypy.types import CallableType, LiteralType, Type, TypeVarType, UnionType, get_proper_type

from lint.breach import Breach
from lint.machines import COPIES, Seen, listed
from lint.typed import TypedFile, functions_of, is_any, is_text, only_asks, values_in
from lint.unions import answer_of, fields_of, functions_in


@dataclass(frozen=True)
class Move:
    function: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda
    leads_from: frozenset[str]
    leads_to: frozenset[str]
    signature: CallableType

    @property
    def name(self) -> str:
        return "" if isinstance(self.function, ast.Lambda) else self.function.name

    @property
    def keeps_its_kind(self) -> bool:
        return any(isinstance(each, TypeVarType) and each in self.signature.arg_types for each in self._given)

    @property
    def leads_elsewhere(self) -> Sequence[Type]:
        return [each for each in self._given if not isinstance(each, TypeVarType)]

    @property
    def _given(self) -> Sequence[Type]:
        given = get_proper_type(answer_of(self.signature))
        return given.items if isinstance(given, UnionType) else [given]


def moves_in(seen: Seen) -> Iterator[Move]:
    for function in functions_of(seen.file):
        signature = seen.file.signature(function)
        if signature is not None and (gives := seen.holds(answer_of(signature))):
            takes = frozenset(state for held in signature.arg_types for state in seen.holds(held))
            yield Move(function, takes, gives, signature)


def badly_moved(seen: Seen) -> Iterator[Breach]:
    decide, begin, read = list[Move](), list[Move](), list[Move]()
    yield from _led_back(seen)
    for move in moves_in(seen):
        if move.leads_from:
            yield from _badly_led_on(seen, move)
            yield from _told_what_to_be(seen, move)
            if move.leads_from == seen.machine.states:
                decide.append(move)
        elif _makes(seen, move):
            yield from _badly_begun(seen, move)
            if not move.name.startswith("_"):
                (read if move.leads_to == seen.machine.states else begin).append(move)
    for event in dict.fromkeys(event for move in decide for event in events_of(seen, move.signature)):
        yield from _event_that_settles_it(seen, event)
    yield from _more_than_one(seen, decide=decide, begin=begin, read=read)


def _more_than_one(
    seen: Seen, *, decide: Sequence[Move], begin: Sequence[Move], read: Sequence[Move]
) -> Iterator[Breach]:
    for does, moves in (("move", decide), ("begin", begin), ("read", read)):
        for move in moves[1:]:
            says = f"{moves[0].name} may {does} any {seen.machine.called} already, and one is all there may be. Put this inside it"
            yield seen.breach(move.function.lineno, says)


def _led_back(seen: Seen) -> Iterator[Breach]:
    moves = list(moves_in(seen))
    if not seen.machine.name or not any(_reads_back(move) for move in moves):
        return
    order = seen.machine.in_order
    for move in moves:
        for state in move.leads_from if len(move.leads_from) == 1 else ():
            earlier = {to for to in move.leads_to & set(order) if order.index(to) < order.index(state)}
            if earlier:
                says = (
                    f"{listed({state})} comes after {listed(earlier)} in {seen.machine.called}, which is saved, and what is "
                    "saved only moves on. Lead to what comes later, or name a new state"
                )
                yield seen.breach(move.function.lineno, says)


def _reads_back(move: Move) -> bool:
    given = move.function.args.args
    return not move.leads_from and any(is_text(held) for held in move.signature.arg_types[: len(given)])


def events_of(seen: Seen, signature: CallableType) -> Iterator[str]:
    for held in signature.arg_types:
        yield from () if seen.is_one(held) else seen.classes.one_of(held)


def _told_what_to_be(seen: Seen, move: Move) -> Iterator[Breach]:
    told = [held for held in move.signature.arg_types if not seen.is_one(held)]
    carries_one = any(seen.carries(name, frozenset()) for held in told for name in seen.classes.held_in(held))
    gives_one = any(seen.holds(one.ret_type) for held in told for one in _functions_told(seen, held))
    takes_two = any(map(seen.holds, told)) or len(move.signature.arg_types) - len(told) > 1
    if carries_one or gives_one or takes_two:
        says = (
            f"What this is told carries a state of {seen.machine.called}, so whoever tells it picks what follows. Say what "
            "happened, and work the state out here"
        )
        yield seen.breach(move.function.lineno, says)


def _event_that_settles_it(seen: Seen, event: str) -> Iterator[Breach]:
    made = seen.classes.ours[event]
    for name, held in fields_of(made).items() if made.module_name == seen.machine.home else ():
        words = [value for value in values_in(held) if isinstance(value, LiteralType) and isinstance(value.value, str)]
        if len(words) > 1:
            says = (
                f"The {name} of {made.name} is one of several words, so whoever tells it picks what follows. Name an event "
                "for each thing that can happen"
            )
            yield seen.breach(seen.classes.line_of[event], says)
        if any(functions_in(held)):
            says = (
                f"The {name} of {made.name} is a function, so this machine could ask outside halfway. Ask first, and tell "
                "the machine the answer"
            )
            yield seen.breach(seen.classes.line_of[event], says)


def _functions_told(seen: Seen, held: Type) -> Iterator[CallableType]:
    yield from functions_in(held)
    for name in seen.classes.held_in(held):
        for kept in fields_of(seen.classes.ours[name]).values():
            yield from functions_in(kept)


def _badly_begun(seen: Seen, move: Move) -> Iterator[Breach]:
    if seen.is_one(answer_of(move.signature)) != move.leads_to:
        yield _hides_a_state(seen, move)
    elif move.leads_to != seen.machine.states:
        yield from _says_too_much(seen, move, move.leads_to)


def _badly_led_on(seen: Seen, move: Move) -> Iterator[Breach]:
    if seen.is_one(answer_of(move.signature)) != move.leads_to:
        yield _hides_a_state(seen, move)
    elif move.leads_from == seen.machine.states:
        yield from _decided_in_place(seen, move)
    elif move.keeps_its_kind:
        yield from _says_too_much(
            seen, move, frozenset(state for each in move.leads_elsewhere for state in seen.is_one(each))
        )
    elif len(move.leads_from) > 1:
        says = f"This leads from {listed(move.leads_from)}, so it doesn't say where each can go. Write one for each"
        yield seen.breach(move.function.lineno, says)
    else:
        yield from _says_too_much(seen, move, move.leads_to)


def _hides_a_state(seen: Seen, move: Move) -> Breach:
    says = f"This hides a state of {seen.machine.called} inside something else. Give back the state alone"
    return seen.breach(move.function.lineno, says)


def _makes(seen: Seen, move: Move) -> bool:
    return any(
        (seen.is_named_by(node) or seen.file.asked(node) in COPIES) and not only_asks(seen.file, node)
        for node in ast.walk(move.function)
        if isinstance(node, ast.Name | ast.Attribute)
    )


def _decided_in_place(seen: Seen, move: Move) -> Iterator[Breach]:
    says = f"This makes a state from any {seen.machine.called}, so nothing says which may lead to it. Make it where one leads on"
    for node in ast.walk(move.function):
        if isinstance(node, ast.Call):
            gives_one = seen.holds(seen.file.type_of(node)) and not _begins(seen.file, node)
            comes_from_nothing = gives_one and not _asks_for_one(seen, node)
            if comes_from_nothing or seen.is_named_by(node.func) or seen.file.asked(node.func) in COPIES:
                yield seen.breach(node.lineno, says)


def _begins(file: TypedFile, node: ast.Call) -> bool:
    case = next((each for each in file.around(node) if isinstance(each, ast.match_case)), None)
    return case is not None and isinstance(case.pattern, ast.MatchSingleton)


def _asks_for_one(seen: Seen, call: ast.Call) -> bool:
    asked = seen.file.type_of(call.func)
    if not isinstance(asked, CallableType) or asked.is_type_obj():
        return bool(seen.given_to(call))
    return any(map(seen.holds, asked.arg_types))


def _says_too_much(seen: Seen, move: Move, leads_to: frozenset[str]) -> Iterator[Breach]:
    if isinstance(move.function, ast.Lambda):
        given = [move.function.body]
    else:
        given = [node.value for node in _own_returns(move.function) if node.value is not None]
    held = [seen.file.type_of(each) for each in given]
    never = leads_to - {state for each in held for state in seen.is_one(each)}
    if never or any(is_any(each) for each in held):
        says = f"This says it can lead to {listed(never or leads_to)}, and it never does. Name only what can follow"
        yield seen.breach(move.function.lineno, says)


def _own_returns(function: ast.AST) -> Iterator[ast.Return]:
    for inner in ast.iter_child_nodes(function):
        if isinstance(inner, ast.Return):
            yield inner
        elif not isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            yield from _own_returns(inner)
