import ast
from collections.abc import Callable, Iterator, Sequence
from collections.abc import Set as AbstractSet

from mypy.nodes import TypeInfo
from mypy.types import Instance, LiteralType, NoneType, ProperType, get_proper_type

from lint.breach import Breach
from lint.constants import settled
from lint.failures import never_returns
from lint.files import is_deployed
from lint.rules import stands_in
from lint.typed import TypedFile, called, is_a_log, values_given, values_in
from lint.unions import is_a_record

_SAYS_NOTHING_OF_ANYONE = frozenset(
    {
        *("builtins.BaseException", "builtins.bool", "builtins.float", "builtins.int", "datetime.datetime"),
        *("datetime.timedelta", "decimal.Decimal", "enum.Enum"),
    }
)
_NAMES_THAT_SAY_NOTHING = ("Id", "Language", "Money", "Number", "RefundKey")
_HOLDS_MANY = frozenset({"typing.Mapping", "typing.Sequence", "typing.AbstractSet"})
_TEXT = frozenset({"builtins.str", "pathlib.PurePath"})
_KEY = "voicewell.shared.keys.Key"
_WEB = "voicewell.shared.web"
_A_FAILURE = "builtins.BaseException"
_ANSWER = ".Response"
_AS_IT_CAME = frozenset({"content", "json", "text"})
_LOGS_WHAT_IT_IS_TOLD = frozenset({"if_it_fails", "if_not"})
_ASKS = frozenset(f"voicewell.shared.web.Site.{ask}" for ask in ("get", "lines", "post", "put", "take_away"))
_ASKS_IN_THE_ADDRESS = frozenset({"voicewell.shared.web.Site.get", "voicewell.shared.web.Site.lines"})
_A_MISTAKE_OF_OURS = frozenset({"AssertionError", "TypeError"})
_OUR_OWN_WORDS = frozenset({"voicewell.shared.wire.shapes.kind_of", "voicewell.shared.wire.shapes.named"})
_WHAT_IT_MAY_BE = "which may be what someone said, a key or an email"


def written_past_the_list(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in (each for each in files if not stands_in(each.path)):
        for node in file.nodes:
            yield from _told(file, node)
            yield from _made_into_text(file, node)
            yield from _cut_out_of_an_answer(file, node)


def _told(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    mend = "Say an id, a number, a time or a word of our own instead"
    for told in _logged(file, node):
        if (what := _more_than(file, told, _of_no_one)) is not None:
            says = f"The log would keep {ast.unparse(told)}, {what}, {_WHAT_IT_MAY_BE}. {mend}"
            yield _breach("logs", file, told, says=says)
    for told in _said_of_a_failure(file, node):
        if (what := _more_than(file, told, _of_no_one)) is not None and not _is_as_a_supplier_said(file, told):
            says = f"A failure is logged, and this one would say {ast.unparse(told)}, {what}, {_WHAT_IT_MAY_BE}. {mend}"
            yield _breach("logs", file, told, says=says)
    for told in _shown_or_asked(file, node):
        if (what := _more_than(file, told, _no_key)) is not None:
            says = (
                f"{ast.unparse(told)}, {what}, would stand here in the open, where a key or a name that someone gave may be "
                f"kept by whoever passes it on. {mend}, or send it in the body or a header"
            )
            yield _breach("logs", file, told, says=says)


def _logged(file: TypedFile, node: ast.AST) -> Iterator[ast.expr]:
    given = values_given(node) if isinstance(node, ast.Call) and is_a_log(file, node) else []
    match node:
        case ast.keyword(arg=named, value=value) if named in _LOGS_WHAT_IT_IS_TOLD:
            given = [value]
        case _:
            pass
    for each in given:
        yield from _parts(each)


def _said_of_a_failure(file: TypedFile, node: ast.AST) -> Iterator[ast.expr]:
    match node:
        case ast.Raise(exc=ast.Call(func=named) as failure) if (
            is_deployed(file.path) and ast.unparse(named) not in _A_MISTAKE_OF_OURS
        ):
            for each in values_given(failure):
                yield from _parts(each)
        case _:
            pass


def _shown_or_asked(file: TypedFile, node: ast.AST) -> Iterator[ast.expr]:
    match node:
        case ast.Call(func=ast.Name(id="print"), args=shown):
            given = shown
        case ast.Call(func=asked, args=[path, *asking]) if (ask := file.asked(asked)) in _ASKS:
            given = [path, *asking] if ask in _ASKS_IN_THE_ADDRESS else [path]
        case _:
            given = []
    for each in given:
        yield from _parts(each)


def _parts(given: ast.expr) -> Iterator[ast.expr]:
    match given:
        case ast.Constant() | ast.Attribute(attr="__name__"):
            pass
        case ast.JoinedStr(values=parts) | ast.Dict(values=parts):
            yield from (inner for part in parts for inner in _parts(part))
        case ast.FormattedValue(value=one) | ast.Starred(value=one):
            yield from _parts(one)
        case ast.BinOp(left=one, right=other) | ast.IfExp(body=one, orelse=other):
            yield from (*_parts(one), *_parts(other))
        case ast.Call(func=ast.Name(id="str" | "repr"), args=[one]):
            yield from _parts(one)
        case _:
            yield given


def _more_than(file: TypedFile, told: ast.expr, may_be: Callable[[ProperType], bool]) -> str | None:
    held = file.type_of(told)
    is_ours = isinstance(told, ast.Call) and file.asked(told.func) in _OUR_OWN_WORDS
    is_known = is_ours or settled(file, told) or _is_a_failure_met(file, told)
    return None if held is None or is_known else next((called(one) for one in values_in(held) if not may_be(one)), None)


def _is_a_failure_met(file: TypedFile, told: ast.expr) -> bool:
    return isinstance(told, ast.Name) and any(
        isinstance(outer, ast.ExceptHandler) and outer.name == told.id for outer in file.around(told)
    )


def _of_no_one(one: ProperType) -> bool:
    if not isinstance(one, Instance):
        return isinstance(one, LiteralType | NoneType)
    if one.type.is_newtype:
        return one.type.name.endswith(_NAMES_THAT_SAY_NOTHING)
    if one.args:
        return all(map(_of_no_one, map(get_proper_type, one.args)))
    return not _SAYS_NOTHING_OF_ANYONE.isdisjoint(_bases(one))


def _no_key(one: ProperType) -> bool:
    return _of_no_one(one) or (
        isinstance(one, Instance) and not one.type.is_newtype and not _TEXT.isdisjoint(_bases(one))
    )


def _bases(one: Instance) -> AbstractSet[str]:
    return {base.fullname for base in one.type.mro}


def _made_into_text(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.FormattedValue(value=shown) | ast.Call(func=ast.Name(id="str" | "repr" | "format"), args=[shown, *_]):
            pass
        case _:
            return
    for one in values_in(held) if (held := file.type_of(shown)) is not None else ():
        bases = _bases(one) if isinstance(one, Instance) else set[str]()
        holds_many = not bases.isdisjoint(_HOLDS_MANY) and bases.isdisjoint(_TEXT)
        if isinstance(one, Instance) and (holds_many or is_a_record(one.type)):
            mend = (
                "Send it with key_header()" if one.type.fullname == _KEY else "Name the one part of it that is wanted"
            )
            says = (
                f"{ast.unparse(shown)} is a {called(one)}, and as text it tells all that it holds, to a log or to a person. "
                f"{mend}"
            )
            yield _breach("logs", file, shown, says=says)
        if _A_FAILURE in bases and not _is_told_on(file, node):
            says = (
                f"{ast.unparse(shown)} is what a failure says, in a supplier's words, and here it becomes ours, for anyone to "
                "read. Log it with .exception(), and say in our own words what a person can do"
            )
            yield _breach("logs", file, shown, says=says)


def _is_told_on(file: TypedFile, node: ast.AST) -> bool:
    return any(
        isinstance(outer, ast.Raise | ast.Compare)
        or (isinstance(outer, ast.Call) and (is_a_log(file, outer) or never_returns(file, outer.func)))
        or (isinstance(outer, ast.Call) and ast.unparse(outer.func) == "print")
        for outer in file.around(node)
    )


def _cut_out_of_an_answer(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    if not isinstance(node, ast.Attribute) or not _is_as_a_supplier_said(file, node) or file.module == _WEB:
        return
    match file.holders[node]:
        case ast.Compare(ops=[ast.In() | ast.NotIn()]):
            pass
        case ast.Call() as asked if isinstance(file.holders[asked], ast.Raise):
            pass
        case _:
            says = (
                f"{ast.unparse(node)} is as a supplier said it, and this takes it apart by hand. Read it into a record with "
                "read_answer(), which says what is missing"
            )
            yield _breach("outside", file, node, says=says)


def _is_as_a_supplier_said(file: TypedFile, node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr in _AS_IT_CAME
        and (ast.unparse(node.value).endswith("response") or any(map(_is_an_answer, file.classes_of(node.value))))
    )


def _is_an_answer(made: TypeInfo) -> bool:
    return made.fullname.endswith(_ANSWER)


def _breach(rule: str, file: TypedFile, at: ast.expr, *, says: str) -> Breach:
    return Breach(rule, file.path, at.lineno, f"{file.module}: {ast.unparse(at)}", says)
