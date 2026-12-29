from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePath

from mypy.nodes import TypeInfo, Var
from mypy.types import AnyType, CallableType, Instance, TupleType, Type, TypedDictType

from lint.typed import TypedFile, everything_in, values_in

_COROUTINE = "typing.Coroutine"
_SAYS_HOW_AN_ASK_WENT = "voicewell.shared.tasks"


@dataclass(frozen=True)
class Union:
    name: str
    home: str
    members: frozenset[str]
    path: PurePath
    line: int


class Classes:
    def __init__(self, files: Sequence[TypedFile]) -> None:
        self.files = files
        self.ours: Mapping[str, TypeInfo] = {
            made.fullname: made for file in files for made in file.classes.values() if not _is_no_state(made)
        }
        self.line_of = {made.fullname: line for file in files for line, made in file.classes.items()}
        self._below: Mapping[str, AbstractSet[str]] = {
            name: {
                lower.fullname
                for lower in self.ours.values()
                if is_a_record(lower) and any(base.fullname == name for base in lower.mro)
            }
            for name in self.ours
        }

    def one_of(self, held: Type) -> frozenset[str]:
        return frozenset(name for value in values_in(held) for name in self._could_be(value))

    def held_in(self, held: Type) -> frozenset[str]:
        found = (each for each in everything_in(held, into_functions=False))
        return frozenset(name for value in found for name in self._could_be(value))

    def _could_be(self, value: Type) -> AbstractSet[str]:
        name = _name_of(value)
        return self._below[name] | {name} if name in self.ours else frozenset()

    @cached_property
    def named_unions(self) -> list[Union]:
        return [
            Union(f"{file.module}.{name}", file.module, members, file.path, alias.line)
            for file in self.files
            for name, alias in file.aliases.items()
            if len(members := self.one_of(alias.target)) > 1
        ]

    def in_order(self, union: str) -> list[str]:
        home, _, name = union.rpartition(".")
        alias = next(file.aliases[name] for file in self.files if file.module == home)
        return [_name_of(value) for value in values_in(alias.target)]

    @cached_property
    def every_union(self) -> list[Union]:
        unions = [*self.named_unions]
        for file in self.files:
            for held, line in _hints(file):
                for value in (held, *_inside(held)):
                    members = self.one_of(value)
                    if len(members) > 1 and not _is_made_of(members, unions):
                        unions.append(Union("", self._home_of(members), members, file.path, line))
        return unions

    @cached_property
    def said_together(self) -> AbstractSet[str]:
        together = set[str]()
        aliased = [alias.target for file in self.files for alias in file.aliases.values()]
        hinted = [value for file in self.files for hint, _ in _hints(file) for value in (hint, *_inside(hint))]
        for held in (*aliased, *hinted):
            named = {value.type.fullname for value in values_in(held) if isinstance(value, Instance)}
            ours = {name for name in named if name in self.ours and is_a_record(self.ours[name])}
            together |= ours if len(ours) > 1 else set()
        return together

    def are_all_in(self, union: Union) -> bool:
        return all(self.ours[member].module_name == union.home for member in union.members)

    def _home_of(self, members: AbstractSet[str]) -> str:
        return self.ours[min(members)].module_name


def _is_made_of(members: frozenset[str], unions: Sequence[Union]) -> bool:
    is_inside_one = any(members <= union.members for union in unions)
    return is_inside_one or members == frozenset[str]().union(
        *(union.members for union in unions if union.name and union.members <= members)
    )


def _name_of(value: Type) -> str:
    if isinstance(value, TupleType):
        return value.partial_fallback.type.fullname
    if isinstance(value, TypedDictType):
        return value.fallback.type.fullname
    return value.type.fullname if isinstance(value, Instance) else ""


def _is_no_state(made: TypeInfo) -> bool:
    is_a_failure = any(base.fullname == "builtins.BaseException" for base in made.mro)
    return (
        made.module_name == _SAYS_HOW_AN_ASK_WENT or made.is_protocol or made.is_enum or made.is_newtype or is_a_failure
    )


def is_a_record(made: TypeInfo) -> bool:
    return "dataclass" in made.metadata or made.is_named_tuple or made.typeddict_type is not None


def is_as_a_supplier_says_it(made: TypeInfo) -> bool:
    return is_a_record(made) and made.name.startswith("_") and made.module_name.endswith(".adapter")


def fields_of(made: TypeInfo) -> dict[str, Type]:
    if made.typeddict_type is not None:
        return dict(made.typeddict_type.items)
    return {
        name: kept.node.type
        for base in reversed(made.mro)
        if base.module_name == made.module_name or is_a_record(base)
        for name, kept in base.names.items()
        if isinstance(kept.node, Var) and kept.node.type is not None and not name.startswith("__") and "-" not in name
    }


def answer_of(signature: CallableType) -> Type:
    given = next(values_in(signature.ret_type))
    if isinstance(given, Instance) and given.type.fullname == _COROUTINE:
        return given.args[2]
    return signature.ret_type


def functions_in(held: Type) -> Iterator[CallableType]:
    for value in everything_in(held, into_functions=True):
        if isinstance(value, CallableType) and not value.is_type_obj():
            yield value


def _hints(file: TypedFile) -> Iterator[tuple[Type, int]]:
    for (line, _), signature in file.signatures.items():
        for held in (*signature.arg_types, answer_of(signature)):
            yield held, line
    for line, made in file.classes.items():
        for held in fields_of(made).values():
            yield held, line


def _inside(held: Type) -> Iterator[Type]:
    for value in everything_in(held, into_functions=True):
        if isinstance(value, CallableType):
            yield value.ret_type
        elif isinstance(value, Instance):
            yield from (each for each in value.args if not isinstance(each, AnyType))
