import ast
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import cached_property

from mypy.types import CallableType, Type

from lint.breach import Breach
from lint.rules import stands_in
from lint.typed import TypedFile
from lint.unions import Classes, Union, answer_of, fields_of, functions_in, is_a_record
from lint.waiting import changing

COPIES = frozenset({"dataclasses.replace", "copy.replace", "copy.copy", "copy.deepcopy"})


@dataclass(frozen=True)
class Machine:
    name: str
    home: str
    states: frozenset[str]

    @property
    def called(self) -> str:
        return self.name.rpartition(".")[2] or listed(self.states)


@dataclass(frozen=True, eq=False)
class Seen:
    file: TypedFile
    machine: Machine
    classes: Classes

    def is_one(self, held: Type | None) -> frozenset[str]:
        return frozenset() if held is None else self.classes.one_of(held) & self.machine.states

    def holds(self, held: Type | None) -> frozenset[str]:
        return frozenset() if held is None else self.classes.held_in(held) & self.machine.states

    @cached_property
    def _unions(self) -> AbstractSet[str]:
        return {union.name for union in self.classes.named_unions if union.members & self.machine.states}

    def carries(self, name: str, met: frozenset[str]) -> bool:
        made = self.classes.ours.get(name)
        if made is None or name in met or not is_a_record(made):
            return False
        held = {each for kept in fields_of(made).values() for each in self.classes.held_in(kept)}
        return bool(held & self.machine.states) or any(self.carries(each, met | {name}) for each in held)

    def is_named_by(self, node: ast.expr) -> bool:
        said = {made.fullname for made in self.file.classes_said(node)}
        return bool(said & self.machine.states) or self.file.full_name(node) in self._unions

    def given_to(self, call: ast.Call) -> frozenset[str]:
        values = [*call.args, *(named.value for named in call.keywords)]
        return frozenset(state for value in values for state in self.holds(self.file.type_of(value)))

    def is_moved_by(self, function: CallableType) -> bool:
        return any(
            self.holds(answer_of(one)) and any(self.holds(held) for held in one.arg_types)
            for one in functions_in(function)
        )

    def breach(self, line: int, says: str) -> Breach:
        return Breach("machines", self.file.path, line, self.machine.called, says)


def machines_in(classes: Classes) -> list[Machine]:
    unions = classes.every_union
    found: list[Machine] = []
    for states in dict.fromkeys(_moved_together(classes, unions)):
        covering = [union for union in unions if states <= union.members]
        named = [union for union in covering if union.name]
        union = min(named or covering, key=lambda union: (not classes.are_all_in(union), len(union.members)))
        machine = Machine(union.name, union.home, union.members)
        same = next((one for one in found if one.home == machine.home and one.states & machine.states), None)
        if same is not None:
            found.remove(same)
            larger = max(same, machine, key=lambda one: (len(one.states), one.name))
            machine = Machine(larger.name, larger.home, same.states | machine.states)
        found.append(machine)
    return found


def _moved_together(classes: Classes, unions: Sequence[Union]) -> Iterator[frozenset[str]]:
    for file in classes.files:
        for signature in file.signatures.values():
            takes = frozenset[str]().union(*map(classes.one_of, signature.arg_types))
            gives = classes.one_of(answer_of(signature)) if takes else takes
            for union in unions if gives else ():
                together = (takes | gives) & union.members
                if takes & union.members and gives & union.members and len(together) > 1:
                    yield together
        if not stands_in(file.path):
            yield from _kept_and_changed(file, classes, unions)


def _kept_and_changed(file: TypedFile, classes: Classes, unions: Sequence[Union]) -> Iterator[frozenset[str]]:
    for keeper in (node for node in file.nodes if isinstance(node, ast.ClassDef)):
        held = fields_of(file.classes[keeper.lineno])
        for fact in changing(keeper).keys() & held.keys():
            for states in {classes.held_in(held[fact]) & union.members for union in unions}:
                declared_here = all(classes.ours[state].module_name == file.module for state in states)
                if len(states) > 1 and (declared_here or _makes_in_place(file, keeper, fact) & states):
                    yield states


def _makes_in_place(file: TypedFile, keeper: ast.ClassDef, fact: str) -> frozenset[str]:
    return frozenset(
        made.fullname
        for node in ast.walk(keeper)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
        if fact
        in {part.attr for target in node.targets for part in ast.walk(target) if isinstance(part, ast.Attribute)}
        for made in file.classes_said(node.value.func)
    )


def listed(states: AbstractSet[str]) -> str:
    return " and ".join(sorted(state.rpartition(".")[2] for state in states))
