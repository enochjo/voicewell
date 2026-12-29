import ast
import re
from collections.abc import Iterator, Sequence

from mypy.types import Instance, LiteralType

from lint.breach import Breach
from lint.origins import given_to
from lint.rules import stands_in
from lint.typed import FUNCTIONS, TypedFile, is_a_constant, is_text, values_in
from lint.unions import is_as_a_supplier_says_it

_A_WORD = re.compile(r"[^\W\d_]{2,}(?:[ _-]?\w+)*")
_TELLS_BY_ITS_START = frozenset({"startswith", "endswith", "removeprefix"})


def states_told_in_words(files: Sequence[TypedFile]) -> Iterator[Breach]:
    yield from _told_in_codes(files)
    for file in files:
        for node in () if stands_in(file.path) else file.nodes:
            for subject, words in _held_against_words(file, node):
                is_ours = _is_ours(file, subject, frozenset()) and not _is_a_suppliers(file, subject)
                if words and _is_any_text(file, subject) and is_ours:
                    what = ast.unparse(subject)
                    says = (
                        f"{what} is told apart by the words {', '.join(map(repr, words))}, and its type is any text. Name "
                        "each word it may be with Literal, or make each a record"
                    )
                    yield Breach("states", file.path, subject.lineno, f"{file.module}: {what}", says)


def _is_a_suppliers(file: TypedFile, subject: ast.expr) -> bool:
    return isinstance(subject, ast.Attribute) and any(map(is_as_a_supplier_says_it, file.classes_of(subject.value)))


def _told_in_codes(files: Sequence[TypedFile]) -> Iterator[Breach]:
    codes: dict[str, set[int]] = {}
    for file in files:
        for node in () if stands_in(file.path) else file.nodes:
            match node:
                case ast.Compare(
                    left=ast.Attribute(value=owner, attr=name) as subject,
                    ops=[ast.Eq() | ast.NotEq()],
                    comparators=[ast.Constant(value=int() as code)],
                ) if not isinstance(code, bool) and _is_ours(file, subject, frozenset()):
                    whose = next(made.fullname for made in file.classes_of(owner))
                    met = codes.setdefault(f"{whose}.{name}", set())
                    met.add(code)
                    if len(met) > 1:
                        says = f"{ast.unparse(subject)} is told apart by the codes {', '.join(map(str, sorted(met)))}. Name each"
                        yield Breach("states", file.path, node.lineno, f"{file.module}: {ast.unparse(subject)}", says)
                case _:
                    pass


def _held_against_words(file: TypedFile, node: ast.AST) -> Iterator[tuple[ast.expr, Sequence[str]]]:
    match node:
        case ast.Compare(left=one, comparators=others):
            sides = [one, *others]
            words = [word for side in sides for word in (*_words_in(side), *_words_kept_as(file, side))]
            yield from ((side, words) for side in sides if not isinstance(side, ast.Constant))
        case ast.Match(subject=subject, cases=cases):
            named = [
                each.value for case in cases for each in ast.walk(case.pattern) if isinstance(each, ast.MatchValue)
            ]
            yield subject, [word for each in named for word in _words_in(each)]
        case ast.Call(func=ast.Attribute(value=subject, attr=how), args=[given, *_]) if how in _TELLS_BY_ITS_START:
            yield subject, _words_in(given)
        case ast.Subscript(value=ast.Dict(keys=keys), slice=subject):
            yield subject, [word for key in keys if key is not None for word in _words_in(key)]
        case _:
            pass


def _words_in(side: ast.expr) -> list[str]:
    held = side.elts if isinstance(side, ast.Tuple | ast.List | ast.Set) else [side]
    texts = [each.value for each in held if isinstance(each, ast.Constant) and isinstance(each.value, str)]
    return [text for text in texts if _A_WORD.fullmatch(text)]


def _words_kept_as(file: TypedFile, side: ast.expr) -> list[str]:
    if not isinstance(side, ast.Name) or not is_a_constant(side.id):
        return []
    return [word for node in file.tree.body for value in given_to(side.id, node) for word in _words_in(value)]


def _is_any_text(file: TypedFile, subject: ast.expr) -> bool:
    held = file.type_of(subject)
    if held is None or not is_text(held):
        return False
    values = list(values_in(held))
    return not any(
        isinstance(value, LiteralType) or (isinstance(value, Instance) and value.type.is_enum) for value in values
    )


def _is_ours(file: TypedFile, subject: ast.expr, met: frozenset[str]) -> bool:
    match subject:
        case ast.Attribute(value=owner):
            return any(made.fullname.startswith("voicewell.") for made in file.classes_of(owner))
        case (
            ast.Subscript(value=held)
            | ast.Call(func=ast.Attribute(value=held, attr="get" | "lower" | "strip" | "upper"))
        ):
            return _is_ours(file, held, met)
        case ast.Call(func=asked):
            return file.asked(asked).startswith("voicewell.")
        case ast.Name(id=name) if name not in met:
            within = next((each for each in file.around(subject) if isinstance(each, FUNCTIONS)), file.tree)
            is_handed_in = any(isinstance(node, ast.arg) and node.arg == name for node in ast.walk(within))
            given = [value for node in ast.walk(within) for value in given_to(name, node)]
            return (
                is_handed_in or any(map(_words_in, given)) or any(_is_ours(file, each, met | {name}) for each in given)
            )
        case _:
            return False
