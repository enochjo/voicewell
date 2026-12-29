import ast
from collections.abc import Iterator, Sequence

from lint.breach import Breach
from lint.rules import is_test
from lint.typed import TypedFile, values_given
from lint.unions import is_a_record

_LOGS = frozenset({"critical", "debug", "error", "info", "log", "warn", "warning"})


def failures_told_as_nothing(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        if file.path.parts[0] == "src" and not is_test(file.path):
            for handler in (node for node in file.nodes if isinstance(node, ast.ExceptHandler)):
                if not any(isinstance(node, ast.Raise) for node in ast.walk(handler)):
                    yield from _logged_without_the_failure(file, handler)
                    yield from _answered_with_what_is_made_up(file, handler)


def _logged_without_the_failure(file: TypedFile, handler: ast.ExceptHandler) -> Iterator[Breach]:
    calls = [node for node in ast.walk(handler) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
    logs = [call for call in calls if _is_a_log(file, call)]
    if logs and not any(_says_the_failure(call, handler.name) for call in calls):
        says = "This log says that something failed, and not what. Log it with .exception(), or say the failure in it"
        yield Breach("failures", file.path, logs[0].lineno, f"{file.module}: {_named(handler)}", says)


def _is_a_log(file: TypedFile, call: ast.Call) -> bool:
    if not isinstance(call.func, ast.Attribute) or call.func.attr not in _LOGS:
        return False
    return any(made.fullname == "logging.Logger" for made in file.classes_of(call.func.value))


def _says_the_failure(call: ast.Call, name: str | None) -> bool:
    if isinstance(call.func, ast.Attribute) and call.func.attr == "exception":
        return True
    is_named = any(
        isinstance(node, ast.Name) and node.id == name for each in values_given(call) for node in ast.walk(each)
    )
    return is_named or any(named.arg == "exc_info" and ast.unparse(named.value) != "False" for named in call.keywords)


def _answered_with_what_is_made_up(file: TypedFile, handler: ast.ExceptHandler) -> Iterator[Breach]:
    for node in (inner for step in handler.body for inner in ast.walk(step)):
        given = node.value if isinstance(node, ast.Return | ast.Assign | ast.AnnAssign) else None
        if given is not None and _is_made_up(file, given):
            says = (
                f"{ast.unparse(given)} looks like an answer, and nothing gave it. Let the failure through, or give None"
            )
            yield Breach("failures", file.path, given.lineno, f"{file.module}: {_named(handler)}", says)


def _is_made_up(file: TypedFile, given: ast.expr) -> bool:
    match given:
        case ast.Constant(value=value):
            return bool(value) and not isinstance(value, bool)
        case ast.UnaryOp(operand=inner):
            return _is_made_up(file, inner)
        case ast.Call(func=made):
            said = file.classes_said(made)
            if any(each.is_newtype for each in said):
                return True
            names = [node for each in values_given(given) for node in ast.walk(each) if isinstance(node, ast.Name)]
            is_ours = any(is_a_record(each) and each.fullname.startswith("voicewell.") for each in said)
            return is_ours and all(file.classes_said(name) for name in names)
        case _:
            return False


def _named(handler: ast.ExceptHandler) -> str:
    return "" if handler.type is None else ast.unparse(handler.type)
