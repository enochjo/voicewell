from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from mypy.types import Instance, Type

from lint.breach import Breach
from lint.ids import ids_in
from lint.rules import is_test
from lint.sql_words import Column, Made, columns_filled, columns_read, columns_reckoned_with, tables_made
from lint.statements import Statement
from lint.typed import values_in
from lint.unions import fields_of

_NO_ID = frozenset({"builtins.int", "builtins.str"})


@dataclass(frozen=True)
class _Use:
    column: Column
    held_as: str
    statement: Statement


def columns_of_two_kinds(statements: Sequence[Statement]) -> Iterator[Breach]:
    shipped = [each for each in statements if not is_test(each.file.path) and each.file.path.parts[0] == "src"]
    made = tables_made([each.sql for each in shipped])
    uses: defaultdict[Column, list[_Use]] = defaultdict(list)
    for statement in shipped:
        for use in (*_filled(statement, made.columns), *_read(statement, made.columns)):
            uses[made.leads_to.get(use.column, use.column)].append(use)
    yield from _ids_reckoned_with(shipped, uses, made)
    for column, met in uses.items():
        kinds = Counter(use.held_as for use in met if use.held_as not in _NO_ID)
        if not kinds:
            continue
        kind = kinds.most_common(1)[0][0]
        first = next(use.statement for use in met if use.held_as == kind)
        for use in met:
            if use.held_as != kind:
                says = (
                    f"{column.table}.{column.name} holds a {_short(kind)}, as at {first.file.path}:{first.line}, and is a "
                    f"{_short(use.held_as)} here. Give and read each column as the one id it is"
                )
                statement = use.statement
                yield Breach(
                    "ids", statement.file.path, statement.line, f"{statement.file.module}: {column.name}", says
                )


def _ids_reckoned_with(
    shipped: Sequence[Statement], uses: Mapping[Column, Sequence[_Use]], made: Made
) -> Iterator[Breach]:
    for statement in shipped:
        for column in columns_reckoned_with(statement.sql, made.columns):
            held_as = {use.held_as for use in uses.get(made.leads_to.get(column, column), ())} - _NO_ID
            if held_as:
                says = (
                    f"{column.table}.{column.name} holds a {_short(min(held_as))}, and SQL hands back what it reckons from it as a "
                    "number that could be anyone's. Read the column itself, and reckon in Python"
                )
                module = statement.file.module
                yield Breach("ids", statement.file.path, statement.line, f"{module}: {column.name}", says)


def _short(kind: str) -> str:
    return kind.rpartition(".")[2]


def _filled(statement: Statement, tables: Mapping[str, Sequence[str]]) -> Iterator[_Use]:
    for column, value in zip(columns_filled(statement.sql, tables), statement.values, strict=False):
        if column is not None and (held := _held_as(statement.file.type_of(value))) is not None:
            yield _Use(column, held, statement)


def _read(statement: Statement, tables: Mapping[str, Sequence[str]]) -> Iterator[_Use]:
    record = _record_read(statement)
    for name, column in columns_read(statement.sql, tables).items() if record else ():
        if name in record and (held := _held_as(record[name])) is not None:
            yield _Use(column, held, statement)


def _record_read(statement: Statement) -> Mapping[str, Type]:
    for given in statement.call.args:
        for made in statement.file.classes_said(given):
            return fields_of(made)
    return {}


def _held_as(held: Type | None) -> str | None:
    if held is None:
        return None
    if ids := ids_in(held):
        return ids[0].type.fullname
    return next(
        (one.type.fullname for one in values_in(held) if isinstance(one, Instance) and one.type.fullname in _NO_ID),
        None,
    )
