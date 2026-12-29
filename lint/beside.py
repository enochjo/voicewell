import ast
import functools
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from mypy.nodes import TypeInfo
from mypy.types import CallableType, Instance, LiteralType, NoneType, Type, get_proper_type

from lint.breach import Breach
from lint.machines import HOLDS_BY_KEY, kept_in, machines_in
from lint.rules import stands_in
from lint.saved import tables_with_a_state
from lint.sql_words import columns_changed_in, table_added_to, table_changed_in
from lint.statements import Statement
from lint.typed import TypedFile, called, everything_in, holds_changeable, is_yes_or_no, values_in
from lint.unions import Classes, fields_of, is_a_record
from lint.waiting import changing

_ONLY_SAY_WHICH = frozenset(
    {
        *("builtins.frozenset", "builtins.set", "typing.AbstractSet", "typing.MutableSet"),
        *("collections.Counter", "collections.deque", "builtins.list", "builtins.tuple", "typing.Sequence"),
    }
)
_NUMBERS = frozenset({"builtins.int", "builtins.float", "datetime.datetime", "datetime.date", "datetime.timedelta"})
_ASKED_OF_A_HANDLE = frozenset({"cancelled", "done", "is_set", "locked", "result"})
_PLAIN = frozenset({"builtins.int", "builtins.str"})
_INSTEAD = "Keep it in the state of that thing"


def kept_beside_a_state(classes: Classes, statements: Sequence[Statement]) -> Iterator[Breach]:
    beside = _Beside(classes, _every_state(classes), _ids_with_a_state(classes))
    for file in classes.files:
        if not stands_in(file.path):
            for keeper in (node for node in file.nodes if isinstance(node, ast.ClassDef)):
                yield from beside.kept_by(file, keeper)
            yield from beside.flags_among_handles(file)
            yield from beside.kept_for_all(file)
    yield from _rows_beside_a_state(classes, statements, beside.with_a_state)


@dataclass(frozen=True, eq=False)
class _Beside:
    classes: Classes
    states: AbstractSet[str]
    with_a_state: AbstractSet[str]

    def kept_by(self, file: TypedFile, keeper: ast.ClassDef) -> Iterator[Breach]:
        made = file.classes[keeper.lineno]
        if is_a_record(made):
            yield from self._said_again_in_a_record(file, made)
            return
        held, changed = fields_of(made), changing(keeper)
        kept = {fact: held[fact] for fact in changed if fact in held}
        keeps_states = any(self._is_one(each) for kind in kept.values() for each in kept_in(kind))
        for fact, kind in kept.items():
            why = self._says_more(kind) or (_counts(kind) if keeps_states else None)
            if why is not None:
                yield Breach("beside", file.path, changed[fact], f"{made.fullname}.{fact}", f"{fact} {why}. {_INSTEAD}")

    def flags_among_handles(self, file: TypedFile) -> Iterator[Breach]:
        for node in file.nodes:
            match node:
                case ast.Call(
                    func=ast.Attribute(
                        value=ast.Subscript(value=held) | ast.Call(func=ast.Attribute(value=held, attr="get")),
                        attr=asked,
                    )
                ) if asked in _ASKED_OF_A_HANDLE:
                    kinds = [] if (kept := file.type_of(held)) is None else list(values_in(kept))
                    if any(isinstance(kind, Instance) and any(map(self._has_a_state, kind.args)) for kind in kinds):
                        says = (
                            f"{ast.unparse(node)} says how something with a state stands, beside that state. {_INSTEAD}"
                        )
                        yield Breach("beside", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
                case _:
                    pass

    def kept_for_all(self, file: TypedFile) -> Iterator[Breach]:
        for step in (each for each in file.tree.body if isinstance(each, ast.Assign | ast.AnnAssign)):
            for name in step.targets if isinstance(step, ast.Assign) else [step.target]:
                held = file.type_of(name)
                inside = [] if held is None or not holds_changeable(held) else everything_in(held, into_functions=False)
                if any(map(self._has_a_state, inside)):
                    says = f"{ast.unparse(name)} says more of what has a state, for any function to change. {_INSTEAD}"
                    yield Breach("beside", file.path, step.lineno, f"{file.module}.{ast.unparse(name)}", says)

    def _has_a_state(self, held: Type) -> bool:
        key = get_proper_type(held)
        return isinstance(key, Instance) and key.type.fullname in self.with_a_state

    def _is_one(self, held: Type) -> bool:
        return bool(self.classes.one_of(held) & self.states)

    def _says_more(self, held: Type) -> str | None:
        whole = list(_whole(self.classes, held))
        if any(map(_only_says_which, whole)):
            return "only says yes or no of each thing in it, beside what those things are"
        for each in (one for part in whole for one in everything_in(part, into_functions=False)):
            if isinstance(each, Instance) and each.type.fullname in HOLDS_BY_KEY:
                key, kept = each.args
                ids = [one for one in everything_in(key, into_functions=False) if self._has_a_state(one)]
                if ids and not all(map(_is_a_handle, values_in(kept))) and not self._is_one(kept):
                    return f"says more of each {called(ids[0])}, which has a state, and the two can disagree"
        return None

    def _said_again_in_a_record(self, file: TypedFile, made: TypeInfo) -> Iterator[Breach]:
        held = fields_of(made)
        if made.fullname in self.states or not any(map(self._is_one, held.values())):
            return
        for name, kind in held.items():
            if not self._is_one(kind) and (is_yes_or_no(kind) or any(map(_may_differ, values_in(kind)))):
                says = f"{name} of {made.name} says more of how it stands, beside its state, and the two can disagree"
                line = self.classes.line_of[made.fullname]
                yield Breach("beside", file.path, line, f"{made.fullname}.{name}", f"{says}. {_INSTEAD}")


def _is_a_handle(kept: Type) -> bool:
    return isinstance(kept, CallableType) or (
        isinstance(kept, Instance) and kept.type.module_name.startswith("asyncio")
    )


def _counts(held: Type) -> str | None:
    values = list(values_in(held))
    is_plain = all(
        isinstance(value, NoneType | LiteralType)
        or (isinstance(value, Instance) and (value.type.fullname in _NUMBERS or is_yes_or_no(value)))
        for value in values
    )
    return (
        "changes beside the states kept here, so it can disagree with them. Work it out from them when it is asked for"
        if is_plain
        else None
    )


def _may_differ(value: Type) -> bool:
    return isinstance(value, NoneType | LiteralType) or (isinstance(value, Instance) and value.type.is_enum)


def _whole(classes: Classes, held: Type) -> Iterator[Type]:
    yield held
    for name in classes.one_of(held):
        yield from fields_of(classes.ours[name]).values() if is_a_record(classes.ours[name]) else ()


def _only_says_which(held: Type) -> bool:
    for value in values_in(held):
        if isinstance(value, Instance) and value.type.fullname in _ONLY_SAY_WHICH:
            return any(map(_is_an_id, everything_in(value.args[0], into_functions=False)))
        if isinstance(value, Instance) and value.type.fullname in HOLDS_BY_KEY:
            return _is_one_of_two(value.args[1])
    return False


def _is_an_id(held: Type) -> bool:
    return isinstance(held, Instance) and (held.type.is_newtype or held.type.fullname in _PLAIN)


def _is_one_of_two(held: Type) -> bool:
    values = list(values_in(held))
    return all(isinstance(value, NoneType | LiteralType) or is_yes_or_no(value) for value in values)


def _every_state(classes: Classes) -> frozenset[str]:
    return frozenset[str]().union(*(machine.states for machine in machines_in(classes)))


@functools.cache
def _ids_with_a_state(classes: Classes) -> AbstractSet[str]:
    states = _every_state(classes)
    return {
        held.type.fullname
        for file in classes.files
        if not stands_in(file.path)
        for made in file.classes.values()
        for held in _held_beside_a_state(classes, list(fields_of(made).values()), states)
        if isinstance(held, Instance) and held.type.is_newtype
    }


def said_of_one(classes: Classes, file: TypedFile, node: ast.expr) -> str | None:
    held = file.type_of(node)
    if isinstance(held, Instance) and held.type.fullname in _ids_with_a_state(classes):
        return held.type.name
    if isinstance(node, ast.Attribute):
        states = _every_state(classes)
        for made in file.classes_of(node.value):
            if is_a_record(made) and any(classes.one_of(kind) & states for kind in fields_of(made).values()):
                return made.name
    return None


def _held_beside_a_state(classes: Classes, fields: Sequence[Type], states: AbstractSet[str]) -> Iterator[Type]:
    if any(classes.one_of(held) & states for held in fields):
        yield get_proper_type(fields[0])
    for held in fields:
        for value in everything_in(held, into_functions=False):
            if isinstance(value, Instance) and value.type.fullname in HOLDS_BY_KEY:
                key, kept = value.args
                if classes.one_of(kept) & states:
                    yield get_proper_type(key)


def _rows_beside_a_state(
    classes: Classes, statements: Sequence[Statement], with_a_state: AbstractSet[str]
) -> Iterator[Breach]:
    holds = tables_with_a_state(classes, statements)
    for statement in statements:
        table = table_added_to(statement.sql)
        held = [statement.file.type_of(value) for value in statement.values]
        ids = [each.type.fullname for each in held if isinstance(each, Instance) and each.type.is_newtype]
        if table is not None and len(ids) == len(held) and not with_a_state.isdisjoint(ids):
            says = f"A row of {table} holds only ids, so it says yes or no of something that has a state. {_INSTEAD}"
            yield Breach("beside", statement.file.path, statement.line, table, says)
        changed = table_changed_in(statement.sql)
        if (
            changed in holds
            and (columns := columns_changed_in(statement.sql))
            and not _saves_only_the_state(classes, statement, columns)
        ):
            says = (
                f"This changes {' and '.join(columns)} of {changed}, and only the state of a row may change, as what "
                f"{holds[changed]} gave. Keep the rest in the state itself"
            )
            yield Breach("beside", statement.file.path, statement.line, str(changed), says)


def _saves_only_the_state(classes: Classes, statement: Statement, columns: Sequence[str]) -> bool:
    states = _every_state(classes)
    saved = [node for value in statement.values[:1] for node in ast.walk(value) if isinstance(node, ast.expr)]
    held = [each for node in saved if (each := statement.file.type_of(node)) is not None]
    return len(columns) == 1 and any(classes.one_of(each) & states for each in held)
