import ast
import re
import sqlite3
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from lint.breach import Breach
from lint.sql_words import altered_in, renamed_to, worked_out_in
from lint.statements import Statement, table_breach
from lint.typed import TypedFile

_QUOTED = re.compile(r"'(?:[^']|'')*'")
_NAMED_VALUE = re.compile(r":(\w+)")
_REPLACES = re.compile(r"\bREPLACE\s+INTO\b|\bOR\s+REPLACE\b", re.IGNORECASE)
_MAKES_A_TABLE = re.compile(r"\s*CREATE\s+TABLE\b", re.IGNORECASE)
_ON_ITS_OWN = re.compile(r"\s*(?:BEGIN|PRAGMA)\b", re.IGNORECASE)
_ACTS_UNSEEN = frozenset(
    {
        *(sqlite3.SQLITE_CREATE_TRIGGER, sqlite3.SQLITE_CREATE_TEMP_TRIGGER, sqlite3.SQLITE_ATTACH),
        *(sqlite3.SQLITE_CREATE_VIEW, sqlite3.SQLITE_CREATE_TEMP_VIEW, sqlite3.SQLITE_CREATE_VTABLE),
    }
)
_WRITES = frozenset({sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE})
_NAMES_A_TABLE = _WRITES | {sqlite3.SQLITE_READ, sqlite3.SQLITE_DELETE, sqlite3.SQLITE_ALTER_TABLE}


@dataclass(frozen=True)
class _Step:
    does: int
    table: str
    column: str


def sql_breaches(files: Sequence[TypedFile], statements: Sequence[Statement]) -> Iterator[Breach]:
    yield from _one_door(files)
    opens = {file.module for file in files if any(_opens_a_database(file, node) for node in file.nodes)}
    yield from _Tables(statements, opens).breaches()


def _opens_a_database(file: TypedFile, node: ast.AST) -> bool:
    said = file.full_name(node) if isinstance(node, ast.Name | ast.Attribute) else ""
    return said.removeprefix("_") in {"sqlite3.connect", "sqlite3.Connection"}


def _one_door(files: Sequence[TypedFile]) -> Iterator[Breach]:
    makers = [
        (file, node)
        for file in files
        if "test_" not in file.module
        for node in file.nodes
        if isinstance(node, ast.Call) and _opens_a_database(file, node.func)
    ]
    makers.sort(key=lambda maker: maker[0].path.parts[0] != "src")
    for file, node in makers:
        if file is not makers[0][0]:
            says = f"{makers[0][0].module} opens the database already. Ask it, so that every change waits its turn"
            yield table_breach(file, node.lineno, says)


class _Tables:
    def __init__(self, statements: Sequence[Statement], opens: AbstractSet[str]) -> None:
        self._statements = statements
        self._opens = opens
        self._made_in: dict[str, str] = {}
        self._made_by: dict[str, Statement] = {}
        self._set_at: dict[tuple[str, str], Statement] = {}
        self._added_at: dict[str, list[Statement]] = {}
        self._taken_from_at: dict[str, Statement] = {}
        self._steps: list[_Step] = []
        self._database = sqlite3.connect(":memory:", cached_statements=0)

    def breaches(self) -> Iterator[Breach]:
        making = [each for each in self._statements if _MAKES_A_TABLE.match(each.sql)]
        self._database.set_authorizer(self._meets)
        for statement in making:
            yield from self._make(statement)
        for statement in making:
            leads_to = {
                to for table, made in self._made_by.items() if made is statement for to in self._leads_to(table)
            }
            yield from self._from_elsewhere(statement, leads_to)
        for statement in self._statements:
            if statement not in making:
                yield from self._follow(statement)
        for table, added in self._added_at.items():
            if any(changed == table for changed, _ in self._set_at):
                for statement in added[1:]:
                    says = (
                        f"{added[0].file.path}:{added[0].line} adds to {table} too, and its rows change later, so this is a "
                        "second way to say how one stands. Add in one statement"
                    )
                    yield table_breach(statement.file, statement.line, says)

    def _make(self, statement: Statement) -> Iterator[Breach]:
        before = self._tables()
        yield from self._run(statement, re.sub(r"\bIF\s+NOT\s+EXISTS\b", "", statement.sql, flags=re.IGNORECASE))
        read = {step.table for step in self._steps if step.does == sqlite3.SQLITE_READ}
        for table in self._tables() - before:
            self._made_in[table], self._made_by[table] = statement.file.module, statement
            yield from self._says_only_yes_or_no(statement, table)
        yield from self._from_elsewhere(statement, {table for table in read if not table.startswith("sqlite_")})

    def _run(self, statement: Statement, sql: str) -> Iterator[Breach]:
        self._steps.clear()
        unquoted = _QUOTED.sub("", sql)
        named = dict.fromkeys(_NAMED_VALUE.findall(unquoted))
        try:
            self._database.execute(sql, named or [None] * unquoted.count("?")).fetchall()
        except (sqlite3.Error, sqlite3.Warning) as wrong:
            yield table_breach(statement.file, statement.line, f"SQLite doesn't take this: {wrong}")

    def _tables(self) -> set[str]:
        return {name for (name,) in self._database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}

    def _meets(self, does: int, one: str | None, *more: str | None) -> int:
        two, *_ = more
        if does in _NAMES_A_TABLE | _ACTS_UNSEEN:
            self._steps.append(_Step(does, one or "", two or ""))
        return sqlite3.SQLITE_OK

    def _follow(self, statement: Statement) -> Iterator[Breach]:
        file, line, sql = statement.file, statement.line, statement.sql
        if _ON_ITS_OWN.match(sql):
            if file.module not in self._opens:
                yield table_breach(
                    file, line, "Only the module that opens the database says how it works. Ask it there"
                )
            return
        yield from self._run(statement, f"EXPLAIN {sql}")
        steps = list(dict.fromkeys(self._steps))
        if any(step.does in _ACTS_UNSEEN for step in steps):
            yield table_breach(
                file, line, "This changes or shows tables where no statement says so. Say it in each statement"
            )
        yield from self._from_elsewhere(statement, {step.table for step in steps if step.does in _NAMES_A_TABLE})
        yield from self._set_twice(statement, steps)
        for worked_out in worked_out_in(sql):
            says = (
                f"This works out {worked_out} where no type or machine sees it. Work it out in Python, and hand in a ?"
            )
            yield table_breach(file, line, says)
        for alters in altered_in(sql):
            says = (
                f"{alters} changes what was saved as SQL reads or writes it. Read it as it is, and change it in Python"
            )
            yield table_breach(file, line, says)
        for column in renamed_to(sql, {column for table in self._tables() for column in self._columns(table)}):
            says = f"What this calls {column} isn't that column as it was saved. Read the column itself"
            yield table_breach(file, line, says)

    def _from_elsewhere(self, statement: Statement, tables: AbstractSet[str]) -> Iterator[Breach]:
        for table in sorted(tables):
            home = self._made_in.get(table)
            if home != statement.file.module:
                says = (
                    f"{home} makes the table {table}, and only it may name it" if home else f"No module makes {table}"
                )
                yield table_breach(statement.file, statement.line, f"{says}. Ask that module for what you need")

    def _set_twice(self, statement: Statement, steps: Sequence[_Step]) -> Iterator[Breach]:
        changed = [(step.table, step.column) for step in steps if step.does == sqlite3.SQLITE_UPDATE]
        added = {step.table for step in steps if step.does == sqlite3.SQLITE_INSERT}
        if _REPLACES.search(_QUOTED.sub("", statement.sql)):
            changed += [(table, column) for table in added for column in self._columns(table)]
        for table, column in dict.fromkeys(changed):
            first = self._set_at.setdefault((table, column), statement)
            if first is not statement:
                says = f"{first.file.path}:{first.line} sets {column} of {table} too. Set it in one statement, that all go through"
                yield table_breach(statement.file, statement.line, says)
        for table in {step.table for step in steps if step.does == sqlite3.SQLITE_DELETE}:
            first = self._taken_from_at.setdefault(table, statement)
            if first is not statement:
                says = f"{first.file.path}:{first.line} takes rows out of {table} too. Take them out in one statement, that all go through"
                yield table_breach(statement.file, statement.line, says)
        for table in added:
            self._added_at.setdefault(table, []).append(statement)

    def _columns(self, table: str) -> list[str]:
        return [name for (name,) in self._database.execute("SELECT name FROM pragma_table_info(?)", (table,))]

    def _leads_to(self, table: str) -> set[str]:
        return {to for (to,) in self._database.execute('SELECT "table" FROM pragma_foreign_key_list(?)', (table,))}

    def _keys(self, table: str) -> set[str]:
        keys = self._database.execute("SELECT name FROM pragma_table_info(?) WHERE pk > 0", (table,))
        return {name for (name,) in keys}

    def _says_only_yes_or_no(self, statement: Statement, table: str) -> Iterator[Breach]:
        columns = set(self._columns(table))
        is_another = any(columns == self._keys(other) for other in self._tables() - {table})
        if (columns == self._keys(table) and len(columns) == 1) or is_another:
            says = (
                f"A row of {table} only says yes of what another table or machine holds, so the two can disagree. Keep it "
                "in the state of that thing"
            )
            yield Breach("beside", statement.file.path, statement.line, table, says)
