import ast
import functools
import re
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import cached_property

from mypy.nodes import TypeInfo
from mypy.types import CallableType, Instance, ProperType, Type, get_proper_type

from lint.breach import Breach
from lint.rules import stands_in
from lint.typed import TypedFile, functions_of, values_in
from lint.unions import Classes, answer_of, fields_of

_BEGINS_A_WORD = re.compile(r"(?<!^)(?=[A-Z])")
_HOLDS_BY_KEY = frozenset(
    {
        *("builtins.dict", "collections.OrderedDict", "collections.defaultdict", "collections.ChainMap"),
        *("typing.Mapping", "typing.MutableMapping", "collections.UserDict"),
    }
)
MOVES, BEGINS = "after", "begun"


@dataclass(frozen=True)
class Machine:
    home: str
    called: str
    in_order: tuple[str, ...]
    events: frozenset[str]
    never_move: frozenset[str]

    @cached_property
    def states(self) -> frozenset[str]:
        return frozenset(self.in_order)

    @property
    def last_kind(self) -> str:
        return _BEGINS_A_WORD.sub("_", self.in_order[-1].rpartition(".")[2]).lower()

    def is_home_of(self, module: str) -> bool:
        return module == self.home or module.startswith(f"{self.home}.")

    def breach(self, rule: str, file: TypedFile, line: int, *, says: str) -> Breach:
        return Breach(rule, file.path, line, f"{file.module}: {self.called}", says)


@dataclass(frozen=True)
class KeptState:
    file: TypedFile
    keeper: TypeInfo
    name: str
    held: Type


@functools.cache
def machines_in(classes: Classes) -> Sequence[Machine]:
    return [
        _machine(classes, file, node, signature=signature)
        for file in classes.files
        for node in file.tree.body
        if isinstance(node, ast.FunctionDef) and node.name == MOVES
        if (signature := file.signature(node)) is not None and signature.arg_types
        if classes.one_of(signature.arg_types[0]) & classes.one_of(answer_of(signature))
    ]


def _machine(classes: Classes, file: TypedFile, after: ast.FunctionDef, *, signature: CallableType) -> Machine:
    states, *told = (classes.one_of(held) for held in signature.arg_types)
    events = frozenset[str]().union(*told[:1])
    still = frozenset(_that_never_move(file, after))
    named = next((union for union in classes.named_unions if union.members == states), None)
    if named is None:
        return Machine(file.module, " and ".join(sorted(map(_short, states))), tuple(sorted(states)), events, still)
    return Machine(file.module, _short(named.name), tuple(classes.in_order(named.name)), events, still)


def _that_never_move(file: TypedFile, after: ast.FunctionDef) -> Iterator[str]:
    for match in (node for node in ast.walk(after) if isinstance(node, ast.Match)):
        for case in match.cases:
            match case.pattern, case.body:
                case ast.MatchClass(cls=kind), [ast.Assign(value=given)] if ast.unparse(given) == ast.unparse(
                    match.subject
                ):
                    yield from (made.fullname for made in file.classes_said(kind))
                case _:
                    pass


@functools.cache
def states_of(classes: Classes) -> AbstractSet[str]:
    return {state for machine in machines_in(classes) for state in machine.in_order}


def machine_of(classes: Classes, held: Type | None) -> Machine | None:
    kinds = frozenset[str]() if held is None else classes.one_of(held)
    return next((one for one in machines_in(classes) if one.states & kinds and not kinds <= one.never_move), None)


def kept_in(held: Type) -> Iterator[ProperType]:
    for value in values_in(held):
        if isinstance(value, Instance) and _holds_by_key(value):
            yield from kept_in(value.args[1])
        else:
            yield value


def _short(name: str) -> str:
    return name.rpartition(".")[2]


def places_of(classes: Classes, machine: Machine) -> Sequence[KeptState]:
    moving = machine.states - machine.never_move
    return [place for place in _places(classes) if moving & classes.held_in(place.held)]


@functools.cache
def _places(classes: Classes) -> Sequence[KeptState]:
    states = states_of(classes)
    return [
        KeptState(file, made, name, held)
        for file in classes.files
        if not stands_in(file.path)
        for made in file.classes.values()
        if made.fullname not in states
        for name, held in fields_of(made).items()
        if classes.held_in(held) & states
    ]


@functools.cache
def ids_of(classes: Classes, machine: Machine) -> AbstractSet[str]:
    signatures = [
        signature
        for file in classes.files
        if not stands_in(file.path) and not machine.is_home_of(file.module)
        for function in functions_of(file)
        if (signature := file.signature(function)) is not None
        if machine_of(classes, answer_of(signature)) is machine
    ]
    told = [get_proper_type(held) for signature in signatures for held in signature.arg_types]
    read_by = {held.type.fullname for held in told if isinstance(held, Instance) and held.type.is_newtype}
    return read_by | {key for place in places_of(classes, machine) if (key := key_of(place.held))}


def key_of(held: Type | None) -> str:
    found = None if held is None else get_proper_type(held)
    if not isinstance(found, Instance) or not _holds_by_key(found):
        return ""
    key = get_proper_type(found.args[0])
    is_an_id = isinstance(key, Instance) and key.type.is_newtype
    return key_of(found.args[1]) or (key.type.fullname if isinstance(key, Instance) and is_an_id else "")


def _holds_by_key(held: Instance) -> bool:
    return held.type.fullname in _HOLDS_BY_KEY
