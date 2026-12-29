import ast
import functools
import os
import re
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePath
from types import GetSetDescriptorType

from mypy import build
from mypy.modulefinder import BuildSource
from mypy.nodes import (
    ClassDef,
    Decorator,
    Expression,
    FuncDef,
    LambdaExpr,
    MypyFile,
    Node,
    RefExpr,
    SymbolNode,
    TempNode,
    TypeAlias,
    TypeInfo,
    Var,
)
from mypy.options import Options
from mypy.types import (
    AnyType,
    CallableType,
    Instance,
    LiteralType,
    Overloaded,
    ProperType,
    TupleType,
    Type,
    TypedDictType,
    TypeOfAny,
    TypeType,
    TypeVarType,
    UnionType,
    get_proper_type,
)

_IN_ITS_MODULE = re.compile(r"\b(?:[a-z_]\w*\.)+(?=\w)")
_CONSTANT = re.compile(r"_?[A-Z][A-Z\d_]*")
_ASKS_WHAT_IT_IS = frozenset({"isinstance", "issubclass"})
_REPLACE, _REPLACE_OF_ONE_CLASS = "dataclasses.replace", ".__mypy-replace"
_LARGE_LIBRARIES = ("numpy", "boto3", "botocore", "mypy_boto3_s3", "PIL")
_GIVE_ANYTHING = ("jwt",)
_LEADS_ELSEWHERE = frozenset(
    {"node", "info", "analyzed", "original_def", "names", "imports", "alias_defs", "alias_node"}
)

_CAN_CHANGE = frozenset(
    {
        *("builtins.bytearray", "builtins.dict", "builtins.list", "builtins.set", "array.array"),
        *("collections.Counter", "collections.OrderedDict", "collections.defaultdict", "collections.deque"),
        *("typing.MutableMapping", "typing.MutableSequence", "typing.MutableSet"),
    }
)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_PARTS_OF = dict[str, Sequence[str]]()

type _Place = tuple[int, int, int | None, int | None]
type Function = ast.FunctionDef | ast.AsyncFunctionDef
type AnyFunction = Function | ast.Lambda


@dataclass(frozen=True, eq=False)
class TypedFile:
    path: PurePath
    tree: ast.Module
    types: Mapping[_Place, Type]
    made: Mapping[str, TypeInfo]
    aliases: Mapping[str, TypeAlias]
    said: Mapping[_Place, str]
    signatures: Mapping[tuple[int, int], CallableType]
    classes: Mapping[int, TypeInfo]

    @cached_property
    def nodes(self) -> Sequence[ast.AST]:
        return list(ast.walk(self.tree))

    @cached_property
    def holders(self) -> Mapping[ast.AST, ast.AST]:
        return {inner: node for node in self.nodes for inner in ast.iter_child_nodes(node)}

    @cached_property
    def module(self) -> str:
        return module_of(self.path)

    def around(self, node: ast.AST) -> Iterator[ast.AST]:
        while (holder := self.holders.get(node)) is not None:
            yield holder
            node = holder

    def classes_of(self, node: ast.expr) -> list[TypeInfo]:
        return [] if (found := self.type_of(node)) is None else list(_classes_in(found))

    def named(self, node: ast.expr) -> str | None:
        function = self.type_of(node)
        if isinstance(function, Overloaded):
            function = function.items[0]
        if not isinstance(function, CallableType) or function.is_type_obj():
            return None
        name = _name_of(function.definition)
        return _REPLACE if name is not None and name.endswith(_REPLACE_OF_ONE_CLASS) else name

    def asked(self, function: ast.expr) -> str:
        return self.named(function) or self.full_name(function)

    def classes_said(self, node: ast.expr) -> list[TypeInfo]:
        found = self.type_of(node)
        return [] if found is None else list(_classes_as_values(found))

    def full_name(self, node: ast.expr) -> str:
        return self.said.get(_place(node), "")

    def type_of(self, node: ast.expr) -> ProperType | None:
        found = self.types.get(_place(node))
        return None if found is None else get_proper_type(found)

    def signature(self, function: AnyFunction) -> CallableType | None:
        if isinstance(function, ast.Lambda):
            found = self.type_of(function)
            return found if isinstance(found, CallableType) else None
        return self.signatures.get((function.lineno, function.col_offset))


def _place(node: ast.expr) -> _Place:
    return node.lineno, node.col_offset, node.end_lineno, node.end_col_offset


def typed(python: Mapping[PurePath, str]) -> list[TypedFile]:
    options = Options().apply_changes(
        {
            "python_version": (3, 12),
            "platform": "linux",
            "export_types": True,
            "preserve_asts": True,
            "incremental": False,
            "cache_dir": os.devnull,
            "follow_imports": "skip",
            "per_module_options": {f"{library}.*": {"follow_imports_for_stubs": True} for library in _LARGE_LIBRARIES}
            | {f"{library}.*": {"follow_imports": "silent"} for library in _GIVE_ANYTHING},
            "ignore_missing_imports": True,
        }
    )
    sources = {path: module_of(path) for path in python}
    built = build.build([BuildSource(str(path), sources[path], python[path]) for path in python], options)
    return [
        _typed_file(path, python[path], file=built.files[module], types=built.types) for path, module in sources.items()
    ]


def _typed_file(path: PurePath, body: str, *, file: MypyFile, types: Mapping[Expression, Type]) -> TypedFile:
    nodes = list(_inside(file))
    expressions = [node for node in nodes if isinstance(node, Expression) and not isinstance(node, TempNode)]
    placed = {(at.line, at.column, at.end_line, at.end_column): at for at in reversed(expressions)}
    return TypedFile(
        path,
        ast.parse(body),
        {
            (at.line, at.column, at.end_line, at.end_column): type_
            for at in reversed(expressions)
            if (type_ := types.get(at)) is not None
        },
        {name: kept.node for name, kept in file.names.items() if isinstance(kept.node, TypeInfo)},
        {
            name: kept.node
            for name, kept in file.names.items()
            if isinstance(kept.node, TypeAlias) and kept.node.module == file.fullname
        },
        {place: at.node.fullname for place, at in placed.items() if isinstance(at, RefExpr) and at.node is not None},
        {
            (node.line, node.column): node.type
            for node in reversed(nodes)
            if isinstance(node, FuncDef) and isinstance(node.type, CallableType)
        },
        {node.line: node.info for node in nodes if isinstance(node, ClassDef)},
    )


def module_of(path: PurePath) -> str:
    return ".".join(path.with_suffix("").parts[1:]).removesuffix(".__init__")


def _inside(file: MypyFile) -> Iterator[Node]:
    to_read: list[object] = [file]
    seen = set[int]()
    while to_read:
        node = to_read.pop()
        if isinstance(node, list | tuple):
            to_read.extend(reversed(node))
        elif isinstance(node, Node) and id(node) not in seen and not isinstance(node, Var | TypeInfo | TypeAlias):
            seen.add(id(node))
            yield node
            to_read.extend(getattr(node, part, None) for part in _parts(node))


def _parts(node: Node) -> Sequence[str]:
    kind = type(node).__name__
    if kind not in _PARTS_OF:
        named = (name for base in type(node).__mro__ for name, how in vars(base).items() if _is_a_part(name, how))
        _PARTS_OF[kind] = tuple(named)
    return _PARTS_OF[kind]


def _is_a_part(name: str, how: object) -> bool:
    return isinstance(how, GetSetDescriptorType) and name not in _LEADS_ELSEWHERE and not name.startswith("__")


def _classes_in(named: Type) -> Iterator[TypeInfo]:
    for found in values_in(named):
        if isinstance(found, Instance):
            yield found.type
        elif isinstance(found, TypeType):
            yield from _classes_in(found.item)
        elif isinstance(found, CallableType) and found.is_type_obj():
            yield found.type_object()
        elif isinstance(found, TupleType):
            yield found.partial_fallback.type


def _classes_as_values(named: ProperType) -> Iterator[TypeInfo]:
    for found in values_in(named):
        one = found.items[0] if isinstance(found, Overloaded) else found
        if isinstance(one, TypeType) and isinstance(one.item, Instance):
            yield one.item.type
        if isinstance(one, CallableType) and one.is_type_obj():
            yield one.type_object()


def values_in(named: Type) -> Iterator[ProperType]:
    found = get_proper_type(named)
    if isinstance(found, UnionType):
        for each in found.items:
            yield from values_in(each)
    elif isinstance(found, TypeVarType):
        for each in found.values or [found.upper_bound]:
            yield from values_in(each)
    else:
        yield found


def everything_in(named: Type, *, into_functions: bool) -> Iterator[ProperType]:
    to_read, seen = [named], set[ProperType]()
    while to_read:
        for found in values_in(to_read.pop()):
            if found in seen:
                continue
            seen.add(found)
            yield found
            if isinstance(found, Instance):
                to_read.extend(found.args)
            elif isinstance(found, TupleType):
                to_read.extend(found.items)
            elif into_functions and isinstance(found, CallableType) and not found.is_type_obj():
                to_read.extend((*found.arg_types, found.ret_type))


def is_yes_or_no(held: Type | None) -> bool:
    return held is not None and any(
        (isinstance(value, Instance) and value.type.fullname == "builtins.bool")
        or (isinstance(value, LiteralType) and isinstance(value.value, bool))
        for value in values_in(held)
    )


def holds_changeable(held: Type) -> bool:
    return any(isinstance(value, Instance) and value.type.fullname in _CAN_CHANGE for value in values_in(held))


def called(held: Type) -> str:
    found = get_proper_type(held)
    if isinstance(found, TypedDictType):
        return found.fallback.type.name
    return _IN_ITS_MODULE.sub("", str(found))


def names_in(value: ast.AST) -> AbstractSet[str]:
    return {each.id for each in ast.walk(value) if isinstance(each, ast.Name)}


def values_given(call: ast.Call) -> Sequence[ast.expr]:
    return [*call.args, *(named.value for named in call.keywords)]


def is_text(held: Type | None) -> bool:
    return held is not None and any(
        isinstance(value, Instance) and value.type.fullname in {"builtins.str", "builtins.bytes"}
        for value in values_in(held)
    )


def is_of_a_library(unknown: AnyType) -> bool:
    source = unknown.source_any or unknown
    return source.type_of_any in {TypeOfAny.from_unimported_type, TypeOfAny.unannotated}


def is_any(found: Type | None) -> bool:
    return found is None or isinstance(get_proper_type(found), AnyType)


def always(found: Type | None) -> bool | None:
    known = None if found is None else get_proper_type(found)
    if isinstance(known, Instance) and known.last_known_value is not None:
        known = known.last_known_value
    return known.value if isinstance(known, LiteralType) and isinstance(known.value, bool) else None


def _name_of(defined: SymbolNode | None) -> str | None:
    function = defined.func if isinstance(defined, Decorator) else defined
    return function.fullname if isinstance(function, FuncDef | LambdaExpr) else None


def is_called(file: TypedFile, node: ast.expr) -> bool:
    holder = file.holders.get(node)
    return isinstance(holder, ast.Call) and holder.func is node


@functools.cache
def functions_of(file: TypedFile) -> Sequence[AnyFunction]:
    return [node for node in file.nodes if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda)]


@functools.cache
def values_of(file: TypedFile) -> Sequence[ast.Name | ast.Attribute]:
    return [node for node in file.nodes if isinstance(node, ast.Name | ast.Attribute) and not only_asks(file, node)]


def functions_by_name(files: Sequence[TypedFile]) -> dict[str, tuple[TypedFile, Function]]:
    return {
        f"{file.module}.{within}{function.name}": (file, function)
        for file in files
        for within, body in _bodies(file)
        for function in body
        if isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef)
    }


def _bodies(file: TypedFile) -> Iterator[tuple[str, Sequence[ast.stmt]]]:
    yield "", file.tree.body
    yield from ((f"{made.name}.", made.body) for made in file.tree.body if isinstance(made, ast.ClassDef))


def is_a_log(file: TypedFile, call: ast.Call) -> bool:
    return isinstance(call.func, ast.Attribute) and any(
        made.fullname == "logging.Logger" for made in file.classes_of(call.func.value)
    )


def is_a_log_line(file: TypedFile, step: ast.stmt) -> bool:
    return isinstance(step, ast.Expr) and isinstance(step.value, ast.Call) and is_a_log(file, step.value)


def is_a_constant(name: str) -> bool:
    return _CONSTANT.fullmatch(name) is not None


def only_asks(file: TypedFile, node: ast.expr) -> bool:
    inner: ast.AST = node
    for outer in file.around(node):
        if isinstance(outer, ast.arg | ast.TypeAlias | ast.TypeVar | ast.MatchClass) or _is_a_hint(inner, of=outer):
            return True
        if isinstance(outer, ast.stmt):
            return False
        inner = outer
    return False


def _is_a_hint(inner: ast.AST, *, of: ast.AST) -> bool:
    match of:
        case ast.AnnAssign(annotation=hint) | ast.Subscript(slice=hint):
            return inner is hint
        case ast.FunctionDef(returns=hint) | ast.AsyncFunctionDef(returns=hint):
            return inner is hint
        case ast.Call(func=ast.Name(id=asked), args=[_, *kinds]):
            return asked in _ASKS_WHAT_IT_IS and inner in kinds
        case _:
            return False
