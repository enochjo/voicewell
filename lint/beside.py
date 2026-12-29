import ast
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet

from mypy.types import Instance, LiteralType, NoneType, Type, get_proper_type

from lint.breach import Breach
from lint.machines import machines_in
from lint.rules import stands_in
from lint.sql_words import table_added_to
from lint.statements import Statement
from lint.typed import everything_in, is_yes_or_no, values_in
from lint.unions import Classes, fields_of, is_a_record
from lint.waiting import changing

_ONLY_SAY_WHICH = frozenset(
    {
        *("builtins.frozenset", "builtins.set", "typing.AbstractSet", "typing.MutableSet"),
        *("collections.Counter", "collections.deque", "builtins.list", "builtins.tuple", "typing.Sequence"),
    }
)
_HOLDS_BY_KEY = frozenset({"builtins.dict", "typing.Mapping", "typing.MutableMapping", "collections.OrderedDict"})
_PLAIN = frozenset({"builtins.int", "builtins.str"})
_INSTEAD = "Keep it in the state of that thing"


def kept_beside_a_state(classes: Classes, statements: Sequence[Statement]) -> Iterator[Breach]:
    for file in classes.files:
        if stands_in(file.path):
            continue
        for keeper in (node for node in file.nodes if isinstance(node, ast.ClassDef)):
            made = file.classes.get(keeper.lineno)
            if made is None or is_a_record(made):
                continue
            held, changed = fields_of(made), changing(keeper)
            says_which = {fact for fact, kind in held.items() if any(map(_only_says_which, _whole(classes, kind)))}
            for fact in (each for each in changed if each in says_which):
                says = f"{fact} only says yes or no of each thing in it, beside what those things are. {_INSTEAD}"
                yield Breach("beside", file.path, changed[fact], f"{made.fullname}.{fact}", says)
    yield from _rows_of_ids(statements, _ids_with_a_state(classes))


def _whole(classes: Classes, held: Type) -> Iterator[Type]:
    yield held
    for name in classes.one_of(held):
        yield from fields_of(classes.ours[name]).values() if is_a_record(classes.ours[name]) else ()


def _only_says_which(held: Type) -> bool:
    for value in values_in(held):
        if isinstance(value, Instance) and value.type.fullname in _ONLY_SAY_WHICH:
            return any(map(_is_an_id, everything_in(value.args[0], into_functions=False)))
        if isinstance(value, Instance) and value.type.fullname in _HOLDS_BY_KEY:
            return _is_one_of_two(value.args[1])
    return False


def _is_an_id(held: Type) -> bool:
    return isinstance(held, Instance) and (held.type.is_newtype or held.type.fullname in _PLAIN)


def _is_one_of_two(held: Type) -> bool:
    values = list(values_in(held))
    return all(isinstance(value, NoneType | LiteralType) or is_yes_or_no(value) for value in values)


def _ids_with_a_state(classes: Classes) -> set[str]:
    states = frozenset[str]().union(*(machine.states for machine in machines_in(classes)))
    found = set[str]()
    for file in classes.files:
        for made in file.classes.values():
            for held in _held_beside_a_state(classes, list(fields_of(made).values()), states):
                if isinstance(held, Instance) and held.type.is_newtype:
                    found.add(held.type.fullname)
    return found


def _held_beside_a_state(classes: Classes, fields: Sequence[Type], states: AbstractSet[str]) -> Iterator[Type]:
    if any(classes.one_of(held) & states for held in fields):
        yield get_proper_type(fields[0])
    for held in fields:
        for value in values_in(held):
            if isinstance(value, Instance) and value.type.fullname in _HOLDS_BY_KEY:
                key, kept = value.args
                if classes.one_of(kept) & states:
                    yield get_proper_type(key)


def _rows_of_ids(statements: Sequence[Statement], with_a_state: AbstractSet[str]) -> Iterator[Breach]:
    for statement in statements:
        table = table_added_to(statement.sql)
        held = [statement.file.type_of(value) for value in statement.values]
        ids = [each.type.fullname for each in held if isinstance(each, Instance) and each.type.is_newtype]
        are_all_ids = len(ids) == len(held)
        if table is not None and are_all_ids and not with_a_state.isdisjoint(ids):
            says = f"A row of {table} holds only ids, so it says yes or no of something that has a state. {_INSTEAD}"
            yield Breach("beside", statement.file.path, statement.line, table, says)
