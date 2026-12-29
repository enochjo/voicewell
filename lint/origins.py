import ast
from collections.abc import Iterable, Iterator, Sequence

from lint.typed import AnyFunction, TypedFile

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_HANDS_ON = frozenset(
    {"get", "items", "keys", "setdefault", "values", "pop", "popleft", "popitem", "enumerate", "reversed"}
)
_COPIES_WHAT_HOLDS_THEM = frozenset({"iter", "list", "set", "sorted", "tuple"})


class Origins:
    def __init__(self, file: TypedFile) -> None:
        self._file = file

    def is_itself(self, owner: ast.expr) -> bool:
        if not isinstance(owner, ast.Name):
            return False
        for outer in self._file.around(owner):
            if isinstance(outer, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) and owner.id in _inputs(outer):
                return self._is_a_method(outer) and _inputs(outer)[0] == owner.id
        return False

    def _is_a_method(self, function: AnyFunction) -> bool:
        if isinstance(function, ast.Lambda) or not isinstance(self._file.holders.get(function), ast.ClassDef):
            return False
        return not {"staticmethod", "classmethod"} & {ast.unparse(mark) for mark in function.decorator_list}

    def comes_from(self, held: ast.expr, met: frozenset[ast.expr]) -> Iterator[tuple[ast.expr, str]]:
        if held in met:
            return
        match held:
            case ast.Attribute(value=owner, attr=name):
                yield owner, name
            case ast.Call(func=ast.Name(id="getattr"), args=[owner, name, *_]):
                yield owner, ast.unparse(name)
            case ast.Name(id=name):
                yield from self._from_any(self._set_to(held, name), met | {held})
            case _:
                yield from self._from_any(_handed_on_from(held), met | {held})

    def _from_any(self, given: Iterable[ast.expr], met: frozenset[ast.expr]) -> Iterator[tuple[ast.expr, str]]:
        for each in given:
            yield from self.comes_from(each, met)

    def _set_to(self, used: ast.expr, name: str) -> Iterator[ast.expr]:
        for within in (*(outer for outer in self._file.around(used) if isinstance(outer, FUNCTIONS)), self._file.tree):
            found = [value for node in ast.walk(within) for value in _given_to(name, node)]
            if found:
                yield from found
                return


def _given_to(name: str, node: ast.AST) -> Iterator[ast.expr]:
    match node:
        case ast.Assign(targets=targets, value=value):
            yield from (from_ for target in targets for from_ in _matched(name, target, given=value))
        case (
            ast.AnnAssign(target=ast.Name(id=set_), value=ast.expr() as value)
            | ast.NamedExpr(target=ast.Name(id=set_), value=value)
            | ast.withitem(optional_vars=ast.Name(id=set_), context_expr=value)
        ) if set_ == name:
            yield value
        case (
            ast.For(target=target, iter=value)
            | ast.AsyncFor(target=target, iter=value)
            | ast.comprehension(target=target, iter=value)
        ) if name in {part.id for part in ast.walk(target) if isinstance(part, ast.Name)}:
            yield _looped_over(value)
        case _:
            pass


def _looped_over(value: ast.expr) -> ast.expr:
    match value:
        case ast.Call(func=ast.Name(id=copies), args=[inner, *_]) if copies in _COPIES_WHAT_HOLDS_THEM:
            return _looped_over(inner)
        case _:
            return value


def _handed_on_from(held: ast.expr) -> Sequence[ast.expr]:
    match held:
        case ast.Call(func=ast.Name(id=name), args=[inner, *_]) | ast.Call(func=ast.Attribute(value=inner, attr=name)):
            return [inner] if name in _HANDS_ON else []
        case ast.Subscript(value=inner) | ast.NamedExpr(value=inner) | ast.Starred(value=inner):
            return [inner]
        case ast.IfExp(body=one, orelse=other):
            return [one, other]
        case ast.BoolOp(values=values):
            return values
        case _:
            return []


def _matched(name: str, target: ast.expr, *, given: ast.expr) -> Iterator[ast.expr]:
    match target, given:
        case ast.Name(id=set_), _ if set_ == name:
            yield given
        case ((ast.Tuple(elts=targets) | ast.List(elts=targets)), (ast.Tuple(elts=values) | ast.List(elts=values))):
            for one, its in zip(targets, values, strict=False):
                yield from _matched(name, one, given=its)
        case _:
            pass


def _inputs(function: AnyFunction) -> list[str]:
    given = function.args
    rest = [each for each in (given.vararg, given.kwarg) if each is not None]
    return [each.arg for each in (*given.posonlyargs, *given.args, *given.kwonlyargs, *rest)]
