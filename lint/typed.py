import ast
import os
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePath

from mypy import build
from mypy.modulefinder import BuildSource
from mypy.nodes import Decorator, Expression, FuncDef, MypyFile, SymbolNode, TypeInfo
from mypy.options import Options
from mypy.traverser import NameAndMemberCollector
from mypy.types import CallableType, Instance, TupleType, Type, TypeType, UnionType, get_proper_type

_LARGE_LIBRARIES = ("numpy", "boto3", "botocore", "mypy_boto3_s3", "PIL")

type _Place = tuple[int, int, int | None, int | None]


@dataclass(frozen=True)
class TypedFile:
    path: PurePath
    tree: ast.Module
    types: Mapping[_Place, Type]
    made: Mapping[str, TypeInfo]

    @cached_property
    def nodes(self) -> Sequence[ast.AST]:
        return list(ast.walk(self.tree))

    def classes_of(self, node: ast.expr) -> list[TypeInfo]:
        return [] if (found := self._type_of(node)) is None else list(_classes_in(found))

    def named(self, node: ast.expr) -> str | None:
        found = self._type_of(node)
        function = found if found is None else get_proper_type(found)
        if not isinstance(function, CallableType) or function.is_type_obj():
            return None
        return _name_of(function.definition)

    def _type_of(self, node: ast.expr) -> Type | None:
        return self.types.get((node.lineno, node.col_offset, node.end_lineno, node.end_col_offset))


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
            "per_module_options": {f"{library}.*": {"follow_imports_for_stubs": True} for library in _LARGE_LIBRARIES},
            "ignore_missing_imports": True,
        }
    )
    sources = {path: module_of(path) for path in python}
    built = build.build([BuildSource(str(path), sources[path], python[path]) for path in python], options)
    return [
        TypedFile(
            path,
            ast.parse(python[path]),
            {
                (at.line, at.column, at.end_line, at.end_column): type_
                for at in _typed_in(built.files[module])
                if (type_ := built.types.get(at)) is not None
            },
            {name: kept.node for name, kept in built.files[module].names.items() if isinstance(kept.node, TypeInfo)},
        )
        for path, module in sources.items()
    ]


def module_of(path: PurePath) -> str:
    return ".".join(path.with_suffix("").parts[1:]).removesuffix(".__init__")


def _typed_in(file: MypyFile) -> Iterator[Expression]:
    found = NameAndMemberCollector()
    file.accept(found)
    yield from found.name_exprs
    for member in found.member_exprs:
        yield from (member, member.expr)


def _classes_in(named: Type) -> Iterator[TypeInfo]:
    found = get_proper_type(named)
    if isinstance(found, Instance):
        yield found.type
    if isinstance(found, UnionType):
        for each in found.items:
            yield from _classes_in(each)
    if isinstance(found, TypeType):
        yield from _classes_in(found.item)
    if isinstance(found, CallableType) and found.is_type_obj():
        yield found.type_object()
    if isinstance(found, TupleType):
        yield found.partial_fallback.type


def _name_of(defined: SymbolNode | None) -> str | None:
    function = defined.func if isinstance(defined, Decorator) else defined
    return function.fullname if isinstance(function, FuncDef) else None
