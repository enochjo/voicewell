import ast
from collections.abc import Iterable, Iterator, Sequence
from collections.abc import Set as AbstractSet

from mypy.types import AnyType, CallableType, Instance, Type

from lint.breach import Breach
from lint.rules import stands_in
from lint.typed import AnyFunction, TypedFile, everything_in, is_of_a_library, values_in
from lint.waiting import CHANGES

_CHANGED_FROM_OUTSIDE = frozenset({"heapq", "bisect", "random"})
_HANDS_ON = frozenset(
    {"get", "items", "keys", "setdefault", "values", "pop", "popleft", "popitem", "enumerate", "reversed"}
)
_CAN_CHANGE = frozenset(
    {
        *("builtins.bytearray", "builtins.dict", "builtins.list", "builtins.set", "array.array"),
        *("collections.Counter", "collections.OrderedDict", "collections.defaultdict", "collections.deque"),
        *("typing.MutableMapping", "typing.MutableSequence", "typing.MutableSet"),
    }
)


def state_changed_from_outside(files: Sequence[TypedFile]) -> Iterator[Breach]:
    shipped = {
        made.fullname
        for file in files
        if not stands_in(file.path)
        for made in file.classes.values()
        if made.typeddict_type is None
    }
    modules = {file.module for file in files}
    for file in files:
        if file.path.parts[0] == "src":
            yield from _Changes(file, shipped=shipped, modules=modules).breaches()


class _Changes:
    def __init__(self, file: TypedFile, *, shipped: AbstractSet[str], modules: AbstractSet[str]) -> None:
        self._file = file
        self._modules = modules
        self._shipped = shipped

    def breaches(self) -> Iterator[Breach]:
        for node in self._file.nodes:
            yield from self._set_or_changed(node)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id == "self":
                says = "This calls something else self, so what it changes is hidden. Name it for what it is"
                yield self._breach(node, says)
            if isinstance(node, ast.Return | ast.Yield) and self._is_shipped() and self._gives_away_its_own(node):
                says = "Whoever gets this could change what is kept. Say that it gives a Sequence, a Mapping or an AbstractSet"
                yield self._breach(node, says)
        if self._is_shipped():
            yield from self._open_to_all()

    def _set_or_changed(self, node: ast.AST) -> Iterator[Breach]:
        if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
            touched = [(node.value, f"changes {node.attr}")]
        else:
            found = (each for changed in _changed_by(node) for each in self._comes_from(changed, frozenset()))
            touched = [(owner, f"changes what is in {name}") for owner, name in found]
        for owner, does in touched:
            whose = self._of_its_base(node) if self._is_itself(owner) else self._whose(owner)
            if whose is not None:
                says = f"This {does} of {whose}, from outside. Give {whose} a method that says what happened"
                yield self._breach(owner, says)

    def _open_to_all(self) -> Iterator[Breach]:
        for line, made in self._file.classes.items():
            for name, kept in made.names.items():
                if not name.startswith("_") and kept.type is not None and _holds_changeable(kept.type):
                    says = f"Whoever holds a {made.name} could change its {name}. Keep it as _{name}, and offer what others need"
                    yield Breach("owned", self._file.path, line, f"{made.fullname}.{name}", says)

    def _is_shipped(self) -> bool:
        return not stands_in(self._file.path)

    def _of_its_base(self, node: ast.AST) -> str | None:
        if not isinstance(node, ast.Attribute):
            return None
        for made in self._file.classes_of(node.value):
            for base in made.mro[1:]:
                if base.fullname in self._shipped and node.attr in base.names:
                    return base.name
        return None

    def _whose(self, owner: ast.expr) -> str | None:
        held, module = self._file.type_of(owner), self._file.full_name(owner)
        if module in self._modules:
            return f"the module {module}"
        if held is None or (isinstance(held, AnyType) and not is_of_a_library(held)):
            return None if held is None and module else f"{ast.unparse(owner)} (whose type nothing tells)"
        if any(isinstance(value, CallableType) and not value.is_type_obj() for value in values_in(held)):
            return "a function"
        ours = [
            made.name
            for made in (*self._file.classes_of(owner), *self._file.classes_said(owner))
            if any(base.fullname in self._shipped for base in made.mro)
        ]
        return ours[0] if ours else None

    def _is_itself(self, owner: ast.expr) -> bool:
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

    def _comes_from(self, held: ast.expr, met: frozenset[ast.expr]) -> Iterator[tuple[ast.expr, str]]:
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
            yield from self._comes_from(each, met)

    def _set_to(self, used: ast.expr, name: str) -> Iterator[ast.expr]:
        within = next((outer for outer in self._file.around(used) if isinstance(outer, _FUNCTIONS)), self._file.tree)
        for node in ast.walk(within):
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
                    yield value
                case _:
                    pass

    def _gives_away_its_own(self, given: ast.Return | ast.Yield) -> bool:
        if given.value is None or (isinstance(given.value, ast.Call) and _takes_out(given.value)):
            return False
        held = self._file.type_of(given.value)
        is_changeable = held is not None and _holds_changeable(held) and self._gives_as_changeable(given)
        return is_changeable and any(self._is_itself(owner) for owner, _ in self._comes_from(given.value, frozenset()))

    def _gives_as_changeable(self, returned: ast.AST) -> bool:
        function = next(outer for outer in self._file.around(returned) if isinstance(outer, _FUNCTIONS))
        signature = self._file.signature(function)
        if signature is None or isinstance(returned, ast.Return):
            return signature is None or _holds_changeable(signature.ret_type)
        return any(_holds_changeable(each) for each in everything_in(signature.ret_type, into_functions=False))

    def _breach(self, node: ast.expr | ast.stmt, says: str) -> Breach:
        return Breach("owned", self._file.path, node.lineno, f"{self._file.module}: {ast.unparse(node)}", says)


_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _takes_out(call: ast.Call) -> bool:
    return isinstance(call.func, ast.Attribute) and call.func.attr in {"pop", "popitem", "popleft"}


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


def _changed_by(node: ast.AST) -> Iterator[ast.expr]:
    match node:
        case ast.Call(func=ast.Attribute(value=ast.Name(id=module)), args=[changed, *_]) if (
            module in _CHANGED_FROM_OUTSIDE
        ):
            yield changed
        case ast.Call(func=ast.Attribute(value=changed, attr=name)) if name in CHANGES:
            yield changed
        case ast.Subscript(value=changed, ctx=ast.Store() | ast.Del()):
            yield changed
        case ast.AugAssign(target=ast.Name() as changed):
            yield changed
        case _:
            pass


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


def _holds_changeable(held: Type) -> bool:
    return any(isinstance(value, Instance) and value.type.fullname in _CAN_CHANGE for value in values_in(held))
