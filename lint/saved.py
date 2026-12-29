import ast
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import cached_property

from lint.breach import Breach
from lint.catch_all import LEAVES
from lint.machines import machines_in
from lint.origins import given_to
from lint.rules import stands_in
from lint.sql_words import table_added_to, table_changed_in, table_taken_from, takes_only_its_key
from lint.statements import Statement
from lint.typed import Function, TypedFile, is_any, is_text, values_given
from lint.unions import Classes

_WRITES_DOWN = "voicewell.shared.wire.written"
_CHOOSES = (ast.IfExp, ast.BoolOp)
_ALTERS = (*_CHOOSES, ast.BinOp, ast.JoinedStr)
_SURELY_RUN = (ast.Assign, ast.AnnAssign, ast.Expr, ast.With, ast.withitem, ast.Return)


@dataclass(frozen=True, eq=False)
class _Job:
    file: TypedFile
    function: Function
    classes: Classes
    homes: Mapping[str, str]

    def home_of(self, node: ast.expr) -> str | None:
        held = self.file.type_of(node)
        states = [] if held is None else sorted(self.classes.one_of(held) & self.homes.keys())
        return self.homes[states[0]] if states else None

    def asks(self, node: ast.expr) -> str | None:
        if not isinstance(node, ast.Call):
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

    def is_only_about_states(self, test: ast.expr) -> bool:
        to_read = list[ast.AST]([test])
        while to_read:
            node = to_read.pop()
            if isinstance(node, ast.expr) and (self.home_of(node) is not None or self.file.classes_said(node)):
                continue
            if isinstance(node, ast.Name) and node.id != "isinstance":
                return False
            to_read.extend(ast.iter_child_nodes(node))
        return True

    def breach(self, line: int, says: str) -> Breach:
        return Breach("saved", self.file.path, line, f"{self.file.module}.{self.function.name}", says)


def states_saved_otherwise(classes: Classes, statements: Sequence[Statement]) -> Iterator[Breach]:
    homes = {state: machine.home for machine in machines_in(classes) for state in machine.states}
    jobs = [(job, each) for each in statements if (job := _job_of(each, classes, homes)) is not None]
    holds_a_state = dict[str, str]()
    for job, statement in jobs:
        saved = [(value, home) for value in statement.values if (home := _home_in(job, value)) is not None]
        table = table_added_to(statement.sql) or table_changed_in(statement.sql)
        if saved:
            yield from _saved_by_another_way(job, statement, saved)
        if saved and table is not None:
            holds_a_state[table] = saved[0][1]
    for job, statement in jobs:
        home = holds_a_state.get(table_taken_from(statement.sql) or "")
        if home is not None:
            yield from _taken_out(job, statement, home)
    for file in classes.files:
        if not stands_in(file.path):
            yield from _altered_as_it_is_read(file, classes, homes)


def _taken_out(job: _Job, statement: Statement, home: str) -> Iterator[Breach]:
    if job.first_ask is not None and job.asks(job.first_ask) == home:
        yield from _done_only_sometimes(job, statement, job.first_ask)
        return
    says = f"This takes out what holds a state, and {home} was never asked. Take it out where that says it goes"
    yield job.breach(statement.line, says)


def _job_of(statement: Statement, classes: Classes, homes: Mapping[str, str]) -> _Job | None:
    if statement.file.path.parts[0] != "src" or stands_in(statement.file.path):
        return None
    function = _function_around(statement.file, statement.call)
    return None if function is None else _Job(statement.file, function, classes, homes)


def _function_around(file: TypedFile, node: ast.AST) -> Function | None:
    functions = (each for each in file.around(node) if isinstance(each, ast.FunctionDef | ast.AsyncFunctionDef))
    return next(functions, None)


def _home_in(job: _Job, value: ast.expr) -> str | None:
    homes = (job.home_of(node) for node in ast.walk(value) if isinstance(node, ast.expr))
    return next((home for home in homes if home is not None), None)


def _saved_by_another_way(job: _Job, statement: Statement, saved: Sequence[tuple[ast.expr, str]]) -> Iterator[Breach]:
    for value, home in saved:
        if not _is_what_was_given(job, value):
            says = f"{ast.unparse(value)} may not be what {home} gave. Save that as it is, whatever it is"
            yield job.breach(value.lineno, says)
    if table_changed_in(statement.sql) and not takes_only_its_key(statement.sql):
        yield job.breach(statement.line, "This saves a state only for some rows. Ask for the row by its key alone")
    if job.first_ask is not None:
        yield from _done_only_sometimes(job, statement, job.first_ask)


def _is_what_was_given(job: _Job, value: ast.expr) -> bool:
    match value:
        case ast.Call(func=writes, args=[given], keywords=[]) if job.file.asked(writes) == _WRITES_DOWN:
            state = given
        case _:
            state = value
    while isinstance(state, ast.Attribute) and job.home_of(state) is None:
        state = state.value
    if not isinstance(state, ast.Name):
        return job.asks(state) is not None
    set_to = job.set_to(state.id)
    return bool(set_to) and all(job.asks(each) is not None for each in set_to)


def _done_only_sometimes(job: _Job, statement: Statement, ask: ast.Call) -> Iterator[Breach]:
    asked = f"{job.asks(ask)} is asked"
    leaves = [node for node in ast.walk(job.function) if isinstance(node, LEAVES)]
    up_to_the_job = [each for each in job.file.around(ask) if each in ast.walk(job.function)][:-1]
    if any(leave.lineno < ask.lineno for leave in leaves) or not all(isinstance(e, _SURELY_RUN) for e in up_to_the_job):
        yield job.breach(ask.lineno, f"{asked} only sometimes here, so what happened may be lost. Tell it every time")
    given = values_given(ask)
    names = {node.id for each in given for node in ast.walk(each) if isinstance(node, ast.Name)}
    is_changed = any(each.arg in names and job.set_to(each.arg) for each in job.function.args.args)
    if is_changed or any(isinstance(node, _CHOOSES) for each in given for node in ast.walk(each)):
        yield job.breach(ask.lineno, f"{asked} about something other than what happened. Hand that over as it is")
    between = [leave for leave in leaves if ask.lineno < leave.lineno < statement.line]
    for node in (statement.call, *between):
        for test in (each.test for each in job.file.around(node) if isinstance(each, ast.If)):
            if not job.is_only_about_states(test):
                says = f"{ast.unparse(test)} decides whether to save what was given. Let the state alone say it"
                yield job.breach(test.lineno, says)


def _altered_as_it_is_read(file: TypedFile, classes: Classes, homes: Mapping[str, str]) -> Iterator[Breach]:
    for node in file.nodes:
        function = _function_around(file, node) if isinstance(node, ast.Call) else None
        if function is None or not isinstance(node, ast.Call):
            continue
        job = _Job(file, function, classes, homes)
        home = job.asks(node)
        for given in values_given(node) if home not in {None, file.module} else ():
            if _may_be_text(file, given) and _is_altered(job, given, frozenset()):
                says = f"{ast.unparse(given)} isn't what was saved. Hand {home} the text as it was read"
                yield job.breach(given.lineno, says)


def _is_altered(job: _Job, given: ast.expr, met: AbstractSet[str]) -> bool:
    for node in ast.walk(given):
        if isinstance(node, _ALTERS) or (isinstance(node, ast.Call) and _may_be_text(job.file, node)):
            return True
    names = {node.id for node in ast.walk(given) if isinstance(node, ast.Name)} - met
    return any(_is_altered(job, each, met | names) for name in names for each in job.set_to(name))


def _may_be_text(file: TypedFile, node: ast.expr) -> bool:
    held = file.type_of(node)
    return is_text(held) or is_any(held)
