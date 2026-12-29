import ast
import re
from collections.abc import Iterator, Mapping, Sequence

from lint.python_shapes import constants_of
from lint.typed import TypedFile, is_a_constant

FEWEST_WORDS_THAT_TELL = 2
_MAKES_ITS_OWN = frozenset({"bytes", "dict", "float", "frozenset", "int", "list", "set", "str", "tuple"})
_LETTERS = re.compile(r"[^\W\d_]{2,}")


def settled(file: TypedFile, given: ast.expr) -> bool:
    match given:
        case ast.Constant():
            return True
        case ast.Name(id=name):
            return is_a_constant(name)
        case ast.Attribute(value=held):
            return bool(file.classes_said(held)) or settled(file, held)
        case ast.UnaryOp(operand=one):
            return settled(file, one)
        case ast.BinOp(left=one, right=other):
            return settled(file, one) and settled(file, other)
        case ast.List(elts=held) | ast.Tuple(elts=held) | ast.Set(elts=held):
            return all(settled(file, each) for each in held)
        case ast.Dict(keys=keys, values=values):
            return all(settled(file, each) for each in (*keys, *values) if each is not None)
        case ast.JoinedStr(values=parts):
            return all(settled(file, part) for part in parts)
        case ast.FormattedValue(value=one) | ast.Starred(value=one):
            return settled(file, one)
        case ast.Call(func=asked, args=args, keywords=keywords):
            is_ours = file.asked(asked).startswith("voicewell.")
            is_made = isinstance(asked, ast.Name) and asked.id in _MAKES_ITS_OWN
            of_a_constant = isinstance(asked, ast.Attribute) and settled(file, asked)
            only_constants = all(settled(file, each) for each in (*args, *(named.value for named in keywords)))
            return only_constants and not is_ours and (is_made or of_a_constant or bool(file.classes_said(asked)))
        case _:
            return False


def constants_named(files: Sequence[TypedFile]) -> dict[str, ast.expr]:
    return {f"{file.module}.{name}": value for file in files for name, _, value in constants_of(file.tree)}


def says_there_is_none(file: TypedFile, given: ast.expr, named: Mapping[str, ast.expr]) -> bool:
    if isinstance(given, ast.Constant) and (given.value is None or isinstance(given.value, bool)):
        return True
    wholes = [given, *(named[name] for node in ast.walk(given) if (name := _constant_in(file, node)) in named)]
    return any(len(_LETTERS.findall(words)) >= FEWEST_WORDS_THAT_TELL for whole in wholes for words in texts_in(whole))


def _constant_in(file: TypedFile, node: ast.AST) -> str:
    return file.full_name(node) if isinstance(node, ast.Name | ast.Attribute) else ""


def texts_in(given: ast.AST) -> Iterator[str]:
    for node in ast.walk(given):
        if isinstance(node, ast.JoinedStr):
            yield " ".join(str(each.value) for each in node.values if isinstance(each, ast.Constant))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value
