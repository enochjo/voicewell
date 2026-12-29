import ast
import builtins
import itertools
import re
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass

from lint.breach import Breach
from lint.claims import ASKS_THE_DATABASE
from lint.rules import stands_in
from lint.typed import TypedFile

_FEWEST_WORDS_COPIED = 4
_FEWEST_LETTERS_OF_A_PIECE = 5
_LEAST_OF_A_COPY = 55
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_A_PIECE = re.compile(r"^[A-Z][a-z]+ $|^[\w-]+: $")
_LISTS = (ast.List, ast.Tuple, ast.Set)


@dataclass(frozen=True)
class _Said:
    text: str
    file: TypedFile
    line: int


@dataclass(frozen=True)
class _Stretch:
    file: TypedFile
    line: int
    last: int

    def meets(self, other: "_Stretch") -> bool:
        return self.file is other.file and self.line <= other.last and other.line <= self.last


def written_twice(files: Sequence[TypedFile]) -> Iterator[Breach]:
    held = [file for file in files if file.path.parts[0] == "scripts" or not stands_in(file.path)]
    yield from _texts(held)
    yield from _stretches(held)


def _texts(files: Sequence[TypedFile]) -> Iterator[Breach]:
    first = dict[str, _Said]()
    for file in files:
        for said in _said_in(file):
            kept = first.setdefault(said.text, said)
            is_copied = _is_told(said) or (_is_a_piece(said) and kept.file is not file)
            if is_copied and kept is not said:
                says = (
                    f"{kept.file.path}:{kept.line} says {said.text!r} too, so one can be mended and the other forgotten. Say it in one "
                    "place, a constant or a function that both use"
                )
                yield Breach("copies", file.path, said.line, f"{file.module}: {said.text}", says)


def _is_told(said: _Said) -> bool:
    is_sql = ASKS_THE_DATABASE.match(said.text) is not None
    return " " in said.text and not is_sql and len(_WORD.findall(said.text)) >= _FEWEST_WORDS_COPIED


def _is_a_piece(said: _Said) -> bool:
    return len(said.text) >= _FEWEST_LETTERS_OF_A_PIECE and _A_PIECE.search(said.text) is not None


def _said_in(file: TypedFile) -> Iterator[_Said]:
    for node in file.nodes:
        match node:
            case ast.JoinedStr(values=parts):
                pieces = [_text_of(part) for part in parts]
                yield _Said("".join(pieces), file, node.lineno)
                yield from (_Said(piece, file, node.lineno) for piece in pieces if _A_PIECE.search(piece))
            case ast.Constant(value=str(text)) if not isinstance(
                file.holders.get(node), ast.JoinedStr | ast.FormattedValue
            ):
                yield _Said(text, file, node.lineno)
            case _:
                pass


def _text_of(part: ast.expr) -> str:
    return str(part.value) if isinstance(part, ast.Constant) else "{}"


def _stretches(files: Sequence[TypedFile]) -> Iterator[Breach]:
    first = dict[str, _Stretch]()
    told = list[_Stretch]()
    for file in files:
        for whole, stretch in _every_stretch(file):
            kept = first.setdefault(whole, stretch)
            if not any(each.meets(stretch) for each in (kept, *told)):
                told.append(stretch)
                says = (
                    f"{kept.file.path}:{kept.line} does the same steps, whatever it calls things. Write them once, as a function that "
                    "both ask"
                )
                yield Breach("copies", file.path, stretch.line, f"{file.module}: {stretch.line}", says)


def _every_stretch(file: TypedFile) -> Iterator[tuple[str, _Stretch]]:
    known = {*vars(builtins), *(name for step in file.tree.body for name in _named_at_the_top(step))}
    for row in (row for node in file.nodes for row in _rows_of(node)):
        sizes = [sum(1 for _ in ast.walk(each)) for each in row]
        for begun in range(len(row)):
            so_far = list(itertools.accumulate(sizes[begun:]))
            ends = next((place for place, size in enumerate(so_far, begun + 1) if size >= _LEAST_OF_A_COPY), None)
            if ends is not None:
                some = row[begun:ends]
                yield (
                    _shape_of(some, known=known),
                    _Stretch(file, some[0].lineno, some[-1].end_lineno or some[-1].lineno),
                )


def _named_at_the_top(step: ast.stmt) -> list[str]:
    match step:
        case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) | ast.ClassDef(name=name):
            return [name]
        case ast.Import(names=names) | ast.ImportFrom(names=names):
            return [each.asname or each.name for each in names]
        case _:
            return [node.id for node in ast.walk(step) if isinstance(node, ast.Name)]


def _rows_of(node: ast.AST) -> Iterator[Sequence[ast.stmt] | Sequence[ast.expr]]:
    for _, held in ast.iter_fields(node):
        if isinstance(held, list) and held and all(isinstance(each, ast.stmt) for each in held):
            yield [each for each in held if not isinstance(each, ast.Import | ast.ImportFrom | ast.ClassDef)]
    if isinstance(node, _LISTS):
        yield node.elts


def _shape_of(some: Sequence[ast.AST], *, known: Collection[str]) -> str:
    called = dict[str, str]()
    written = list[str]()
    for each in some:
        for node in ast.walk(each):
            kind = type(node).__name__
            match node:
                case ast.Name(id=name) if name in known:
                    written.append(f"{kind} {name}")
                case ast.Name(id=name) | ast.arg(arg=name):
                    written.append(f"{kind} {called.setdefault(name, str(len(called)))}")
                case ast.Attribute(attr=name) | ast.keyword(arg=str(name)):
                    written.append(f"{kind} {name}")
                case ast.Constant(value=value):
                    written.append(f"{kind} {type(value).__name__}")
                case (
                    ast.FunctionDef() | ast.AsyncFunctionDef() | ast.expr() | ast.stmt() | ast.operator() | ast.cmpop()
                ):
                    written.append(kind)
                case _:
                    pass
    return " ".join(written)
