import ast
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from pathlib import PurePath

from mypy.types import Instance

from lint.breach import Breach
from lint.typed import TypedFile
from lint.unions import Classes

_REFUSES = frozenset({"assert_never", "typing.assert_never", "sys.exit"})
_SAYS = (
    "This treats every kind it doesn't name alike, so one added later is taken in without a word. Name each, and end with "
    "assert_never, or raise"
)
_SYNTAX = "ast."
_FEWEST_TOLD_APART = 2
_LEAVES = (ast.Return, ast.Raise, ast.Continue, ast.Break)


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
            if isinstance(node, ast.IfExp):
                yield from _too_few_named(file, node.lineno, [*_asked_in_turn(node)], classes=classes)
            for block in (block for _, block in ast.iter_fields(node) if isinstance(block, list)):
                yield from _told_apart_in(file, block, classes)


def _told_apart_in(file: TypedFile, block: Sequence[ast.AST], classes: Classes) -> Iterator[Breach]:
    asked: dict[str, list[ast.expr]] = {}
    for step in block:
        if not isinstance(step, ast.If):
            asked.clear()
            continue
        goes_on = False
        branch: ast.stmt | None = step
        while isinstance(branch, ast.If):
            for subject in _asks_what_it_is(branch.test):
                asked.setdefault(ast.unparse(subject), []).append(subject)
            goes_on = goes_on or not isinstance(branch.body[-1], _LEAVES)
            branch = branch.orelse[0] if len(branch.orelse) == 1 else None
        for subjects in asked.values():
            yield from _too_few_named(file, step.lineno, subjects, classes=classes)
        if goes_on:
            asked.clear()


def _asks_what_it_is(test: ast.expr) -> Iterator[ast.expr]:
    match test:
        case ast.Compare(left=ast.Call(func=ast.Name(id="type"), args=[subject])):
            yield subject
        case ast.Call(func=ast.Name(id="isinstance"), args=[subject, _]):
            yield subject
        case ast.BoolOp(values=[first, *_]) | ast.UnaryOp(operand=first):
            yield from _asks_what_it_is(first)
        case _:
            pass


def _asked_in_turn(choice: ast.expr) -> Iterator[ast.expr]:
    while isinstance(choice, ast.IfExp):
        yield from _asks_what_it_is(choice.test)
        choice = choice.orelse


def _too_few_named(file: TypedFile, line: int, subjects: Sequence[ast.expr], *, classes: Classes) -> Iterator[Breach]:
    name = ast.unparse(subjects[0]) if subjects else ""
    held = file.type_of(subjects[0]) if subjects else None
    kinds = frozenset[str]() if held is None else classes.one_of(held)
    asked = [subject for subject in subjects if ast.unparse(subject) == name]
    if len(asked) >= _FEWEST_TOLD_APART and len(kinds) > _FEWEST_TOLD_APART:
        says = f"These ifs tell apart some kinds of {name}, and one added later falls through. Match on it, naming each"
        yield Breach("cases", file.path, line, f"{file.module}: {name}", says)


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
