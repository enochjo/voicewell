import ast
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from mypy.types import AnyType

from lint.breach import Breach
from lint.typed import Function, TypedFile, is_of_a_library

_RUNS_SQL = frozenset({"execute", "executemany", "executescript"})
_PAST_SQL = frozenset(
    {"backup", "blobopen", "create_function", "deserialize", "enable_load_extension", "executescript", "load_extension"}
)
_OF_SQLITE = ("sqlite3.Connection", "sqlite3.Cursor")


@dataclass(frozen=True)
class Statement:
    file: TypedFile
    line: int
    sql: str
    call: ast.Call
    values: Sequence[ast.expr]


def statements_in(files: Sequence[TypedFile]) -> Iterator[Statement | Breach]:
    takes = _that_take_sql(files)
    for file in files:
        yield from _Sql(file, takes).statements()


def _that_take_sql(files: Sequence[TypedFile]) -> dict[str, int]:
    takes = {f"{kind}.{does}": 0 for kind in _OF_SQLITE for does in _RUNS_SQL}
    grown = True
    while grown:
        grown = False
        for file in files:
            for function in (node for node in file.nodes if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)):
                name, place = _full_name_of(file, function), _handed_on(file, function, takes)
                if place is not None and name not in takes:
                    takes[name] = place
                    grown = True
    return takes


def _full_name_of(file: TypedFile, function: Function) -> str:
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

    def statements(self) -> Iterator[Statement | Breach]:
        for node in self._file.nodes:
            if isinstance(node, ast.Call) and (sql := _sql_in(self._file, node, self._takes)) is not None:
                yield from self._read(sql, node)
            elif isinstance(node, ast.Name | ast.Attribute) and self._is_handed_on(node):
                yield table_breach(
                    self._file, node.lineno, "This hands on what runs SQL, so no one can read which. Run it here"
                )
            if isinstance(node, ast.Attribute) and node.attr in _PAST_SQL and self._is_of_sqlite(node.value):
                says = f"{node.attr} changes the database where no check can read how. Write it as one SQL statement"
                yield table_breach(self._file, node.lineno, says)

    def _read(self, sql: ast.expr, call: ast.Call) -> Iterator[Statement | Breach]:
        if isinstance(sql, ast.Constant) and isinstance(sql.value, str):
            yield Statement(self._file, sql.lineno, sql.value, call, _values_given(call, sql))
        elif not self._is_the_callers(sql):
            yield table_breach(
                self._file,
                sql.lineno,
                "No check can read this SQL. Write it out whole, where it runs, with a ? for each value",
            )

    def _is_the_callers(self, sql: ast.expr) -> bool:
        within = next((each for each in self._file.around(sql) if isinstance(each, ast.FunctionDef)), None)
        if within is None or not isinstance(sql, ast.Name):
            return False
        inputs = [each.arg for each in within.args.args if each.arg not in {"self", "cls"}]
        place = self._takes.get(_full_name_of(self._file, within))
        return place is not None and inputs[place] == sql.id

    def _is_handed_on(self, node: ast.expr) -> bool:
        holder = self._file.holders.get(node)
        is_called = isinstance(holder, ast.Call) and holder.func is node
        return not is_called and self._file.named(node) in self._takes

    def _is_of_sqlite(self, owner: ast.expr) -> bool:
        return any(base.fullname in _OF_SQLITE for made in self._file.classes_of(owner) for base in made.mro)


def _values_given(call: ast.Call, sql: ast.expr) -> Sequence[ast.expr]:
    placed = call.args[call.args.index(sql) + 1 :] if sql in call.args else call.args
    given = [*placed, *(named.value for named in call.keywords if named.value is not sql)]
    match given:
        case [ast.Tuple(elts=held) | ast.List(elts=held)]:
            return held
        case _:
            return given


def table_breach(file: TypedFile, line: int, says: str) -> Breach:
    return Breach("tables", file.path, line, file.module, says)
