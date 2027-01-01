import ast
import html
import re
from collections.abc import Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import PurePath

_WORDS_IN_A_PHRASE = 3
_A_WORD = re.compile(r"[^\W\d_][^_]*")
_EDGES = re.compile(r"^\W+|\W+$")
_TAG = re.compile(r"<[^>]+>")
_IN_TYPESCRIPT = re.compile(r'"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`|>([^<>{}]*[^\W\d_][^<>{}]*)<')
_FILLED_IN = re.compile(r"\$\{[^{}]*\}")
_EXPECTS = re.compile(r"\bexpect\(.*?;$", re.DOTALL | re.MULTILINE)
_HOLE = " {} "


@dataclass(frozen=True)
class _Quoted:
    line: int
    text: str
    expected: bool


def wordings_expected(tests: Mapping[PurePath, str], *, source: Mapping[PurePath, str]) -> Iterator[str]:
    said = {phrase: path for path, body in source.items() for text in _texts(path, body) for phrase in _phrases(text)}
    for path, body in tests.items():
        quoted = list(_in_python(body) if path.suffix == ".py" else _in_typescript(body))
        given = [" ".join(_words(each.text)) for each in quoted if not each.expected]
        for each in (each for each in quoted if each.expected):
            phrase = next((phrase for phrase in _phrases(each.text) if phrase in said), None)
            if phrase is not None and not any(" ".join(_words(each.text)) in text for text in given):
                yield (
                    f'{path}:{each.line}: wording: {said[phrase]} says "{" ".join(phrase)}" too, so a better sentence '
                    "there breaks this test. Check what the reader must learn, such as a name, a number or a kind of answer"
                )


def _words(text: str) -> list[str]:
    return [_EDGES.sub("", each).lower() for each in text.split()]


def _phrases(text: str) -> Iterator[tuple[str, ...]]:
    words = _words(text)
    for start in range(len(words) - _WORDS_IN_A_PHRASE + 1):
        phrase = words[start : start + _WORDS_IN_A_PHRASE]
        if all(map(_A_WORD.fullmatch, phrase)):
            yield tuple(phrase)


def _texts(path: PurePath, body: str) -> Iterator[str]:
    match path.suffix:
        case ".py":
            yield from (each.text for each in _in_python(body))
        case ".html":
            yield html.unescape(_TAG.sub(" ", body))
        case _:
            yield from (each.text for each in _in_typescript(body))


def _in_typescript(body: str) -> Iterator[_Quoted]:
    checks = [range(*check.span()) for check in _EXPECTS.finditer(body)]
    for one in _IN_TYPESCRIPT.finditer(body):
        text, at = _FILLED_IN.sub(_HOLE, one[one.lastindex or 0]), one.start()
        yield _Quoted(body.count("\n", 0, at) + 1, text, expected=any(at in check for check in checks))


def _in_python(body: str) -> Iterator[_Quoted]:
    tree = ast.parse(body)
    checked = {id(quoted) for check in _checks(tree) for quoted in _quoted(check)}
    for quoted in _quoted(tree):
        yield _Quoted(quoted.lineno, _text(quoted), expected=id(quoted) in checked)


def _checks(tree: ast.AST) -> Iterator[ast.expr]:
    for node in ast.walk(tree):
        match node:
            case ast.Assert(test=check) | ast.keyword(arg="match", value=check):
                yield check
            case (
                ast.FunctionDef(decorator_list=marks, body=steps)
                | ast.AsyncFunctionDef(decorator_list=marks, body=steps)
            ) if marks:
                inside = [each for step in steps for check in _checks(step) for each in ast.walk(check)]
                named = {each.id for each in inside if isinstance(each, ast.Name)}
                for mark in marks:
                    yield from _rows_checked(mark, named)
            case _:
                pass


def _rows_checked(mark: ast.expr, named: AbstractSet[str]) -> Iterator[ast.expr]:
    match mark:
        case ast.Call(func=ast.Attribute(attr="parametrize"), args=[ast.Constant(value=name), ast.List(elts=rows)]):
            yield from (row for row in rows if name in named)
        case ast.Call(func=ast.Attribute(attr="parametrize"), args=[ast.Tuple(elts=names), ast.List(elts=rows)]):
            places = [at for at, name in enumerate(names) if isinstance(name, ast.Constant) and name.value in named]
            yield from (row.elts[at] for row in rows if isinstance(row, ast.Tuple) for at in places)
        case _:
            pass


def _quoted(tree: ast.AST) -> Iterator[ast.JoinedStr | ast.Constant]:
    match tree:
        case ast.JoinedStr() | ast.Constant(value=str()):
            yield tree
        case _:
            for inner in ast.iter_child_nodes(tree):
                yield from _quoted(inner)


def _text(quoted: ast.JoinedStr | ast.Constant) -> str:
    if isinstance(quoted, ast.Constant):
        return str(quoted.value)
    return "".join(str(each.value) if isinstance(each, ast.Constant) else _HOLE for each in quoted.values)
