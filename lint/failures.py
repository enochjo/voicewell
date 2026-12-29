import ast
import re
from collections.abc import Iterator, Sequence
from functools import partial

from mypy.nodes import TypeInfo
from mypy.types import CallableType, Overloaded, UninhabitedType, get_proper_type

from lint.breach import Breach
from lint.reached import imported_into
from lint.rules import is_test, stands_in
from lint.typed import FUNCTIONS, TypedFile, is_a_log, values_given
from lint.unions import is_a_record

_SAYS_IT_FAILED = re.compile(r"Fail|Unanswered|Unread|NotRead|NoAnswer|OutOfTime|Problem|Wrong|Broken")
_LEAST_STATUS_OF_A_FAILURE = 400
_MAY_BE_OUT_OF_REACH = frozenset(
    {
        *("", "BaseException", "BotoCoreError", "ConnectError", "ConnectionError", "Exception", "HTTPError", "OSError"),
        *("ReadTimeout", "RequestError", "TimeoutError", "TimeoutException", "TransportError"),
    }
)
_TASKS = "voicewell.shared.tasks"
_TASKS_OF_PYTHON = frozenset({"_asyncio.Task", "asyncio.tasks.Task"})
_TOLD = frozenset({f"{_TASKS}.Failed", f"{_TASKS}.OutOfTime"})
_INSTEAD = "Raise, or return a record of its own that says it failed, such as Failed()"

_HID_IT = "This met a failure, and tells whoever asked {told}, as if that were the answer. " + _INSTEAD


def failures_told_as_nothing(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        if file.path.parts[0] == "src" and not is_test(file.path):
            for node in file.nodes:
                yield from _told_as_nothing(file, node)
                if isinstance(node, ast.Raise) and node.exc is not None and not stands_in(file.path):
                    yield from _in_a_librarys_name(file, node.exc)


def _told_as_nothing(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.ExceptHandler():
            yield from _met(file, node)
            yield from _logged_without_the_failure(file, node)
        case ast.Expr():
            yield from _dropped(file, node)
        case ast.If() | ast.IfExp() | ast.While():
            yield from _turned_into_nothing(file, node)
            yield from _taken_for_true(file, node.test)
        case ast.match_case(pattern=ast.MatchClass(cls=ast.Name(id=kind)), body=[*_, ast.Return(value=given)]):
            if _SAYS_IT_FAILED.search(kind) and given is not None and _is_nothing(given):
                yield _breach(file, given.lineno, what=kind, says=_HID_IT.format(told=ast.unparse(given)))
        case ast.Assign():
            yield from _never_looked_at(file, node)
        case ast.keyword(arg="return_exceptions" as named) if file.module != _TASKS:
            says = "This lets each task fail unheard. Wait for them with every_one_done(), from shared/tasks.py"
            yield _breach(file, node.lineno, what=named, says=says)
        case _:
            pass


def _met(file: TypedFile, handler: ast.ExceptHandler) -> Iterator[Breach]:
    for end in _ends_of(file, handler.body):
        if isinstance(end, ast.Return) and end.value is not None and not _is_empty(end.value):
            says = _why_not(file, handler, end.value)
        else:
            says = "Whoever asked goes on as if this had worked"
        if says is not None:
            yield _breach(file, end.lineno, what=_named(handler), says=f"{says}. {_INSTEAD}")


def _ends_of(file: TypedFile, body: Sequence[ast.stmt]) -> Iterator[ast.stmt]:
    for step in body:
        yield from (
            node
            for node in ast.walk(step)
            if isinstance(node, ast.Return) and node is not step and _is_of(file, node, step)
        )
    match last := body[-1]:
        case ast.Raise():
            pass
        case ast.If(body=one, orelse=other) if other:
            yield from (end for part in (one, other) for end in _ends_of(file, part) if not isinstance(end, ast.Return))
        case ast.With(body=inner) | ast.AsyncWith(body=inner):
            yield from (end for end in _ends_of(file, inner) if not isinstance(end, ast.Return))
        case ast.Expr(value=ast.Call(func=asked)) if _never_returns(file, asked):
            pass
        case _:
            yield last


def _is_of(file: TypedFile, node: ast.AST, step: ast.stmt) -> bool:
    return not any(isinstance(outer, FUNCTIONS) for outer in _up_to(file, node, step))


def _up_to(file: TypedFile, node: ast.AST, step: ast.stmt) -> Iterator[ast.AST]:
    for outer in file.around(node):
        yield outer
        if outer is step:
            return


def _never_returns(file: TypedFile, asked: ast.expr) -> bool:
    held = file.type_of(asked)
    one = held.items[0] if isinstance(held, Overloaded) else held
    return isinstance(one, CallableType) and isinstance(get_proper_type(one.ret_type), UninhabitedType)


def _is_empty(value: ast.expr) -> bool:
    return isinstance(value, ast.Constant) and value.value is None


def _why_not(file: TypedFile, handler: ast.ExceptHandler, given: ast.expr) -> str | None:
    what, made = ast.unparse(given), _made_by(file, given)
    if made is None:
        return None if _says_a_failing_status(given) else f"{what} looks like an answer, and nothing gave it"
    if _SAYS_IT_FAILED.search(made.name):
        return None
    if not _lets_the_rest_through(handler) and _may_mean_more(handler):
        return f"{what} is an answer, though {_named(handler)} may only mean that nobody could be asked"
    return f"{what} is what this gives when all went well" if _gives_otherwise(file, handler, made) else None


def _made_by(file: TypedFile, given: ast.expr) -> TypeInfo | None:
    said = file.classes_said(given.func) if isinstance(given, ast.Call) else []
    return next((made for made in said if is_a_record(made) and made.fullname.startswith("voicewell.")), None)


def _says_a_failing_status(given: ast.expr) -> bool:
    if not isinstance(given, ast.Call) or ast.unparse(given.func).rpartition(".")[2] != "Response":
        return False
    said = [each.value for each in values_given(given) if isinstance(each, ast.Constant)]
    return any(isinstance(each, int) and each >= _LEAST_STATUS_OF_A_FAILURE for each in said)


def _lets_the_rest_through(handler: ast.ExceptHandler) -> bool:
    match handler.body[0]:
        case ast.If(test=test, body=[*_, ast.Raise()]):
            return any(isinstance(node, ast.Name) and node.id == handler.name for node in ast.walk(test))
        case _:
            return False


def _may_mean_more(handler: ast.ExceptHandler) -> bool:
    caught = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    named = ["" if each is None else ast.unparse(each).rpartition(".")[2] for each in caught]
    return len(named) > 1 or any(name in _MAY_BE_OUT_OF_REACH or name.endswith("Failed") for name in named)


def _gives_otherwise(file: TypedFile, handler: ast.ExceptHandler, made: TypeInfo) -> bool:
    function = next(each for each in file.around(handler) if isinstance(each, FUNCTIONS))
    handled = {node for each in ast.walk(function) if isinstance(each, ast.ExceptHandler) for node in ast.walk(each)}
    given = [node for node in ast.walk(function) if isinstance(node, ast.Return) and node not in handled]
    classes = [file.classes_of(node.value) for node in given if node.value is not None]
    return bool(classes) and all(set(each) == {made} for each in classes)


def _turned_into_nothing(file: TypedFile, choice: ast.If | ast.IfExp | ast.While) -> Iterator[Breach]:
    match choice:
        case (
            ast.IfExp(test=ast.Call() as asked, body=given)
            | ast.If(test=ast.Call() as asked, body=[*_, ast.Return(value=ast.expr() as given)])
        ) if _asks_whether_it_failed(file, asked) and _is_nothing(given):
            yield _breach(file, choice.lineno, what=ast.unparse(asked), says=_HID_IT.format(told=ast.unparse(given)))
        case ast.If(body=[*steps, ast.Return(value=given)]) if (
            given is not None and _is_nothing(given) and any(map(partial(_logs_trouble, file), steps))
        ):
            says = f"The log hears of trouble here, and whoever asked goes on as if there were none. {_INSTEAD}"
            yield _breach(file, choice.lineno, what=ast.unparse(choice.test), says=says)
        case _:
            pass


def _logs_trouble(file: TypedFile, step: ast.stmt) -> bool:
    match step:
        case ast.Expr(value=ast.Call(func=ast.Attribute(attr="critical" | "error" | "exception" | "warning")) as call):
            return is_a_log(file, call)
        case _:
            return False


def _taken_for_true(file: TypedFile, test: ast.expr) -> Iterator[Breach]:
    for part in test.values if isinstance(test, ast.BoolOp) else [test]:
        asked = part.operand if isinstance(part, ast.UnaryOp) else part
        if any(made.fullname in _TOLD for made in file.classes_of(asked)):
            says = f"{ast.unparse(asked)} may be Failed(), which counts as true. Ask with isinstance whether it failed"
            yield _breach(file, asked.lineno, what="taken for true", says=says)


def _asks_whether_it_failed(file: TypedFile, asked: ast.Call) -> bool:
    if ast.unparse(asked.func) != "isinstance":
        return False
    kinds = [part for part in ast.walk(asked.args[1]) if isinstance(part, ast.Name)]
    return any(_SAYS_IT_FAILED.search(kind.id) and file.classes_said(kind) for kind in kinds)


def _is_nothing(given: ast.expr) -> bool:
    match given:
        case ast.Constant(value=value):
            return not value
        case ast.List(elts=held) | ast.Tuple(elts=held) | ast.Dict(keys=held):
            return not held
        case _:
            return False


def _dropped(file: TypedFile, step: ast.Expr) -> Iterator[Breach]:
    if any(made.fullname in _TOLD for made in file.classes_of(step.value)) and not _is_last(file, step):
        what = ast.unparse(step.value.value if isinstance(step.value, ast.Await) else step.value)
        says = (
            f"{what.partition('(')[0]} says here whether it failed, and what follows is done either way. Look at what it "
            "gives, or do nothing after it"
        )
        yield _breach(file, step.lineno, what="dropped", says=says)


def _in_a_librarys_name(file: TypedFile, raised: ast.expr) -> Iterator[Breach]:
    failure = raised.func if isinstance(raised, ast.Call) else raised
    named, imported = ast.unparse(failure).partition(".")[0], imported_into(file)
    if named in imported and not imported[named][0].startswith("voicewell"):
        says = (
            f"{ast.unparse(failure)} says that a library failed, and it didn't, so whoever meets it is misled. Raise a failure "
            "of our own"
        )
        yield _breach(file, raised.lineno, what=ast.unparse(failure), says=says)


def _never_looked_at(file: TypedFile, step: ast.Assign) -> Iterator[Breach]:
    function = next((each for each in file.around(step) if isinstance(each, FUNCTIONS)), None)
    if function is None or not any(made.fullname in _TOLD | _TASKS_OF_PYTHON for made in file.classes_of(step.value)):
        return
    read = {node.id for node in ast.walk(function) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)}
    for target in step.targets:
        if isinstance(target, ast.Name) and target.id not in read:
            says = f"Nobody looks at {target.id}, so nobody hears that it failed. Wait for it, or hand it to a Work"
            yield _breach(file, step.lineno, what=target.id, says=says)


def _is_last(file: TypedFile, step: ast.stmt) -> bool:
    match file.holders[step]:
        case (
            ast.FunctionDef(body=body)
            | ast.AsyncFunctionDef(body=body)
            | ast.While(body=body)
            | ast.For(body=body)
            | ast.AsyncFor(body=body)
        ):
            return body[-1] is step
        case _:
            return False


def _logged_without_the_failure(file: TypedFile, handler: ast.ExceptHandler) -> Iterator[Breach]:
    if any(isinstance(node, ast.Raise) for node in ast.walk(handler)):
        return
    calls = [node for node in ast.walk(handler) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
    logs = [call for call in calls if is_a_log(file, call)]
    if logs and not any(_says_the_failure(call, handler.name) for call in calls):
        says = "This log says that something failed, and not what. Log it with .exception(), or say the failure in it"
        yield _breach(file, logs[0].lineno, what=_named(handler), says=says)


def _says_the_failure(call: ast.Call, name: str | None) -> bool:
    if isinstance(call.func, ast.Attribute) and call.func.attr == "exception":
        return True
    is_named = any(
        isinstance(node, ast.Name) and node.id == name for each in values_given(call) for node in ast.walk(each)
    )
    return is_named or any(named.arg == "exc_info" and ast.unparse(named.value) != "False" for named in call.keywords)


def _named(handler: ast.ExceptHandler) -> str:
    return "" if handler.type is None else ast.unparse(handler.type)


def _breach(file: TypedFile, line: int, *, what: str, says: str) -> Breach:
    return Breach("failures", file.path, line, f"{file.module}: {what}", says)
