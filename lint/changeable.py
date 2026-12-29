import ast
from collections.abc import Iterator

from mypy.nodes import TypeInfo
from mypy.types import Instance, Type, TypedDictType

from lint.typed import everything_in

CHANGES = frozenset(
    {
        *("add", "append", "appendleft", "clear", "difference_update", "discard", "extend", "extendleft", "insert"),
        *("heappop", "heappush", "intersection_update", "pop", "popitem", "popleft", "remove", "reverse"),
        *("setdefault", "sort", "symmetric_difference_update", "update"),
    }
)
_NEVER_CHANGES = frozenset(
    {
        *("builtins.bool", "builtins.bytes", "builtins.float", "builtins.frozenset", "builtins.int", "builtins.object"),
        *(
            "typing.Generic",
            "typing.Protocol",
            "typing.SupportsFloat",
            "typing.SupportsInt",
            "builtins.range",
            "builtins.slice",
            "builtins.str",
            "builtins.tuple",
            "builtins.type",
        ),
        *("argparse.ArgumentParser", "argparse.Namespace", "argparse._SubParsersAction"),
        *("datetime.date", "datetime.datetime", "datetime.time", "datetime.timedelta", "datetime.timezone"),
        *("decimal.Decimal", "fractions.Fraction", "logging.Logger", "re.Pattern", "uuid.UUID"),
        *("pathlib.Path", "pathlib.PurePath", "pathlib.PurePosixPath"),
        *("typing.AbstractSet", "typing.Collection", "typing.Container", "typing.Iterable", "typing.Mapping"),
        *("typing.Awaitable", "typing.Coroutine", "typing.Reversible", "typing.Sequence", "typing.Sized"),
    }
)
_HELD_AS_NUMBERS = frozenset({"numpy.ndarray"})
SEVERAL = frozenset({"builtins.dict", "builtins.list", "builtins.set", "collections.Counter", "collections.deque"})


def changed_at(node: ast.AST) -> Iterator[ast.expr]:
    match node:
        case ast.Attribute(ctx=ast.Store() | ast.Del()):
            yield node
        case ast.Subscript(value=held, ctx=ast.Store() | ast.Del()):
            yield held
        case ast.AugAssign(target=ast.Name() as held):
            yield held
        case ast.Call(func=ast.Attribute(value=held, attr=name)) if name in CHANGES:
            yield held
        case ast.Call(func=ast.Attribute(value=ast.Name(id="heapq" | "bisect")), args=[held, *_]):
            yield held
        case _:
            pass


def may_change(held: Type | None) -> bool:
    return held is not None and any(
        isinstance(one, TypedDictType) or (isinstance(one, Instance) and not _is_settled(one.type))
        for one in everything_in(held, into_functions=False)
    )


def _is_settled(made: TypeInfo) -> bool:
    if made.fullname in _NEVER_CHANGES | _HELD_AS_NUMBERS or made.is_enum:
        return True
    bases = [base.fullname for base in made.mro if not base.fullname.startswith("voicewell.")]
    return len(bases) < len(made.mro) and _NEVER_CHANGES.issuperset(bases)
