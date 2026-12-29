import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from mypy.types import Instance, LiteralType, NoneType, Type

from lint.breach import Breach
from lint.machines import Machine, machines_in
from lint.origins import given_to
from lint.rules import stands_in
from lint.typed import FUNCTIONS, TypedFile, is_a_constant, is_yes_or_no, values_in
from lint.unions import Classes, fields_of

_OURS = ("voicewell.",)


def states_inside_a_state(classes: Classes) -> Iterator[Breach]:
    for machine in machines_in(classes):
        for state in sorted(machine.states):
            yield from _several_in_one(classes, machine, state)
        for held in sorted(_held_in(classes, machine)):
            yield from _said_in_words(classes, machine, held)
        for file in classes.files:
            if not stands_in(file.path):
                yield from _Asked(classes, machine, file).breaches()


def _several_in_one(classes: Classes, machine: Machine, state: str) -> Iterator[Breach]:
    made, path = classes.ours[state], next(file.path for file in classes.files if file.module == machine.home)
    held = fields_of(made)
    yield from _said_in_words(classes, machine, state)
    unsure = [name for name, kind in held.items() if not _is_one_of_some_words(kind) and _may_be_one_of_two(kind)]
    if len(unsure) > 1:
        says = (
            f"{' and '.join(unsure)} of {made.name} may each be there or not, so {made.name} is several states in one. Make "
            f"each a record of {machine.called} that holds only what it has"
        )
        yield Breach("states", path, classes.line_of[state], f"{state}: {', '.join(unsure)}", says)


def _held_in(classes: Classes, machine: Machine) -> set[str]:
    found, to_read = set[str](), sorted(machine.states)
    while to_read:
        for kind in fields_of(classes.ours[to_read.pop()]).values():
            new = {each for each in classes.held_in(kind) if classes.ours[each].module_name == machine.home} - found
            found |= new
            to_read += sorted(new)
    return found - machine.states


def _said_in_words(classes: Classes, machine: Machine, name: str) -> Iterator[Breach]:
    made, path = classes.ours[name], next(file.path for file in classes.files if file.module == machine.home)
    words = [field for field, kind in fields_of(made).items() if _is_one_of_some_words(kind)]
    if words:
        says = (
            f"{' and '.join(words)} of {made.name} is a state of its own, kept as a word that any code can swap. Make each word a "
            f"record of {machine.called}, so that its moves are written down"
        )
        yield Breach("states", path, classes.line_of[name], f"{name}: {', '.join(words)}", says)


def _is_one_of_some_words(kind: Type) -> bool:
    words = [value for value in values_in(kind) if isinstance(value, LiteralType) and not isinstance(value.value, bool)]
    return len(words) > 1 or any(isinstance(value, Instance) and value.type.is_enum for value in values_in(kind))


def _may_be_one_of_two(kind: Type) -> bool:
    return is_yes_or_no(kind) or any(isinstance(value, NoneType) for value in values_in(kind))


@dataclass(frozen=True)
class _Field:
    name: str
    kind: Type


class _Asked:
    def __init__(self, classes: Classes, machine: Machine, file: TypedFile) -> None:
        self._classes = classes
        self._machine = machine
        self._file = file

    def breaches(self) -> Iterator[Breach]:
        for node in self._file.nodes:
            yield from self._tested_bare(node)
            if isinstance(node, ast.MatchClass) and self._machine.states & {
                made.fullname for made in self._file.classes_said(node.cls)
            }:
                yield from self._told_apart_in_a_pattern(node)
            if isinstance(node, ast.Compare):
                yield from self._held_against_a_constant(node)
            if isinstance(node, ast.Call):
                yield from self._handed_on_as_a_flag(node)

    def _tested_bare(self, node: ast.AST) -> Iterator[Breach]:
        for test in _tests_in(node):
            field = self._field_of_a_state(_what_is_asked_for(test))
            tells = _may_be_one_of_two if self._file.module == self._machine.home else is_yes_or_no
            if field is not None and tells(field.kind):
                says = (
                    f"What follows turns on whether {field.name} is there, so there are two states here. Make each a record of "
                    f"{self._machine.called}"
                )
                yield self._breach(test, says)

    def _told_apart_in_a_pattern(self, node: ast.MatchClass) -> Iterator[Breach]:
        for field, held in zip(node.kwd_attrs, node.kwd_patterns, strict=True):
            if isinstance(held, ast.MatchSingleton | ast.MatchValue):
                says = (
                    f"This tells one {self._machine.called} from another by its {field}. Make each a record, and match on "
                    "which it is"
                )
                yield self._breach(node.cls, says)

    def _held_against_a_constant(self, node: ast.Compare) -> Iterator[Breach]:
        sides = [node.left, *node.comparators]
        known = [side for side in sides if _is_settled(side)]
        for side in sides if known else ():
            if self._field_of_a_state(side) is not None:
                says = (
                    f"{ast.unparse(node)} tells one {self._machine.called} from another by what is written in it. Make each a "
                    "record, and match on which it is"
                )
                yield self._breach(node, says)

    def _handed_on_as_a_flag(self, call: ast.Call) -> Iterator[Breach]:
        if self._goes_to_a_machine_or_out(call.func):
            return
        for value in (*call.args, *(each.value for each in call.keywords)):
            if _is_a_plain_value(self._file.type_of(value)) and any(map(self._is_told_by_kind, ast.walk(value))):
                says = (
                    f"This hands on {ast.unparse(value)}, a yes or no in place of a {self._machine.called}, so what is added later "
                    "is told as one of the two. Match on it, and hand on what each comes to"
                )
                yield self._breach(value, says)

    def _goes_to_a_machine_or_out(self, asked: ast.expr) -> bool:
        made = [each.module_name for each in self._file.classes_said(asked)]
        home = made[0] if made else self._file.asked(asked).rpartition(".")[0]
        return home == self._machine.home or not home.startswith(_OURS)

    def _is_told_by_kind(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and any(map(self._is_one, node.args))

    def _is_one(self, node: ast.expr) -> bool:
        held = self._file.type_of(node)
        return held is not None and bool(self._classes.one_of(held) & self._machine.states)

    def _field_of_a_state(self, node: ast.expr | None) -> _Field | None:
        match node:
            case ast.Attribute(value=owner, attr=name) if self._is_one(owner):
                kinds = [fields_of(self._classes.ours[each]).get(name) for each in self._states_of(owner)]
                kind = next((each for each in kinds if each is not None), None)
                return None if kind is None else _Field(name, kind)
            case ast.Name(id=name):
                set_to = (self._field_of_a_state(value) for value in self._set_to(node, name))
                return next((found for found in (*set_to, *self._caught_as(node, name)) if found is not None), None)
            case _:
                return None

    def _caught_as(self, used: ast.expr, name: str) -> Iterator[_Field]:
        cases = [each for each in self._file.around(used) if isinstance(each, ast.match_case)]
        patterns = [each for case in cases for each in ast.walk(case.pattern) if isinstance(each, ast.MatchClass)]
        for pattern in patterns:
            for state in {made.fullname for made in self._file.classes_said(pattern.cls)} & self._machine.states:
                fields = fields_of(self._classes.ours[state])
                named = zip(pattern.kwd_attrs, pattern.kwd_patterns, strict=True)
                caught = [*zip(fields, pattern.patterns, strict=False), *named]
                yield from (
                    _Field(field, fields[field])
                    for field, held in caught
                    if name in {each.name for each in ast.walk(held) if isinstance(each, ast.MatchAs)}
                )

    def _states_of(self, owner: ast.expr) -> Sequence[str]:
        held = self._file.type_of(owner)
        return [] if held is None else sorted(self._classes.one_of(held) & self._machine.states)

    def _set_to(self, used: ast.expr, name: str) -> Sequence[ast.expr]:
        within = next((each for each in self._file.around(used) if isinstance(each, FUNCTIONS)), None)
        found = [] if within is None else [value for node in ast.walk(within) for value in given_to(name, node)]
        return [value for value in found if isinstance(value, ast.Attribute)]

    def _breach(self, node: ast.expr, says: str) -> Breach:
        return Breach("states", self._file.path, node.lineno, f"{self._file.module}: {ast.unparse(node)}", says)


def _is_a_plain_value(held: Type | None) -> bool:
    return is_yes_or_no(held) or (
        isinstance(held, Instance) and held.type.fullname in {"builtins.int", "builtins.float"}
    )


def _tests_in(node: ast.AST) -> Iterator[ast.expr]:
    match node:
        case ast.If(test=test) | ast.IfExp(test=test) | ast.While(test=test) | ast.match_case(guard=ast.expr() as test):
            yield test
        case ast.BoolOp(values=values):
            for test in values:
                asked = _what_is_asked_for(test)
                others = " ".join(ast.unparse(other) for other in values if other is not test)
                if asked is not None and ast.unparse(asked) not in others:
                    yield test
        case _:
            pass


def _what_is_asked_for(test: ast.expr) -> ast.expr | None:
    match test:
        case ast.UnaryOp(op=ast.Not(), operand=inner):
            return _what_is_asked_for(inner)
        case ast.Compare(left=held, ops=[ast.Is() | ast.IsNot()], comparators=[ast.Constant(value=None)]):
            return held
        case ast.Name() | ast.Attribute():
            return test
        case _:
            return None


def _is_settled(side: ast.expr) -> bool:
    match side:
        case ast.Constant(value=value):
            return value is not None
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return is_a_constant(name)
        case ast.Tuple(elts=held) | ast.Set(elts=held) | ast.List(elts=held):
            return bool(held) and all(map(_is_settled, held))
        case _:
            return False
