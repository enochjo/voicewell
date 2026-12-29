import ast
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet

from lint.asked import Job, job_around
from lint.breach import Breach
from lint.catch_all import LEAVES
from lint.machines import machines_in
from lint.rules import stands_in
from lint.sql_words import (
    table_added_to,
    table_changed_in,
    table_taken_from,
    table_written_in,
    takes_only,
    takes_only_its_key,
)
from lint.statements import Statement
from lint.typed import TypedFile, is_any, is_text, values_given
from lint.unions import Classes

_READS = "voicewell.shared.wire.read_any_version"
_CHOOSES = (ast.IfExp, ast.BoolOp)
_ALTERS = (*_CHOOSES, ast.BinOp, ast.JoinedStr)
_SURELY_RUN = (ast.Assign, ast.AnnAssign, ast.Expr, ast.With, ast.withitem, ast.Return)


def tables_with_a_state(classes: Classes, statements: Sequence[Statement]) -> dict[str, str]:
    holds = dict[str, str]()
    for statement in statements:
        job = _job_of(statement, classes)
        table = table_added_to(statement.sql) or table_changed_in(statement.sql)
        home = None if job is None else next((home for _, home in _states_in(job, statement)), None)
        if home is not None and table is not None:
            holds[table] = home
    return holds


def states_saved_otherwise(classes: Classes, statements: Sequence[Statement]) -> Iterator[Breach]:
    holds = tables_with_a_state(classes, statements)
    for statement in statements:
        if (job := _job_of(statement, classes)) is None:
            continue
        if saved := list(_states_in(job, statement)):
            yield from _saved_by_another_way(job, statement, saved)
            yield from _saved_twice(job, statement, holds)
        if (home := holds.get(table_taken_from(statement.sql) or "")) is not None:
            yield from _taken_out(job, statement, home)
    for file in classes.files:
        if not stands_in(file.path):
            yield from _altered_as_it_is_read(file, classes)


def _saved_twice(job: Job, statement: Statement, holds: Mapping[str, str]) -> Iterator[Breach]:
    table = table_written_in(statement.sql)
    first = next((each for each, home in holds.items() if home == holds.get(table or "")), table)
    if table != first:
        says = f"{first} holds this state already, and the two can disagree. Read it from there"
        yield job.breach("beside", statement.line, says=says)


def _job_of(statement: Statement, classes: Classes) -> Job | None:
    if statement.file.path.parts[0] != "src" or stands_in(statement.file.path):
        return None
    return job_around(classes, statement.file, statement.call)


def _states_in(job: Job, statement: Statement) -> Iterator[tuple[ast.expr, str]]:
    for value in statement.values:
        homes = (job.home_of(node) for node in ast.walk(value) if isinstance(node, ast.expr))
        if (home := next((home for home in homes if home is not None), None)) is not None:
            yield value, home


def _saved_by_another_way(job: Job, statement: Statement, saved: Sequence[tuple[ast.expr, str]]) -> Iterator[Breach]:
    for value, home in saved:
        if not job.was_given(value):
            says = f"{ast.unparse(value)} may not be what {home} gave. Save that as it is, whatever it is"
            yield job.breach("saved", value.lineno, says=says)
    if table_changed_in(statement.sql) and not takes_only_its_key(statement.sql):
        yield job.breach(
            "saved", statement.line, says="This saves a state only for some rows. Ask for the row by its key alone"
        )
    if job.first_ask is not None:
        yield from done_only_sometimes(job, statement.call, job.first_ask)


def _taken_out(job: Job, statement: Statement, home: str) -> Iterator[Breach]:
    if job.first_ask is not None and job.asks(job.first_ask) == home:
        yield from done_only_sometimes(job, statement.call, job.first_ask)
        return
    machine = next(each for each in machines_in(job.classes) if each.home == home)
    if not takes_only(statement.sql, kind=machine.last_kind):
        says = (
            f"This may take out a {machine.called} that has moves left. Add to its WHERE: stage ->> 'kind' = "
            f"'{machine.last_kind}' AND, so that only what is over for good goes"
        )
        yield job.breach("saved", statement.line, says=says)


def done_only_sometimes(job: Job, saves: ast.AST, ask: ast.Call) -> Iterator[Breach]:
    asked = f"{job.asks(ask)} is asked"
    leaves = [node for node in ast.walk(job.function) if isinstance(node, LEAVES)]
    up_to_the_job = [each for each in job.file.around(ask) if each in ast.walk(job.function)][:-1]
    if any(leave.lineno < ask.lineno for leave in leaves) or not all(isinstance(e, _SURELY_RUN) for e in up_to_the_job):
        says = f"{asked} only sometimes here, so what happened may be lost. Tell it every time"
        yield job.breach("saved", ask.lineno, says=says)
    given = values_given(ask)
    names = {node.id for each in given for node in ast.walk(each) if isinstance(node, ast.Name)}
    is_changed = any(each.arg in names and job.set_to(each.arg) for each in job.function.args.args)
    if is_changed or any(isinstance(node, _CHOOSES) for each in given for node in ast.walk(each)):
        says = f"{asked} about something other than what happened. Hand that over as it is"
        yield job.breach("saved", ask.lineno, says=says)
    line = getattr(saves, "lineno", ask.lineno)
    between = [leave for leave in leaves if ask.lineno < leave.lineno < line]
    for node in (saves, *between):
        for test in (each.test for each in job.file.around(node) if isinstance(each, ast.If) and not _saves_both(each)):
            if not _asks_only_whether_it_changed(job, test):
                says = f"{ast.unparse(test)} decides whether to save what was given. Save it every time, or unless it is the same as before"
                yield job.breach("saved", test.lineno, says=says)


def _saves_both(choice: ast.If) -> bool:
    return all(
        any(isinstance(node, ast.Attribute) and node.attr == "execute" for step in way for node in ast.walk(step))
        for way in (choice.body, choice.orelse)
    )


def _asks_only_whether_it_changed(job: Job, test: ast.expr) -> bool:
    match test:
        case ast.Compare(left=one, ops=[_], comparators=[ast.Constant(value=None)]):
            return job.home_of(one) is not None
        case ast.Compare(left=one, ops=[_], comparators=[other]):
            return job.home_of(one) is not None and job.home_of(other) is not None
        case _:
            return False


def _altered_as_it_is_read(file: TypedFile, classes: Classes) -> Iterator[Breach]:
    for node in file.nodes:
        job = job_around(classes, file, node) if isinstance(node, ast.Call) else None
        if job is None or not isinstance(node, ast.Call):
            continue
        reads_at_home = file.module in job.called and file.asked(node.func) == _READS
        home = file.module if reads_at_home else job.asks(node)
        if home == file.module and not reads_at_home:
            continue
        for given in values_given(node) if home is not None else ():
            if _may_be_text(file, given) and _is_altered(job, given, frozenset()):
                says = (
                    f"{ast.unparse(given)} isn't what was saved. Read the text as it is, and let each old kind keep a record "
                    "whose moves lead on from it"
                )
                yield job.breach("saved", given.lineno, says=says)


def _is_altered(job: Job, given: ast.expr, met: AbstractSet[str]) -> bool:
    for node in ast.walk(given):
        if isinstance(node, _ALTERS) or (isinstance(node, ast.Call) and _may_be_text(job.file, node)):
            return True
    names = {node.id for node in ast.walk(given) if isinstance(node, ast.Name)} - met
    return any(_is_altered(job, each, met | names) for name in names for each in job.set_to(name))


def _may_be_text(file: TypedFile, node: ast.expr) -> bool:
    held = file.type_of(node)
    return is_text(held) or is_any(held)
