import ast
import re
import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from mypy.types import AnyType

from lint.breach import Breach
from lint.typed import Function, TypedFile, is_of_a_library

_RUNS_SQL = frozenset({"execute", "executemany", "executescript"})
_PAST_SQL = frozenset(
    {"backup", "blobopen", "create_function", "deserialize", "enable_load_extension", "executescript", "load_extension"}
)
_OF_SQLITE = ("sqlite3.Connection", "sqlite3.Cursor")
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
class _Statement:
    file: TypedFile
    line: int
    sql: str


@dataclass(frozen=True)
class _Step:
    does: int
    table: str
    column: str


def sql_breaches(files: Sequence[TypedFile]) -> Iterator[Breach]:
    shipped = [file for file in files if file.path.parts[0] == "src"]
    opens = {file.module for file in shipped if any(_opens_a_database(file, node) for node in file.nodes)}
    statements, takes = list[_Statement](), _that_take_sql(shipped)
    for file in shipped:
        for found in _Sql(file, takes).statements():
            if isinstance(found, _Statement):
                statements.append(found)
            else:
                yield found
    yield from _one_door(shipped)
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
    for file, node in makers:
        if file is not makers[0][0]:
            says = f"{makers[0][0].module} opens the database already. Ask it, so that every change waits its turn"
            yield _breach(file, node.lineno, says)


def _that_take_sql(files: Sequence[TypedFile]) -> dict[str, int]:
    takes = {f"{kind}.{does}": 0 for kind in _OF_SQLITE for does in _RUNS_SQL}
    grown = True
    while grown:
        grown = False
        for file in files:
            for function in (node for node in file.nodes if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)):
                name, place = _full_name(file, function), _handed_on(file, function, takes)
                if place is not None and name not in takes:
                    takes[name] = place
                    grown = True
    return takes


def _full_name(file: TypedFile, function: Function) -> str:
    holder = file.holders.get(function)
    within = f"{holder.name}." if isinstance(holder, ast.ClassDef) else ""
    return f"{file.module}.{within}{function.name}"


def _handed_on(file: TypedFile, function: Function, takes: Mapping[str, int]) -> int | None:
    inputs = [each.arg for each in function.args.args if each.arg not in {"self", "cls"}]
    for node in ast.walk(function):
        if isinstance(node, ast.Call):
            sql = _sql_in(file, node, takes)
            if isinstance(sql, ast.Name) and sql.id in inputs and not _is_set(function, sql.id):
                return inputs.index(sql.id)
    return None


def _is_set(function: Function, name: str) -> bool:
    return any(
        isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Store)
        for node in ast.walk(function)
    )


def _sql_in(file: TypedFile, call: ast.Call, takes: Mapping[str, int]) -> ast.expr | None:
    named = file.named(call.func) or ""
    place = takes.get(named)
    if place is None and _may_be_sql(file, call.func):
        place = 0
    if place is None:
        return None
    by_name = [each.value for each in call.keywords if each.arg in {"sql", "query"}]
    given = [*call.args[place : place + 1], *by_name]
    return given[0] if given else call


def _may_be_sql(file: TypedFile, function: ast.expr) -> bool:
    if not isinstance(function, ast.Attribute) or function.attr not in _RUNS_SQL:
        return False
    held = file.type_of(function.value)
    return held is None or (isinstance(held, AnyType) and not is_of_a_library(held))


class _Sql:
    def __init__(self, file: TypedFile, takes: Mapping[str, int]) -> None:
        self._file = file
        self._takes = takes

    def statements(self) -> Iterator[_Statement | Breach]:
        for node in self._file.nodes:
            if isinstance(node, ast.Call) and (sql := _sql_in(self._file, node, self._takes)) is not None:
                yield from self._read(sql)
            elif isinstance(node, ast.Name | ast.Attribute) and self._is_handed_on(node):
                yield _breach(
                    self._file, node.lineno, "This hands on what runs SQL, so no one can read which. Run it here"
                )
            if isinstance(node, ast.Attribute) and node.attr in _PAST_SQL and self._is_of_sqlite(node.value):
                says = f"{node.attr} changes the database where no check can read how. Write it as one SQL statement"
                yield _breach(self._file, node.lineno, says)

    def _read(self, sql: ast.expr) -> Iterator[_Statement | Breach]:
        if isinstance(sql, ast.Constant) and isinstance(sql.value, str):
            yield _Statement(self._file, sql.lineno, sql.value)
        elif not self._is_the_callers(sql):
            yield _breach(
                self._file,
                sql.lineno,
                "No check can read this SQL. Write it out whole, where it runs, with a ? for each value",
            )

    def _is_the_callers(self, sql: ast.expr) -> bool:
        within = next((each for each in self._file.around(sql) if isinstance(each, ast.FunctionDef)), None)
        if within is None or not isinstance(sql, ast.Name):
            return False
        inputs = [each.arg for each in within.args.args if each.arg not in {"self", "cls"}]
        place = self._takes.get(_full_name(self._file, within))
        return place is not None and inputs[place] == sql.id

    def _is_handed_on(self, node: ast.expr) -> bool:
        holder = self._file.holders.get(node)
        is_called = isinstance(holder, ast.Call) and holder.func is node
        return not is_called and self._file.named(node) in self._takes

    def _is_of_sqlite(self, owner: ast.expr) -> bool:
        return any(base.fullname in _OF_SQLITE for made in self._file.classes_of(owner) for base in made.mro)


class _Tables:
    def __init__(self, statements: Sequence[_Statement], opens: AbstractSet[str]) -> None:
        self._statements = statements
        self._opens = opens
        self._made_in: dict[str, str] = {}
        self._set_at: dict[tuple[str, str], _Statement] = {}
        self._added_at: dict[str, list[_Statement]] = {}
        self._steps: list[_Step] = []
        self._database = sqlite3.connect(":memory:", cached_statements=0)

    def breaches(self) -> Iterator[Breach]:
        making = [each for each in self._statements if _MAKES_A_TABLE.match(each.sql)]
        self._database.set_authorizer(self._meets)
        for statement in making:
            yield from self._make(statement)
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
                    yield _breach(statement.file, statement.line, says)

    def _make(self, statement: _Statement) -> Iterator[Breach]:
        before = self._tables()
        yield from self._run(statement, re.sub(r"\bIF\s+NOT\s+EXISTS\b", "", statement.sql, flags=re.IGNORECASE))
        for table in self._tables() - before:
            self._made_in[table] = statement.file.module
        read = {step.table for step in self._steps if step.does == sqlite3.SQLITE_READ}
        yield from self._from_elsewhere(statement, {table for table in read if not table.startswith("sqlite_")})

    def _run(self, statement: _Statement, sql: str) -> Iterator[Breach]:
        self._steps.clear()
        unquoted = _QUOTED.sub("", sql)
        named = dict.fromkeys(_NAMED_VALUE.findall(unquoted))
        try:
            self._database.execute(sql, named or [None] * unquoted.count("?")).fetchall()
        except (sqlite3.Error, sqlite3.Warning) as wrong:
            yield _breach(statement.file, statement.line, f"SQLite doesn't take this: {wrong}")

    def _tables(self) -> set[str]:
        return {name for (name,) in self._database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}

    def _meets(self, does: int, one: str | None, *more: str | None) -> int:
        if does in _NAMES_A_TABLE | _ACTS_UNSEEN:
            self._steps.append(_Step(does, one or "", more[0] or ""))
        return sqlite3.SQLITE_OK

    def _follow(self, statement: _Statement) -> Iterator[Breach]:
        file, line, sql = statement.file, statement.line, statement.sql
        if _ON_ITS_OWN.match(sql):
            if file.module not in self._opens:
                yield _breach(file, line, "Only the module that opens the database says how it works. Ask it there")
            return
        yield from self._run(statement, f"EXPLAIN {sql}")
        steps = list(dict.fromkeys(self._steps))
        if any(step.does in _ACTS_UNSEEN for step in steps):
            yield _breach(
                file, line, "This changes or shows tables where no statement says so. Say it in each statement"
            )
        yield from self._from_elsewhere(statement, {step.table for step in steps if step.does in _NAMES_A_TABLE})
        yield from self._set_twice(statement, steps)

    def _from_elsewhere(self, statement: _Statement, tables: AbstractSet[str]) -> Iterator[Breach]:
        for table in sorted(tables):
            home = self._made_in.get(table)
            if home != statement.file.module:
                says = (
                    f"{home} makes the table {table}, and only it may name it" if home else f"No module makes {table}"
                )
                yield _breach(statement.file, statement.line, f"{says}. Ask that module for what you need")

    def _set_twice(self, statement: _Statement, steps: Sequence[_Step]) -> Iterator[Breach]:
        changed = [(step.table, step.column) for step in steps if step.does == sqlite3.SQLITE_UPDATE]
        added = {step.table for step in steps if step.does == sqlite3.SQLITE_INSERT}
        if _REPLACES.search(_QUOTED.sub("", statement.sql)):
            changed += [(table, column) for table in added for column in self._columns(table)]
        for table, column in dict.fromkeys(changed):
            first = self._set_at.setdefault((table, column), statement)
            if first is not statement:
                says = f"{first.file.path}:{first.line} sets {column} of {table} too. Set it in one statement, that all go through"
                yield _breach(statement.file, statement.line, says)
        for table in added:
            self._added_at.setdefault(table, []).append(statement)

    def _columns(self, table: str) -> list[str]:
        return [name for (name,) in self._database.execute("SELECT name FROM pragma_table_info(?)", (table,))]


def _breach(file: TypedFile, line: int, says: str) -> Breach:
    return Breach("tables", file.path, line, f"{file.module}:{line}", says)
