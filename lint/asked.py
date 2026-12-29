import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property

from lint.breach import Breach
from lint.machines import machines_in
from lint.origins import given_to
from lint.typed import Function, TypedFile, is_text, values_given
from lint.unions import Classes

_WRITES_DOWN = "voicewell.shared.wire.written"


@dataclass(frozen=True, eq=False)
class Job:
    file: TypedFile
    function: Function
    classes: Classes

    @cached_property
    def homes(self) -> Mapping[str, str]:
        return {state: machine.home for machine in machines_in(self.classes) for state in machine.states}

    @cached_property
    def called(self) -> Mapping[str, str]:
        return {machine.home: machine.called for machine in machines_in(self.classes)}

    def home_of(self, node: ast.expr) -> str | None:
        held = self.file.type_of(node)
        states = [] if held is None else sorted(self.classes.one_of(held) & self.homes.keys())
        return self.homes[states[0]] if states else None

    def asks(self, node: ast.expr) -> str | None:
        if not isinstance(node, ast.Call) or self.file.classes_said(node.func):
            return None
        home, _, _ = self.file.asked(node.func).rpartition(".")
        return home if home in self.homes.values() and self.home_of(node) == home else None

    @cached_property
    def first_ask(self) -> ast.Call | None:
        asks = [node for node in ast.walk(self.function) if isinstance(node, ast.Call) and self.asks(node) is not None]
        told = [
            ask for ask in asks if ask.args and not any(is_text(self.file.type_of(each)) for each in values_given(ask))
        ]
        return min(told, key=lambda ask: ask.lineno, default=None)

    def set_to(self, name: str) -> Sequence[ast.expr]:
        return [value for node in ast.walk(self.function) for value in given_to(name, node)]

    def was_given(self, value: ast.expr) -> bool:
        match value:
            case ast.Call(func=writes, args=[given], keywords=[]) if self.file.asked(writes) == _WRITES_DOWN:
                state = given
            case _:
                state = value
        while isinstance(state, ast.Attribute) and self.home_of(state) is None:
            state = state.value
        if not isinstance(state, ast.Name):
            return self.asks(state) is not None
        set_to = self.set_to(state.id)
        return bool(set_to) and all(self.asks(each) is not None for each in set_to)

    def breach(self, rule: str, line: int, *, says: str) -> Breach:
        return Breach(rule, self.file.path, line, f"{self.file.module}.{self.function.name}", says)


def job_around(classes: Classes, file: TypedFile, node: ast.AST) -> Job | None:
    around = (each for each in file.around(node) if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef))
    function = next(around, None)
    return None if function is None else Job(file, function, classes)
