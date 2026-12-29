import ast
import re
from collections.abc import Iterator, Mapping, Sequence

from lint.asked import Job, job_around
from lint.beside import said_of_one
from lint.breach import Breach
from lint.machines import kind_named, machines_in
from lint.rules import stands_in
from lint.saved import tables_with_a_state
from lint.sql_words import columns_changed_in, table_changed_in, table_written_in
from lint.statements import Statement, full_name_of
from lint.typed import TypedFile, functions_by_name, is_text
from lint.unions import Classes

_IN_QUOTES = re.compile(r"'(\w+)'")

_TAKES_THE_KIND = re.compile(r"\bSELECT\b(?:(?!\bFROM\b).)*->>\s*'kind'", re.IGNORECASE | re.DOTALL)

type _Callers = Mapping[str, Sequence[tuple[str, Job, ast.Call]]]


def rows_changed_beside_a_move(classes: Classes, statements: Sequence[Statement]) -> Iterator[Breach]:
    callers = _callers(classes)
    for statement in statements:
        table = table_written_in(statement.sql)
        about = next((one for each in statement.values if (one := said_of_one(classes, statement.file, each))), None)
        job = job_around(classes, statement.file, statement.call)
        if table is None or about is None or job is None:
            continue
        for asked_by, line in (
            () if stands_in(statement.file.path) else _from_elsewhere((job, statement.line), callers, frozenset())
        ):
            says = (
                f"This changes the {table} of a {about}, and what became of it was never asked here. Do it where its state is "
                "saved, or keep what this says in the state itself"
            )
            yield Breach("beside", asked_by.file.path, line, table, says)


def kinds_picked_in_sql(classes: Classes, statements: Sequence[Statement]) -> Iterator[Breach]:
    holds = tables_with_a_state(classes, statements)
    for statement in statements:
        read = {table for table in holds if re.search(rf"\b{table}\b", statement.sql)}
        for machine in (each for each in machines_in(classes) if each.home in {holds[table] for table in read}):
            words = {*_IN_QUOTES.findall(statement.sql), *_words_handed_in(statement)}
            if picked := sorted(words & set(machine.kinds) - {machine.last_kind}):
                says = (
                    f"This picks {' and '.join(picked)} by name, and a {machine.called} added later is missed. Ask for every row "
                    f"that isn't {machine.last_kind}, and match on each {machine.called} in Python"
                )
                yield Breach("cases", statement.file.path, statement.line, statement.file.module, says)


def kinds_read_as_text(classes: Classes, statements: Sequence[Statement]) -> Iterator[Breach]:
    says = (
        "This reads how a row stands as text, where no type names each state. Read the whole state through its machine"
    )
    holds = tables_with_a_state(classes, statements)
    for statement in statements:
        lines = [statement.line] if _TAKES_THE_KIND.search(statement.sql) else []
        if table_changed_in(statement.sql) in holds:
            columns = columns_changed_in(statement.sql)
            read = [node for node in statement.file.nodes if isinstance(node, ast.Attribute)]
            lines += [
                node.lineno
                for node in read
                if _is_kept_text(statement.file, node, columns)
                and not _goes_to_a_machine(classes, statement.file, node)
            ]
        yield from (Breach("saved", statement.file.path, line, statement.file.module, says) for line in lines)


def _is_kept_text(file: TypedFile, node: ast.Attribute, columns: Sequence[str]) -> bool:
    return node.attr in columns and is_text(file.type_of(node))


def _goes_to_a_machine(classes: Classes, file: TypedFile, node: ast.Attribute) -> bool:
    job, outer = job_around(classes, file, node), file.holders.get(node)
    return job is not None and isinstance(outer, ast.Call) and job.asks(outer) is not None


def _words_handed_in(statement: Statement) -> Iterator[str]:
    for node in (inner for value in statement.values for inner in ast.walk(value)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value
        elif isinstance(node, ast.Name | ast.Attribute):
            yield from (kind_named(made.fullname) for made in statement.file.classes_said(node))


def _callers(classes: Classes) -> _Callers:
    callers = dict[str, list[tuple[str, Job, ast.Call]]]()
    for name, (file, function) in functions_by_name(classes.files).items():
        for node in ast.walk(function) if not stands_in(file.path) else ():
            if isinstance(node, ast.Call) and (asked := file.asked(node.func)):
                callers.setdefault(asked, []).append((name, Job(file, function, classes), node))
    return callers


def _from_elsewhere(at: tuple[Job, int], callers: _Callers, met: frozenset[str]) -> Iterator[tuple[Job, int]]:
    job, _ = at
    name = full_name_of(job.file, job.function)
    if _is_in_a_move(job):
        return
    if not _may_be_in_a_move(name, callers, met):
        yield at
        return
    for asked_by, caller, call in callers[name]:
        if asked_by not in met:
            yield from _from_elsewhere((caller, call.lineno), callers, met | {name})


def _is_in_a_move(job: Job) -> bool:
    return any(isinstance(node, ast.Call) and job.asks(node) is not None for node in ast.walk(job.function))


def _may_be_in_a_move(name: str, callers: _Callers, met: frozenset[str]) -> bool:
    return any(
        _is_in_a_move(caller) or _may_be_in_a_move(asked_by, callers, met | {name})
        for asked_by, caller, _ in callers.get(name, ())
        if asked_by not in met
    )
