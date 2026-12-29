import ast
from collections.abc import Iterator, Sequence

from mypy.types import AnyType, Instance, LiteralType, NoneType, ProperType, Type

from lint.breach import Breach
from lint.rules import stands_in
from lint.typed import TypedFile, called, is_a_log, values_in

_OPENS_A_DOOR = frozenset({"AudioKey", "GuestKey", "HostKey", "SignInMark"})
_SAYS_NOTHING_OF_ANYONE = frozenset(
    {
        *("builtins.BaseException", "builtins.bool", "builtins.float", "builtins.int", "datetime.datetime"),
        *("datetime.timedelta", "decimal.Decimal", "enum.Enum"),
    }
)
_LOGS_WHAT_IT_IS_TOLD = frozenset({"if_it_fails", "if_not"})


def logged_past_the_list(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        for call in (node for node in file.nodes if isinstance(node, ast.Call) and not stands_in(file.path)):
            for told in _told_in(file, call):
                if (what := _more_than_it_may(file.type_of(told))) is not None:
                    shown = ast.unparse(told)
                    says = (
                        f"The log would keep {shown}, {what}, which may be what someone said, a key or an email. Log an id, a number, "
                        "a time or a word of our own instead"
                    )
                    yield Breach("logs", file.path, told.lineno, f"{file.module}: {shown}", says)


def _told_in(file: TypedFile, call: ast.Call) -> Iterator[ast.expr]:
    given = [*call.args, *(named.value for named in call.keywords)] if is_a_log(file, call) else []
    given += [named.value for named in call.keywords if named.arg in _LOGS_WHAT_IT_IS_TOLD]
    for each in given:
        yield from _parts(each)


def _parts(given: ast.expr) -> Iterator[ast.expr]:
    match given:
        case ast.Constant():
            pass
        case ast.JoinedStr(values=parts):
            yield from (inner for part in parts for inner in _parts(part))
        case ast.FormattedValue(value=one):
            yield from _parts(one)
        case ast.BinOp(left=one, right=other) | ast.IfExp(body=one, orelse=other):
            yield from (*_parts(one), *_parts(other))
        case _:
            yield given


def _more_than_it_may(held: Type | None) -> str | None:
    return None if held is None else next((called(one) for one in values_in(held) if not _may_be_logged(one)), None)


def _may_be_logged(one: ProperType) -> bool:
    if not isinstance(one, Instance):
        return isinstance(one, LiteralType | NoneType | AnyType)
    bases = {base.fullname for base in one.type.mro}
    is_an_id = one.type.is_newtype and one.type.name not in _OPENS_A_DOOR
    return is_an_id or not _SAYS_NOTHING_OF_ANYONE.isdisjoint(bases)
