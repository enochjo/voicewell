import ast
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from lint.breach import Breach
from lint.changeable import CHANGES
from lint.origins import Origins
from lint.rules import stands_in
from lint.typed import FUNCTIONS, Function, TypedFile, functions_of, holds_changeable, is_called
from lint.unions import is_a_record

_TAKES_OUT = frozenset(
    {
        *("clear", "difference_update", "discard", "heappop", "intersection_update", "pop", "popitem", "popleft"),
        *("remove", "reverse", "sort"),
    }
)
_CHANGES_FROM_OUTSIDE = frozenset({"bisect", "heapq"})
_HOLDS_SEVERAL = frozenset({"deque", "dict", "list", "set"})
_LEAVES_LESS = (ast.Sub, ast.BitAnd)


@dataclass(frozen=True)
class _Store:
    fact: str
    method: str
    line: int


def facts_with_two_keepers(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        if file.path.parts[0] != "src" or stands_in(file.path):
            continue
        origins = Origins(file)
        for keeper in (node for node in file.nodes if isinstance(node, ast.ClassDef)):
            if keeper.lineno in file.classes and not is_a_record(file.classes[keeper.lineno]):
                yield from _stored_twice(file, keeper, dict.fromkeys(_stores(file, keeper, origins)))
        yield from _changed_by_others(file)
        yield from _ways_to_change_handed_on(file)


def _stored_twice(file: TypedFile, keeper: ast.ClassDef, stores: Iterable[_Store]) -> Iterator[Breach]:
    given, first = _given_when_made(keeper), dict[str, str]()
    for store in stores:
        by = first.setdefault(store.fact, store.method)
        if store.fact in given:
            says = (
                f"{keeper.name} is given its {store.fact} when it is made, and this puts another in its place. Keep what "
                "it was given, and hold what changes apart"
            )
        elif by != store.method:
            says = (
                f"{by} puts what {keeper.name} keeps in {store.fact} already, and this is a second way in. Tell that "
                "method what happened, and let it work out what to keep"
            )
        else:
            continue
        yield Breach("kept", file.path, store.line, f"{file.module}.{keeper.name}.{store.fact}", says)


def _stores(file: TypedFile, keeper: ast.ClassDef, origins: Origins) -> Iterator[_Store]:
    methods = [node for node in keeper.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]
    for method in methods:
        begins = method.name == "__init__"
        later = [method] if not begins else [each for each in ast.walk(method) if isinstance(each, FUNCTIONS)][1:]
        for stored in (each for one in later for node in ast.walk(one) for each in _stored_in(file, node)):
            for owner, fact in origins.comes_from(stored, frozenset()):
                if origins.is_itself(owner):
                    yield _Store(fact, method.name, stored.lineno)


def _stored_in(file: TypedFile, node: ast.AST) -> Iterator[ast.expr]:
    match node:
        case ast.Attribute(ctx=ast.Store()):
            yield node
        case ast.Subscript(value=held, ctx=ast.Store()):
            yield held
        case ast.AugAssign(target=ast.Name() as held, op=does) if not isinstance(does, _LEAVES_LESS):
            yield held
        case ast.Call(func=ast.Attribute(value=ast.Name(id=owner), attr=name), args=[held, *_]) if (
            owner in _CHANGES_FROM_OUTSIDE or (owner in _HOLDS_SEVERAL and name in CHANGES - _TAKES_OUT)
        ):
            yield held
        case ast.Call(func=ast.Attribute(value=held, attr=name)) if name in CHANGES - _TAKES_OUT:
            if (kept := file.type_of(held)) is not None and holds_changeable(kept):
                yield held
        case _:
            pass


def _given_when_made(keeper: ast.ClassDef) -> set[str]:
    given = set[str]()
    for method in keeper.body:
        if isinstance(method, ast.FunctionDef) and method.name == "__init__":
            inputs = _inputs(method)
            for one, value in (pair for node in ast.walk(method) for pair in _set_together(node)):
                if isinstance(one, ast.Attribute) and isinstance(value, ast.Name) and value.id in inputs:
                    given.add(one.attr)
    return given


def _set_together(node: ast.AST) -> Iterator[tuple[ast.expr, ast.expr]]:
    match node:
        case ast.Assign(targets=[ast.Tuple(elts=ones)], value=ast.Tuple(elts=values)):
            yield from zip(ones, values, strict=False)
        case ast.Assign(targets=[one], value=value) | ast.AnnAssign(target=one, value=ast.expr() as value):
            yield one, value
        case _:
            pass


def _inputs(function: Function) -> set[str]:
    return {each.arg for each in (*function.args.args, *function.args.kwonlyargs)}


def _changed_by_others(file: TypedFile) -> Iterator[Breach]:
    for function in functions_of(file):
        signature = file.signature(function)
        if signature is None or isinstance(function, ast.Lambda):
            continue
        named = zip(signature.arg_names, signature.arg_types, strict=True)
        lent = {name for name, kind in named if name is not None and holds_changeable(kind)}
        for node in ast.walk(function):
            for name, line, says in _done_to_what_is_lent(file, node):
                if name in lent:
                    yield Breach("kept", file.path, line, f"{file.module}.{function.name}.{name}", says)


def _done_to_what_is_lent(file: TypedFile, node: ast.AST) -> Iterator[tuple[str, int, str]]:
    match node:
        case ast.Assign(targets=[ast.Attribute()], value=ast.Name(id=name)):
            says = (
                f"Whoever gave {name} can still change it, so two keep one thing. Ask for a Sequence, a Mapping or an "
                "AbstractSet, and keep a copy"
            )
            yield name, node.lineno, says
        case _:
            for changed in (*_stored_in(file, node), *_taken_from(node)):
                if isinstance(changed, ast.Name):
                    says = f"This changes the {changed.id} it was handed, and its owner may not know. Give back what is new"
                    yield changed.id, changed.lineno, says


def _taken_from(node: ast.AST) -> Iterator[ast.expr]:
    match node:
        case ast.Subscript(value=held, ctx=ast.Del()):
            yield held
        case ast.Call(func=ast.Attribute(value=held, attr=name)) if name in _TAKES_OUT:
            yield held
        case _:
            pass


def _ways_to_change_handed_on(file: TypedFile) -> Iterator[Breach]:
    for node in file.nodes:
        if isinstance(node, ast.Attribute) and node.attr in CHANGES and not is_called(file, node):
            held = file.type_of(node.value)
            if held is not None and holds_changeable(held):
                what = ast.unparse(node.value)
                says = f"Whoever gets this can change {what} whenever they like. Offer a method that says what happened"
                yield Breach("kept", file.path, node.lineno, f"{file.module}: {ast.unparse(node)}", says)
