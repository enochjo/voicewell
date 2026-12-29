import ast
from collections.abc import Iterator, Mapping, Sequence

from mypy.nodes import Decorator, TypeInfo
from mypy.types import CallableType, Instance, NoneType, Type

from lint.asks import asked_by, that_ask
from lint.breach import Breach
from lint.carried_on import Changing, begun_again_changed, carried_round, held_by_an_inner_one, name_of, tried_in_a_loop
from lint.changeable import CHANGES, SEVERAL, changed_at, may_change
from lint.facts_that_change import FACTS
from lint.files import is_deployed
from lint.machines import kept_in, states_of
from lint.origins import Origins
from lint.rules import stands_in
from lint.typed import (
    FUNCTIONS,
    TypedFile,
    called,
    everything_in,
    functions_of,
    holds_changeable,
    is_any,
)
from lint.unions import Classes, fields_of, is_a_record

_ASKED_OF_A_HANDLE = frozenset({"cancelled", "done", "empty", "full", "is_set", "locked", "qsize"})
_STILL_THE_SAME = frozenset(
    {"all", "any", "bool", "dict", "enumerate", "frozenset", "iter", "len", "list", "next", "set", "sorted", "tuple"}
)
READS_A_TABLE = "voicewell.front_desk.database.Database.read"
_MAKE_IT_A_STATE = (
    "What says how something stands is a state: give it a machine, as session/turn_life.py is, and tell that what "
    "happened. If it is only worked out from something else, work it out where it is asked for. The few facts that may "
    "change are in lint/facts_that_change.py"
)


def what_changes(classes: Classes, facts: Mapping[str, str]) -> Iterator[Breach]:
    for file in classes.files:
        for found in _all_that_changes(classes, file):
            if found.place not in facts:
                says = f"{found.place.partition(': ')[0]} {found.does}, and nothing says what may follow what. {_MAKE_IT_A_STATE}"
                yield Breach("changes", file.path, found.line, found.place, says)
        for node in file.nodes if _is_deployed(file) else ():
            yield from _handle_asked(file, node)


def facts_no_longer_there(files: Sequence[TypedFile]) -> Iterator[Breach]:
    classes = Classes(files)
    met = {found.place for file in classes.files for found in _all_that_changes(classes, file)}
    here = next(file for file in classes.files if file.module.startswith("voicewell"))
    for place in FACTS.keys() - met:
        yield Breach(
            "changes", here.path, 1, place, f"{place} changes no more. Take it out of lint/facts_that_change.py"
        )


def _handle_asked(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.Call(func=ast.Attribute(value=ast.Attribute() | ast.Subscript() as held, attr=asked)) if (
            asked in _ASKED_OF_A_HANDLE and may_change(file.type_of(held))
        ):
            says = f"{ast.unparse(node)} asks a handle how something stands. {_MAKE_IT_A_STATE}"
            yield Breach("changes", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
        case ast.Attribute(ctx=ast.Load()) if (
            _holds_handles(file, node) and (taken := _taken_for_a_yes(file, node)) is not None
        ):
            says = f"{ast.unparse(taken)} takes having a handle for how something stands. {_MAKE_IT_A_STATE}"
            yield Breach("changes", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
        case _:
            pass


def _taken_for_a_yes(file: TypedFile, held: ast.Attribute) -> ast.AST | None:
    inner: ast.AST = held
    for outer in file.around(held):
        match outer:
            case ast.If(test=test, body=body) | ast.While(test=test, body=body) if test is inner:
                return None if ast.unparse(held) in "".join(map(ast.unparse, body)) else test
            case ast.Attribute(attr=does) if does in CHANGES:
                return None
            case ast.Call(func=asked) if inner is not asked and ast.unparse(asked) not in _STILL_THE_SAME:
                return None
            case ast.Subscript() | ast.For() | ast.AsyncFor() | ast.Expr() | ast.Delete() | ast.AugAssign():
                return None
            case ast.stmt():
                return outer
            case _:
                inner = outer
    return None


def _holds_handles(file: TypedFile, held: ast.expr) -> bool:
    kept = file.type_of(held)
    kinds = [] if kept is None or not holds_changeable(kept) else list(everything_in(kept, into_functions=False))
    return any(
        isinstance(kind, CallableType)
        or (isinstance(kind, Instance) and kind.type.module_name.startswith(("asyncio", "_asyncio")))
        for kind in kinds
    )


def _all_that_changes(classes: Classes, file: TypedFile) -> Iterator[Changing]:
    if not _is_deployed(file):
        return
    yield from _Fields(classes, file).found()
    yield from _at_the_top(file)
    yield from _kept_by_its_answers(file)
    yield from begun_again_changed(file)
    yield from tried_in_a_loop(file)
    for function in functions_of(file):
        yield from held_by_an_inner_one(file, function)
        yield from carried_round(file, function)


class _Fields:
    def __init__(self, classes: Classes, file: TypedFile) -> None:
        self._classes = classes
        self._file = file
        self._origins = Origins(file)
        self._states = states_of(classes)
        self._changed = dict(self._changed_later())
        self._begun_as_more = set(self._begun_as_what_changes())

    def found(self) -> Iterator[Changing]:
        for made in self._file.classes.values():
            for name, held in fields_of(made).items():
                if name in made.names and not made.is_enum and not self._holds_states(made, held):
                    yield from self._found_in(made, name, held)
            for of, name in self._changed:
                if of == made.fullname and name not in fields_of(made):
                    yield Changing(f"{of}.{name}", self._changed[of, name], "is changed by a class that inherits it")
        for node in self._file.nodes:
            yield from self._set_from_outside(node)

    def _found_in(self, made: TypeInfo, name: str, held: Type) -> Iterator[Changing]:
        place, line = f"{made.fullname}.{name}: {self._shape(held)}", self._classes.line_of[made.fullname]
        if (made.fullname, name) in self._changed:
            yield Changing(place, self._changed[made.fullname, name], "is changed after it is made")
        elif may_change(held) or (made.fullname, name) in self._begun_as_more:
            yield Changing(place, line, "can be changed by whoever holds it")

    def _holds_states(self, made: TypeInfo, held: Type) -> bool:
        kinds = [each for each in kept_in(held) if not isinstance(each, NoneType)]
        return not is_a_record(made) and all(self._classes.one_of(each) & self._states for each in kinds)

    def _shape(self, held: Type) -> str:
        said, met = called(held), set[str]()
        to_read = sorted(self._classes.held_in(held))
        while to_read:
            made = self._classes.ours[name := to_read.pop()]
            is_its_own = is_a_record(made) and made.module_name == self._file.module and name not in self._states
            if is_its_own and name not in met:
                met.add(name)
                fields = fields_of(made)
                said += f"; {made.name}({', '.join(f'{one}: {called(kind)}' for one, kind in fields.items())})"
                to_read += sorted(each for kind in fields.values() for each in self._classes.held_in(kind))
        return said

    def _changed_later(self) -> Iterator[tuple[tuple[str, str], int]]:
        for node in self._file.nodes:
            for changed in self._changed_by(node):
                for owner, name in self._origins.comes_from(changed, frozenset()):
                    if self._origins.is_itself(owner) and not self._is_being_made(changed, node):
                        yield from (((made.fullname, name), changed.lineno) for made in self._file.classes_of(owner))

    def _begun_as_what_changes(self) -> Iterator[tuple[str, str]]:
        for kept, value in _kept_when_made(self._file):
            held = self._file.type_of(value)
            is_several = any(made.fullname in SEVERAL for made in self._file.classes_of(value))
            if isinstance(kept, ast.Attribute) and may_change(held) and not is_several:
                yield from ((made.fullname, kept.attr) for made in self._file.classes_of(kept.value))

    def _is_being_made(self, changed: ast.expr, node: ast.AST) -> bool:
        within = next((each for each in self._file.around(changed) if isinstance(each, FUNCTIONS)), None)
        sets_whole = isinstance(node, ast.Attribute)
        return sets_whole and isinstance(within, ast.FunctionDef) and within.name == "__init__"

    def _changed_by(self, node: ast.AST) -> Iterator[ast.expr]:
        is_a_call = isinstance(node, ast.Call)
        for changed in changed_at(node):
            held = self._file.type_of(changed)
            if not is_a_call or is_any(held) or may_change(held):
                yield changed

    def _set_from_outside(self, node: ast.AST) -> Iterator[Changing]:
        for changed in changed_at(node):
            for owner, name in self._origins.comes_from(changed, frozenset()):
                if not self._origins.is_itself(owner):
                    place = f"{self._file.module}.{ast.unparse(owner)}.{name}"
                    yield Changing(place, changed.lineno, "is set from outside")


def _at_the_top(file: TypedFile) -> Iterator[Changing]:
    in_a_class = [step for made in file.tree.body if isinstance(made, ast.ClassDef) for step in made.body]
    for step in (*file.tree.body, *in_a_class):
        for name in _named_in(step):
            held = file.type_of(name)
            if name.id != "__all__" and (
                may_change(held)
                or any(_is_a_keeper(made) for made in file.classes_of(name) if made not in file.classes_said(name))
            ):
                yield Changing(f"{file.module}.{name.id}", name.lineno, "is shared by every caller")


def _named_in(step: ast.stmt) -> Iterator[ast.Name]:
    match step:
        case ast.Assign(targets=targets):
            yield from (node for target in targets for node in ast.walk(target) if isinstance(node, ast.Name))
        case ast.AnnAssign(target=ast.Name() as name, value=ast.expr()):
            yield name
        case _:
            pass


def _kept_by_its_answers(file: TypedFile) -> Iterator[Changing]:
    for function in functions_of(file):
        marks = [] if isinstance(function, ast.Lambda) else [ast.unparse(mark) for mark in function.decorator_list]
        signature = file.signature(function) if any("cache" in mark for mark in marks) else None
        for held in () if signature is None else (signature.ret_type, *signature.arg_types):
            if may_change(held) or _asks_what_changes(held):
                place = f"{file.module}.{name_of(function)}"
                yield Changing(place, function.lineno, "keeps its first answer for good, whatever changes")


def _asks_what_changes(held: Type) -> bool:
    return any(
        isinstance(one, CallableType) or (isinstance(one, Instance) and _is_a_keeper(one.type))
        for one in everything_in(held, into_functions=False)
    )


def _is_a_keeper(made: TypeInfo) -> bool:
    return made.fullname.startswith("voicewell.") and not (is_a_record(made) or made.is_newtype or made.is_enum)


def _is_deployed(file: TypedFile) -> bool:
    return not stands_in(file.path) and is_deployed(file.path)


def kept_as_first_read(classes: Classes) -> Iterator[Breach]:
    reads = that_ask(classes, frozenset({READS_A_TABLE}))
    for file in filter(_is_deployed, classes.files):
        for kept, value in _kept_when_made(file):
            for asked in (each for each in ast.walk(value) if isinstance(each, ast.expr)):
                if not asked_by(file, asked).isdisjoint(reads) or _is_worked_out(file, asked):
                    says = f"{ast.unparse(kept)} keeps what {ast.unparse(asked)} said once, and is wrong once that changes. Ask each time"
                    yield Breach("changes", file.path, kept.lineno, file.module, says)


def _is_worked_out(file: TypedFile, asked: ast.expr) -> bool:
    return (
        isinstance(asked, ast.Attribute)
        and ast.unparse(asked.value) == "self"
        and any(
            isinstance(kept.node, Decorator)
            for made in file.classes_of(asked.value)
            if (kept := made.names.get(asked.attr))
        )
    )


def _kept_when_made(file: TypedFile) -> Iterator[tuple[ast.expr, ast.expr]]:
    for made in (each for each in file.nodes if isinstance(each, ast.FunctionDef) and each.name == "__init__"):
        for node in ast.walk(made):
            match node:
                case (
                    ast.Assign(targets=[ast.Attribute() as kept], value=value)
                    | ast.AnnAssign(target=ast.Attribute() as kept, value=ast.expr() as value)
                ):
                    yield kept, value
                case _:
                    pass
