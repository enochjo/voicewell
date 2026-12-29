import ast
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from pathlib import PurePath

from mypy.types import Instance, LiteralType, TypeType

from lint.breach import Breach
from lint.origins import given_to
from lint.rules import stands_in
from lint.typed import FUNCTIONS, TypedFile, values_in
from lint.unions import Classes

_REFUSES = frozenset({"assert_never", "typing.assert_never", "sys.exit"})
_SAYS = (
    "This treats every kind it doesn't name alike, so one added later is taken in without a word. Name each, and end with "
    "assert_never, or raise"
)
_TAKES_THE_REST = (
    "{} may be any of {}, and this names some and takes the rest as one, so one added later is taken in without a word. "
    "Match on it, naming each"
)
_SYNTAX = "ast."
_FEWEST_TOLD_APART = 2
LEAVES = (ast.Return, ast.Raise, ast.Continue, ast.Break)


def catch_alls(python: Mapping[PurePath, str]) -> Iterator[Breach]:
    for path, body in python.items():
        nodes = list(ast.walk(ast.parse(body)))
        caught = [inner for node in nodes if isinstance(node, ast.Try) for inner in _whose_refusal_is_caught(node)]
        for match in (node for node in nodes if isinstance(node, ast.Match)):
            named = {name for case in match.cases for name in _classes(case.pattern)}
            if any(name.startswith(_SYNTAX) for name in named) and path.parts[0] != "src":
                continue
            is_caught = any(match is inner for inner in caught)
            for case in match.cases:
                if _takes_anything(case.pattern) and (is_caught or not _only_refuses(case.body)):
                    yield Breach("cases", path, case.pattern.lineno, str(path), _SAYS)


def _whose_refusal_is_caught(attempt: ast.Try) -> Iterator[ast.AST]:
    if any(not isinstance(handler.body[-1], ast.Raise) for handler in attempt.handlers):
        yield from (inner for step in attempt.body for inner in ast.walk(step))


def _classes(pattern: ast.pattern) -> Iterator[str]:
    return (ast.unparse(node.cls) for node in ast.walk(pattern) if isinstance(node, ast.MatchClass))


def _takes_anything(pattern: ast.pattern) -> bool:
    match pattern:
        case ast.MatchAs(pattern=None):
            return True
        case ast.MatchAs(pattern=ast.pattern() as inner):
            return _takes_anything(inner)
        case ast.MatchOr(patterns=patterns):
            return any(map(_takes_anything, patterns))
        case ast.MatchClass(cls=ast.Name(id="object")):
            return True
        case _:
            return False


def _only_refuses(body: Sequence[ast.stmt]) -> bool:
    leaves = (ast.Return, ast.Break, ast.Continue, ast.Yield, ast.YieldFrom)
    if any(isinstance(node, leaves) for each in body for node in ast.walk(each)):
        return False
    match body[-1]:
        case ast.Raise():
            return True
        case ast.Expr(value=ast.Call(func=asked)):
            return ast.unparse(asked) in _REFUSES
        case _:
            return False


def kinds_told_apart_by_ifs(classes: Classes) -> Iterator[Breach]:
    for file in classes.files:
        for node in file.nodes:
            if isinstance(node, ast.Match):
                yield from _named_by_what_all_are(file, node)
            if not stands_in(file.path):
                yield from _looked_up_by_kind(file, node)
                yield from _held_against_a_word(file, node)
                if isinstance(node, ast.Return) and node.value is not None and not isinstance(node.value, ast.IfExp):
                    asked = [*_asks_what_it_is(file, node.value)]
                    yield from _too_few_named(file, node.lineno, asked, classes=classes, fewest=1)
            if isinstance(node, ast.IfExp):
                fewest = _FEWEST_TOLD_APART if stands_in(file.path) else 1
                yield from _too_few_named(
                    file, node.lineno, [*_asked_in_turn(file, node)], classes=classes, fewest=fewest
                )
            for block in (block for _, block in ast.iter_fields(node) if isinstance(block, list)):
                yield from _told_apart_in(file, block, classes)


def _told_apart_in(file: TypedFile, block: Sequence[ast.AST], classes: Classes) -> Iterator[Breach]:
    asked: dict[str, list[ast.expr]] = {}
    for place, step in enumerate(block, 1):
        if not isinstance(step, ast.stmt):
            return
        if not isinstance(step, ast.If):
            changed = {ast.unparse(node) for node in ast.walk(step) if _is_set(node)}
            asked = {name: subjects for name, subjects in asked.items() if name not in changed}
            continue
        ways = list(_ways_through(step))
        for test in (each.test for each in ways):
            for subject in _asks_what_it_is(file, test):
                asked.setdefault(ast.unparse(subject), []).append(subject)
        goes_on = any(not isinstance(way.body[-1], LEAVES) for way in ways)
        does_the_rest = bool(ways[-1].orelse) or (not goes_on and place < len(block))
        for subjects in asked.values():
            fewest = 1 if does_the_rest and not stands_in(file.path) else _FEWEST_TOLD_APART
            yield from _too_few_named(file, step.lineno, subjects, classes=classes, fewest=fewest)
        if goes_on:
            asked.clear()


def _ways_through(step: ast.If) -> Iterator[ast.If]:
    yield step
    for each in step.orelse:
        if isinstance(each, ast.If):
            yield from _ways_through(each)


def _held_against_a_word(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    sides = [node.left, *node.comparators] if isinstance(node, ast.Compare) else []
    each = [
        one for side in sides for one in (side.elts if isinstance(side, ast.Tuple | ast.Set | ast.List) else [side])
    ]
    if any(isinstance(one, ast.Constant) and isinstance(one.value, str) for one in each):
        for one in each:
            held = None if isinstance(one, ast.Constant) else file.type_of(one)
            words = [] if held is None else [value for value in values_in(held) if isinstance(value, LiteralType)]
            if len(words) > _FEWEST_TOLD_APART:
                name = ast.unparse(one)
                yield Breach(
                    "cases", file.path, one.lineno, f"{file.module}: {name}", _TAKES_THE_REST.format(name, len(words))
                )


def _is_set(node: ast.AST) -> bool:
    return isinstance(node, ast.Name | ast.Attribute) and isinstance(node.ctx, ast.Store)


def _looked_up_by_kind(file: TypedFile, node: ast.AST) -> Iterator[Breach]:
    match node:
        case ast.Call(func=ast.Attribute(attr="get" | "pop" | "setdefault"), args=[key, *_]):
            is_by_kind = _is_a_kind(file, key)
        case ast.Subscript(value=held, slice=key, ctx=ast.Load()) if _gives_something_for_any(file, held):
            is_by_kind = _is_a_kind(file, key)
        case ast.Name(id="singledispatch" | "singledispatchmethod") | ast.Attribute(attr="singledispatch"):
            says = (
                "This answers for any kind it has no word for, so one added later is missed. Match on it, naming each"
            )
            yield Breach("cases", file.path, node.lineno, file.module, says)
            return
        case ast.Compare(left=key, ops=[ast.In() | ast.NotIn()]):
            is_by_kind = _asks_its_class(key)
        case _:
            return
    if is_by_kind:
        says = f"This looks up {ast.unparse(key)} and goes on without it, so a kind added later is missed. Match on it, naming each"
        yield Breach("cases", file.path, key.lineno, f"{file.module}: {ast.unparse(key)}", says)


def _gives_something_for_any(file: TypedFile, held: ast.expr) -> bool:
    return any(made.fullname == "collections.defaultdict" for made in file.classes_of(held))


def _asks_its_class(key: ast.expr) -> bool:
    asked = (node for node in ast.walk(key) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name))
    return any(isinstance(call.func, ast.Name) and call.func.id in {"type", "kind_of"} for call in asked)


def _is_a_kind(file: TypedFile, key: ast.expr) -> bool:
    held = file.type_of(key)
    if held is None or isinstance(key, ast.Constant):
        return False
    values = list(values_in(held))
    words = [value for value in values if isinstance(value, LiteralType)]
    is_named = any(isinstance(value, Instance) and value.type.is_enum for value in values)
    return _asks_its_class(key) or len(words) > 1 or is_named or any(isinstance(value, TypeType) for value in values)


def _asks_what_it_is(file: TypedFile, test: ast.expr) -> Iterator[ast.expr]:
    match test:
        case ast.Compare(left=ast.Call(func=ast.Name(id="type"), args=[subject])):
            yield subject
        case ast.Compare(left=ast.Attribute(value=inner, attr="__name__" | "__qualname__")):
            yield from _asks_what_it_is(file, inner)
        case (
            ast.Call(func=ast.Name(id="isinstance"), args=[subject, _])
            | ast.Call(func=ast.Name(id="type"), args=[subject])
        ):
            yield subject
        case ast.BoolOp(values=values):
            yield from (subject for value in values for subject in _asks_what_it_is(file, value))
        case ast.UnaryOp(operand=inner):
            yield from _asks_what_it_is(file, inner)
        case ast.Name(id=name):
            within = next((each for each in file.around(test) if isinstance(each, FUNCTIONS)), file.tree)
            for value in (each for node in ast.walk(within) for each in given_to(name, node)):
                yield from () if isinstance(value, ast.Name) else _asks_what_it_is(file, value)
        case _:
            pass


def _asked_in_turn(file: TypedFile, choice: ast.expr) -> Iterator[ast.expr]:
    while isinstance(choice, ast.IfExp):
        yield from _asks_what_it_is(file, choice.test)
        choice = choice.orelse


def _too_few_named(
    file: TypedFile, line: int, subjects: Sequence[ast.expr], *, classes: Classes, fewest: int
) -> Iterator[Breach]:
    held = file.type_of(subjects[0]) if subjects else None
    if held is None:
        return
    name = ast.unparse(subjects[0])
    kinds = len(classes.one_of(held))
    asked = [subject for subject in subjects if ast.unparse(subject) == name]
    if len(asked) >= fewest and kinds > _FEWEST_TOLD_APART:
        yield Breach("cases", file.path, line, f"{file.module}: {name}", _TAKES_THE_REST.format(name, kinds))


def _named_by_what_all_are(file: TypedFile, match: ast.Match) -> Iterator[Breach]:
    held = file.type_of(match.subject)
    if not isinstance(held, Instance):
        return
    whole = {base.fullname for base in held.type.mro}
    for case in match.cases:
        pattern = case.pattern.pattern if isinstance(case.pattern, ast.MatchAs) else case.pattern
        for each in pattern.patterns if isinstance(pattern, ast.MatchOr) else [pattern]:
            is_bare = isinstance(each, ast.MatchClass) and not (each.patterns or each.kwd_patterns)
            if is_bare and _is_named(file, each, whole) and not _only_refuses(case.body):
                yield Breach("cases", file.path, case.pattern.lineno, file.module, _SAYS)


def _is_named(file: TypedFile, pattern: ast.pattern | None, whole: AbstractSet[str]) -> bool:
    return isinstance(pattern, ast.MatchClass) and any(
        made.fullname in whole for made in file.classes_said(pattern.cls)
    )
