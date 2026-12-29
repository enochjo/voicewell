import ast
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from lint.breach import Breach
from lint.machines import BEGINS, MOVES, Machine, machine_of, machines_in
from lint.moved_outside import Job, always_told, job_around
from lint.rules import stands_in
from lint.sql_words import (
    column_added_in,
    columns_changed_in,
    columns_filled,
    table_taken_from,
    table_written_in,
    tables_made,
)
from lint.statements import Statement, statements_in
from lint.typed import TypedFile, is_text, values_given
from lint.unions import Classes
from lint.what_is_saved import SAVED, HoldsAState, IsAState, MayChange, NeverChanges, OnlyAddedTo, Saved

_MAKES = re.compile(r"\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s*\((.*)\)\s*$", re.IGNORECASE | re.DOTALL)
_SAVES_ONE_COLUMN = re.compile(r"UPDATE \w+ SET (\w+) = \? WHERE (\w+) = \?")
_REPLACES = re.compile(r"\bREPLACE\s+INTO\b|\bOR\s+REPLACE\b", re.IGNORECASE)
_WHOLE_COLUMN = re.compile(r"(\w+) (?:TEXT|INTEGER)\b")
_KEY = re.compile(r"(\w+) \w+ PRIMARY KEY")
_STATE_AND_KEY = 2
_QUOTED_WORD = re.compile(r"'(\w+)'")
_ADDS_A_ROW = r"^INSERT INTO \w+ \([^)]*\) VALUES"
_GIVES_ONE_COLUMN = r"^SELECT {} FROM\b"
_ADD_IT = (
    "If it says how something stands, or how far it has got, put it in that thing's state, where its machine moves it. Only a "
    "fact of its own goes in lint/what_is_saved.py, with what one row is"
)


def saved_otherwise(classes: Classes, statements: Sequence[Statement], tables: Mapping[str, Saved]) -> Iterator[Breach]:
    shipped = [each for each in statements if _is_shipped(each.file)]
    yield from _made_otherwise(shipped, tables)
    columns = tables_made([each.sql for each in shipped]).columns
    for statement in shipped:
        for table in sorted(tables.keys() & set(re.findall(r"\w+", statement.sql))):
            yield from _Touches(classes, statement, table, tables[table]).breaches(columns)
    for table, saved in tables.items():
        if isinstance(saved.moves, HoldsAState):
            for file in filter(_is_shipped, classes.files):
                yield from _read_as_text(classes, file, table, held=saved.moves)


def _is_shipped(file: TypedFile) -> bool:
    return file.path.parts[0] == "src" and not stands_in(file.path)


def _made_otherwise(statements: Sequence[Statement], tables: Mapping[str, Saved]) -> Iterator[Breach]:
    added = [(table, column) for each in statements for table, column in column_added_in(each.sql)]
    made = {found[1]: (statement, found[2]) for statement in statements if (found := _MAKES.match(statement.sql))}
    for table, (statement, columns) in made.items():
        whole = ", ".join([columns, *(column for at, column in added if at == table)])
        if table not in tables:
            says = f"{table} is a table of its own, and nothing says what one row of it is. {_ADD_IT}"
            yield _breach(statement, table, says=says)
        elif _plain(whole) != _plain(tables[table].columns):
            says = f"{table} holds {tables[table].row_is}, and its columns aren't those that say so. {_ADD_IT}"
            yield _breach(statement, table, says=says)


def tables_no_longer_made(files: Sequence[TypedFile]) -> Iterator[Breach]:
    statements = [each for each in statements_in(files) if isinstance(each, Statement) and _is_shipped(each.file)]
    made = {found[1] for each in statements if (found := _MAKES.match(each.sql))}
    here = next(filter(_is_shipped, files))
    for table in SAVED.keys() - made:
        yield Breach("saved", here.path, 1, table, f"{table} is made no more. Take it out of lint/what_is_saved.py")


def _plain(columns: str) -> str:
    return " ".join(columns.split())


@dataclass(frozen=True, eq=False)
class _Touches:
    classes: Classes
    statement: Statement
    table: str
    saved: Saved

    def breaches(self, columns: Mapping[str, Sequence[str]]) -> Iterator[Breach]:
        match self.saved.moves:
            case NeverChanges():
                yield from self._changed(allowed=())
            case OnlyAddedTo(kinds):
                yield from self._changed(allowed=())
                yield from self._of_another_kind(kinds)
            case MayChange(allowed):
                yield from self._changed(allowed=allowed)
            case IsAState(home):
                yield from self._changed(allowed=())
                yield from self._taken_out(home, last="")
            case HoldsAState(column, home, also_asked):
                yield from self._changed(allowed=(column,))
                yield from self._asked(column, home=home, also_asked=also_asked)
                yield from self._kept(column, home=home, columns=columns)

    def _changed(self, *, allowed: Sequence[str]) -> Iterator[Breach]:
        if table_written_in(self.statement.sql) != self.table or _MAKES.match(self.statement.sql):
            return
        replaced = _WHOLE_COLUMN.findall(self.saved.columns) if _REPLACES.search(self.statement.sql) else []
        for column in (*columns_changed_in(self.statement.sql), *replaced):
            if column not in allowed:
                says = f"This changes {column} of {self.table}, whose row is {self.saved.row_is}. {_ADD_IT}"
                yield _breach(self.statement, self.table, says=says)

    def _of_another_kind(self, kinds: Sequence[str]) -> Iterator[Breach]:
        inside = self.statement.file.nodes
        written = [value for node in inside if isinstance(node, ast.Dict) for value in _kinds_in(node)]
        for kind in sorted({*written, *_QUOTED_WORD.findall(self.statement.sql)} - {*kinds}):
            says = f"{kind} is no kind of {self.table}, whose row is {self.saved.row_is}. {_ADD_IT}"
            yield _breach(self.statement, self.table, says=says)

    def _asked(self, column: str, *, home: str, also_asked: Sequence[str]) -> Iterator[Breach]:
        machine = self._machine(home)
        sql = _plain(self.statement.sql)
        if machine is None or _MAKES.match(sql):
            return
        saved_alone = _SAVES_ONE_COLUMN.fullmatch(sql)
        key = _KEY.search(self.saved.columns)
        if saved_alone is not None and key is not None and saved_alone.groups() == (column, key[1]):
            return
        not_over = rf"\b{column} ->> 'kind' !?= '{machine.last_kind}'"
        for form in (*map(re.escape, also_asked), not_over, _ADDS_A_ROW, _GIVES_ONE_COLUMN.format(re.escape(column))):
            sql = re.sub(form, "", sql)
        if re.search(rf"\b{column}\b", sql):
            says = (
                f"This asks SQL about the {machine.called} in {column}, where no type names each kind. Ask only for the rows that aren't "
                f"{machine.last_kind}, as {column} ->> 'kind' != '{machine.last_kind}', read each through {home}, and match on it"
            )
            yield _breach(self.statement, self.table, says=says)

    def _kept(self, column: str, *, home: str, columns: Mapping[str, Sequence[str]]) -> Iterator[Breach]:
        machine, job = self._machine(home), job_around(self.classes, self.statement.file, self.statement.call)
        if machine is None or job is None:
            return
        filled = columns_filled(self.statement.sql, columns)
        writes = table_written_in(self.statement.sql) == self.table
        is_filled = any(held is not None and (held.table, held.name) == (self.table, column) for held in filled)
        if writes and not is_filled and not table_taken_from(self.statement.sql):
            says = f"This writes a row of {self.table} without a {machine.called} that {home} gave. Hand in written() of one"
            yield _breach(self.statement, self.table, says=says)
        for held, value in zip(filled, self.statement.values, strict=False) if writes else ():
            if held is not None and (held.table, held.name) == (self.table, column):
                if not job.was_given(value, machine):
                    says = f"{ast.unparse(value)} may not be what {home} gave. Save written() of that, as it is"
                    yield _breach(self.statement, self.table, says=says)
                yield from always_told(job, self.statement.call, machine)
                yield from self._of_another_row(job, machine)
        yield from self._taken_out(home, last=f"{column} ->> 'kind' = '{machine.last_kind}'")

    def _of_another_row(self, job: Job, machine: Machine) -> Iterator[Breach]:
        told, values = job.told_to(machine), self.statement.values
        if not told or table_written_in(self.statement.sql) != self.table or len(values) != _STATE_AND_KEY:
            return
        before = told[0].args[0]
        sources = [before, *(job.set_to(before.id) if isinstance(before, ast.Name) else [])]
        which = {ast.unparse(each) for source in sources for each in ast.walk(source) if isinstance(each, ast.expr)}
        if ast.unparse(values[-1]) not in which:
            says = f"This saves under {ast.unparse(values[-1])} what became of another {machine.called}. Save it where the one that was told of is"
            yield _breach(self.statement, self.table, says=says)

    def _taken_out(self, home: str, *, last: str) -> Iterator[Breach]:
        machine, job = self._machine(home), job_around(self.classes, self.statement.file, self.statement.call)
        if table_taken_from(self.statement.sql) != self.table or machine is None:
            return
        if last and last in _plain(self.statement.sql) and " OR " not in self.statement.sql.upper():
            return
        if job is None or not _is_told_here(job, machine, self.statement):
            says = f"This takes a {machine.called} away, and {home} was never told why. Tell its after, and take it out only if that gives None"
            yield _breach(self.statement, self.table, says=says)

    def _machine(self, home: str) -> Machine | None:
        return next((machine for machine in machines_in(self.classes) if machine.home == home), None)


def _kinds_in(row: ast.Dict) -> Iterator[str]:
    for key, value in zip(row.keys, row.values, strict=True):
        match key, value:
            case ast.Constant(value="kind"), ast.Constant(value=str(kind)):
                yield kind
            case _:
                pass


def _is_told_here(job: Job, machine: Machine, statement: Statement) -> bool:
    for outer in job.file.around(statement.call):
        match outer:
            case ast.If(test=ast.Compare(left=given, ops=[ast.Is()], comparators=[ast.Constant(value=None)])):
                return job.was_given(given, machine)
            case _:
                pass
    return False


def _read_as_text(classes: Classes, file: TypedFile, table: str, *, held: HoldsAState) -> Iterator[Breach]:
    machine = next((each for each in machines_in(classes) if each.home == held.home), None)
    if machine is None or machine.is_home_of(file.module):
        return
    for node in file.nodes:
        if isinstance(node, ast.Attribute) and node.attr == held.column and is_text(file.type_of(node)):
            outer = file.holders.get(node)
            asked = file.asked(outer.func).rpartition(".")[0] if isinstance(outer, ast.Call) else ""
            if not machine.is_home_of(asked):
                says = (
                    f"This reads the {machine.called} of {table} as text, where no type names each kind. Hand it straight to what reads "
                    f"it in {held.home}, and match on what that gives"
                )
                yield Breach("saved", file.path, node.lineno, f"{file.module}: {table}", says)
        if isinstance(node, ast.Call) and _reads_one_from_other_text(
            classes, file, node, machine=machine, column=held.column
        ):
            says = f"This reads a {machine.called} from text that isn't what its row holds. Hand over {held.column} as it was read"
            yield Breach("saved", file.path, node.lineno, f"{file.module}: {table}", says)


def _reads_one_from_other_text(
    classes: Classes, file: TypedFile, call: ast.Call, *, machine: Machine, column: str
) -> bool:
    home, _, name = file.asked(call.func).rpartition(".")
    gives_one = machine_of(classes, file.type_of(call)) is machine and machine.is_home_of(home)
    text = [each for each in values_given(call) if is_text(file.type_of(each))]
    as_read = all(isinstance(each, ast.Attribute) and each.attr == column for each in text)
    return gives_one and name not in {MOVES, BEGINS} and bool(text) and not as_read


def _breach(statement: Statement, table: str, *, says: str) -> Breach:
    return Breach("saved", statement.file.path, statement.line, table, says)
