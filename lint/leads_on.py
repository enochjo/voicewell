import ast
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from mypy.types import CallableType, TypeVarType

from lint.breach import Breach
from lint.machines import BEGINS, MOVES, Machine, machines_in
from lint.typed import FUNCTIONS, Function, TypedFile, functions_of, is_any, is_text
from lint.unions import Classes, answer_of
from lint.what_is_saved import Saved, homes_saved

_READS = "voicewell.shared.wire.read_any_version"


def states_led_elsewhere(classes: Classes, tables: Mapping[str, Saved]) -> Iterator[Breach]:
    saved = homes_saved(tables)
    for machine in machines_in(classes):
        for file in classes.files if machine.states else ():
            for function in functions_of(file) if machine.is_home_of(file.module) else ():
                signature = file.signature(function)
                if signature is None or isinstance(function, ast.Lambda) or function.name == MOVES:
                    continue
                move = _Move(classes, machine, file, function, signature)
                yield from _begun_otherwise(move)
                if move.takes and move.gives and not move.only_tells_it_from_others:
                    yield from move.breaches(is_saved=machine.home in saved)


@dataclass(frozen=True, eq=False)
class _Move:
    classes: Classes
    machine: Machine
    file: TypedFile
    function: Function
    signature: CallableType

    @property
    def takes(self) -> frozenset[str]:
        return frozenset[str]().union(*map(self.classes.one_of, self.signature.arg_types)) & self.machine.states

    @property
    def gives(self) -> frozenset[str]:
        return self.classes.one_of(answer_of(self.signature)) & self.machine.states

    @property
    def only_tells_it_from_others(self) -> bool:
        makes_one = any(isinstance(node.value, ast.Call) for node in _own_returns(self.function))
        return self.gives <= self.machine.never_move and not makes_one

    def breaches(self, *, is_saved: bool) -> Iterator[Breach]:
        keeps_its_kind = any(isinstance(held, TypeVarType) for held in self.signature.arg_types)
        if len(self.takes) > 1 and not keeps_its_kind:
            says = f"{self.function.name} leads on from any of {self._listed(self.takes)}, so it doesn't say where each can go. Write one for each"
            yield self._breach(says)
            return
        never = self.gives - self._given() - (self.takes if keeps_its_kind else frozenset())
        if never:
            says = f"{self.function.name} says it can lead to {self._listed(never)}, and it never does. Name only what can follow"
            yield self._breach(says)
        order = self.machine.in_order
        back = frozenset(to for to in self.gives - self.takes if order.index(to) < min(map(order.index, self.takes)))
        if is_saved and back:
            says = (
                f"{self._listed(back)} comes before {self._listed(self.takes)}, and what is saved only moves on. Lead to what comes "
                f"later, or name a new {self.machine.called}"
            )
            yield self._breach(says)

    def _given(self) -> frozenset[str]:
        held = [self.file.type_of(node.value) for node in _own_returns(self.function) if node.value is not None]
        return frozenset(
            kind for each in held if each is not None and not is_any(each) for kind in self.classes.one_of(each)
        )

    def _listed(self, kinds: frozenset[str]) -> str:
        return " and ".join(sorted(kind.rpartition(".")[2] for kind in kinds))

    def _breach(self, says: str) -> Breach:
        return self.machine.breach("machines", self.file, self.function.lineno, says=says)


def _begun_otherwise(move: _Move) -> Iterator[Breach]:
    is_a_helper = move.function.name.startswith("_") or move.function.name == BEGINS
    reads = any(is_text(held) for held in move.signature.arg_types) and move.gives == move.machine.states
    if move.gives and not (move.takes or is_a_helper or reads):
        says = f"{move.function.name} makes a {move.machine.called} out of nothing, as if that were how one begins. Lead to it from what comes before"
        yield move.machine.breach("machines", move.file, move.function.lineno, says=says)
    for node in ast.walk(move.function):
        if (
            isinstance(node, ast.Call)
            and move.file.asked(node.func) == _READS
            and not isinstance(node.args[0], ast.Name)
        ):
            says = f"{ast.unparse(node.args[0])} isn't what was saved. Read the text as it is, and let each old kind keep a record that leads on"
            yield move.machine.breach("machines", move.file, node.lineno, says=says)


def _own_returns(within: ast.AST) -> Iterator[ast.Return]:
    for inner in ast.iter_child_nodes(within):
        if isinstance(inner, ast.Return):
            yield inner
        elif not isinstance(inner, FUNCTIONS):
            yield from _own_returns(inner)
