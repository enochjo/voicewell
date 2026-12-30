import ast
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from mypy.types import Instance, LiteralType, NoneType, Type, UnionType, get_proper_type

from lint.breach import Breach
from lint.constants import constants_named, says_there_is_none, settled
from lint.rules import is_test
from lint.typed import FUNCTIONS, TypedFile, is_text, values_in
from lint.unions import is_a_record

_BLANK_WHEN: Mapping[str, str] = {
    "builtins.str": "empty",
    "builtins.int": "0",
    "builtins.float": "0",
    "builtins.bytes": "empty",
}


@dataclass(frozen=True)
class _Held:
    blank: str | None
    may_be_none: bool


@dataclass(frozen=True)
class _Sought:
    about: ast.expr
    if_missing: bool


def blanks_for_nothing(files: Sequence[TypedFile]) -> Iterator[Breach]:
    named = constants_named(files)
    for file in files:
        for node in () if is_test(file.path) else file.nodes:
            for given in _given_for_nothing(file, node, named):
                says = (
                    f"What is missing here becomes {ast.unparse(given)}, as if it were known. Meet what is missing on its own: "
                    "a match or an if that does what is right then, or words that tell a person there is none"
                )
                yield _breach(file, given, what=ast.unparse(node), says=says)
            for given in _default_inside(file, node):
                says = (
                    f"{ast.unparse(given)} is worked out here for a caller who gave None, and nothing where it is called says "
                    "so. Take a value that is always there, and have each caller give its own"
                )
                yield _breach(file, given, what=ast.unparse(node), says=says)
            for shown in _shown_as_none(file, node):
                says = (
                    f"Where there is no {ast.unparse(shown)}, this tells a person None. Say in words that there is none"
                )
                yield _breach(file, shown, what=ast.unparse(shown), says=says)
            yield from _taken_for_missing(file, node)


def _shown_as_none(file: TypedFile, node: ast.AST) -> list[ast.expr]:
    match node:
        case ast.FormattedValue(value=shown) | ast.Call(func=ast.Name(id="str"), args=[shown]):
            return [shown] if _may_be_none(file.type_of(shown)) else []
        case _:
            return []


def _breach(file: TypedFile, at: ast.expr, *, what: str, says: str) -> Breach:
    return Breach("blanks", file.path, at.lineno, f"{file.module}: {what}", says)


def _given_for_nothing(file: TypedFile, node: ast.AST, named: Mapping[str, ast.expr]) -> Iterator[ast.expr]:
    for given in (*_defaults(file, node), *_instead(file, node)):
        if settled(file, given) and not says_there_is_none(file, given, named) and not _is_one_of_a_few(file, given):
            yield given
    match node:
        case ast.Call(func=ast.Attribute(value=held, attr="get"), args=[_, given]) if _is_by_name(file, held) and (
            _is_looked_up(file, given)
        ):
            yield given
        case _:
            pass


def _is_looked_up(file: TypedFile, given: ast.expr) -> bool:
    is_a_name = isinstance(given, ast.Attribute) and any(made.is_enum for made in file.classes_of(given))
    return is_a_name or (isinstance(given, ast.Subscript) and settled(file, given.value))


def _is_one_of_a_few(file: TypedFile, given: ast.expr) -> bool:
    held = file.type_of(given)
    return held is not None and any(
        isinstance(value, LiteralType)
        or (isinstance(value, Instance) and (value.type.is_enum or is_a_record(value.type)))
        for value in values_in(held)
    )


def _defaults(file: TypedFile, node: ast.AST) -> Sequence[ast.expr]:
    if not isinstance(node, ast.Call) or _is_only_looked_through(file, node):
        return []
    match node:
        case ast.Call(func=ast.Attribute(value=held, attr="get" | "pop"), args=[_, given]) if _is_by_name(file, held):
            return [given]
        case (
            ast.Call(func=ast.Name(id="getattr"), args=[_, _, given])
            | ast.Call(func=ast.Name(id="next"), args=[_, given])
        ):
            return [given]
        case ast.Call(func=ast.Name(id="max" | "min"), keywords=named):
            return [each.value for each in named if each.arg == "default"]
        case _:
            return []


def _is_by_name(file: TypedFile, held: ast.expr) -> bool:
    is_a_choice = isinstance(held, ast.Dict)
    return not is_a_choice and any(
        base.fullname == "typing.Mapping" for made in file.classes_of(held) for base in made.mro
    )


def _is_only_looked_through(file: TypedFile, node: ast.Call) -> bool:
    match file.holders.get(node):
        case ast.For(iter=over) | ast.comprehension(iter=over):
            return over is node
        case ast.Compare(ops=[ast.In() | ast.NotIn()]) | ast.BinOp() | ast.Attribute(attr="union") | ast.Starred():
            return True
        case _:
            return False


def _instead(file: TypedFile, node: ast.AST) -> Iterator[ast.expr]:
    match node:
        case ast.BoolOp(op=ast.Or(), values=[*asked, last]) if any(map(_may_be_none, map(file.type_of, asked))) or (
            isinstance(last, ast.List | ast.Tuple | ast.Set) and last.elts
        ):
            yield last
        case ast.IfExp(test=test, body=one, orelse=other):
            for sought in _asks_for_missing(test):
                arm, rest = (one, other) if sought.if_missing else (other, one)
                if _shows(rest, about=sought.about, alone=_is_empty(arm)):
                    yield arm
        case ast.If(test=test, body=body):
            for sought in _asks_for_missing(test):
                is_a_new_key = isinstance(test, ast.Compare) and isinstance(test.ops[0], ast.NotIn)
                yield from _set_instead(body, sought) if sought.if_missing and not is_a_new_key else ()
        case ast.match_case(
            pattern=ast.MatchSingleton(value=None),
            body=[*_, ast.Return(value=ast.expr() as given) | ast.Assign(value=given)],
        ):
            yield from () if _is_empty(given) else (given,)
        case _:
            pass


def _set_instead(body: Sequence[ast.stmt], asked: _Sought) -> Iterator[ast.expr]:
    for step in body:
        match step:
            case ast.Assign(targets=[target], value=given) if ast.unparse(target) == ast.unparse(asked.about):
                yield given
            case ast.Return(value=ast.expr() as given) if len(body) == 1 and not _is_empty(given):
                yield given
            case _:
                pass


def _shows(rest: ast.expr, *, about: ast.expr, alone: bool) -> bool:
    sought = ast.unparse(about)
    if ast.unparse(rest) == sought:
        return True
    match rest:
        case ast.Call(func=asked, args=args) if not alone:
            return any(_shows(each, about=about, alone=False) for each in (asked, *args))
        case ast.Attribute(value=held) | ast.Subscript(value=held) if not alone:
            return _shows(held, about=about, alone=False)
        case _:
            return False


def _is_empty(given: ast.expr) -> bool:
    match given:
        case ast.Tuple(elts=held) | ast.List(elts=held) | ast.Dict(keys=held):
            return not held
        case ast.Call(func=ast.Name(), args=[], keywords=[]):
            return True
        case _:
            return False


def _asks_for_missing(test: ast.expr) -> Iterator[_Sought]:
    match test:
        case ast.Compare(left=about, ops=[ast.Is() | ast.IsNot() as does], comparators=[ast.Constant(value=None)]):
            named = about.target if isinstance(about, ast.NamedExpr) else about
            yield _Sought(named, isinstance(does, ast.Is))
        case ast.Compare(left=key, ops=[ast.In() | ast.NotIn() as does], comparators=[held]):
            yield _Sought(ast.Subscript(value=held, slice=key, ctx=ast.Load()), if_missing=isinstance(does, ast.NotIn))
        case ast.UnaryOp(op=ast.Not(), operand=about):
            yield from (_Sought(each.about, not each.if_missing) for each in _asks_for_missing(about))
        case ast.Name() | ast.Attribute():
            yield _Sought(test, if_missing=False)
        case ast.BoolOp(op=ast.Or(), values=values):
            yield from (each for value in values for each in _asks_for_missing(value) if each.if_missing)
        case _:
            pass


def _default_inside(file: TypedFile, node: ast.AST) -> Iterator[ast.expr]:
    if not isinstance(node, ast.If | ast.IfExp | ast.BoolOp):
        return
    function = next((each for each in file.around(node) if isinstance(each, FUNCTIONS)), None)
    if function is None:
        return
    inputs = {each.arg for each in (*function.args.args, *function.args.kwonlyargs)}
    match node:
        case ast.BoolOp(op=ast.Or(), values=[ast.Name(id=name), *_, last]) if name in inputs and _may_be_none(
            file.type_of(node.values[0])
        ):
            yield from () if settled(file, last) else (last,)
        case ast.IfExp(test=test, body=one, orelse=other):
            for asked in _asks_for_missing(test):
                arm, rest = (one, other) if asked.if_missing else (other, one)
                is_the_input = isinstance(rest, ast.Name) and rest.id in inputs and ast.unparse(asked.about) == rest.id
                if is_the_input and not settled(file, arm) and not isinstance(arm, ast.JoinedStr):
                    yield arm
        case ast.If(test=test, body=[ast.Assign(targets=[ast.Name(id=name)], value=given)]) if name in inputs:
            for asked in _asks_for_missing(test):
                if ast.unparse(asked.about) == name and asked.if_missing and not settled(file, given):
                    yield given
        case _:
            pass


def _may_be_none(held: Type | None) -> bool:
    return _blank_of(held).may_be_none


def _taken_for_missing(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.BoolOp(op=ast.Or(), values=[ast.Call(func=function) as first, *_]) if is_text(
            file.type_of(first)
        ) and file.asked(function).startswith("voicewell."):
            says = f"{ast.unparse(first)} says there is none by being empty. Have it give None, and compare with that"
            yield _breach(file, first, what=ast.unparse(node), says=says)
        case ast.Compare(left=side, comparators=others) if any(ast.unparse(each) == "-1" for each in (side, *others)):
            says = (
                "-1 stands for something here, and only a reader of both sides knows what. Say it with None or a record"
            )
            yield _breach(file, side, what=ast.unparse(node), says=says)
        case _:
            pass
    for asked in _asked_if_true(node):
        held, what = _blank_of(file.type_of(asked)), ast.unparse(asked)
        if held.blank is None:
            continue
        if held.may_be_none:
            says = (
                f"This takes {what} for missing when it is {held.blank} too. Ask `is None` for what is missing, and == for what "
                f"is {held.blank}, whichever of the two you mean"
            )
            yield _breach(file, asked, what=what, says=says)
        elif held.blank == _BLANK_WHEN["builtins.str"] and isinstance(asked, ast.Attribute) and _is_ours(file, asked):
            says = f"{what} says there is none by being {held.blank}, and no type reminds a reader. Give it None"
            yield _breach(file, asked, what=what, says=says)


def _asked_if_true(node: ast.AST) -> Sequence[ast.expr]:
    match node:
        case ast.If(test=test) | ast.While(test=test) | ast.IfExp(test=test) | ast.Assert(test=test):
            return _parts(test)
        case ast.UnaryOp(op=ast.Not(), operand=test) | ast.Call(func=ast.Name(id="bool"), args=[test]):
            return _parts(test)
        case ast.comprehension(ifs=tests) | ast.BoolOp(values=[*tests, _]):
            return [part for test in tests for part in _parts(test)]
        case ast.Compare(left=one, ops=[ast.Eq() | ast.NotEq()], comparators=[ast.Constant(value="" | b"")]):
            return [one] if isinstance(one, ast.Attribute) else []
        case _:
            return []


def _parts(test: ast.expr) -> Sequence[ast.expr]:
    match test:
        case ast.Name() | ast.Attribute() | ast.Call():
            return [test]
        case ast.NamedExpr(value=value):
            return [value]
        case ast.BoolOp(values=[*_, last]):
            return _parts(last)
        case _:
            return []


def _blank_of(held: Type | None) -> _Held:
    if held is None:
        return _Held(None, may_be_none=False)
    found = get_proper_type(held)
    parts = [get_proper_type(each) for each in found.items] if isinstance(found, UnionType) else [found]
    blanks = [_BLANK_WHEN.get(_plain(each)) for each in parts if isinstance(each, Instance)]
    return _Held(next(filter(None, blanks), None), any(isinstance(each, NoneType) for each in parts))


def _plain(held: Instance) -> str:
    if held.type.fullname == "builtins.bool":
        return held.type.fullname
    return next((base.fullname for base in held.type.mro if base.fullname in _BLANK_WHEN), held.type.fullname)


def _is_ours(file: TypedFile, asked: ast.Attribute) -> bool:
    return any(owner.fullname.startswith("voicewell.") for owner in file.classes_of(asked.value))
