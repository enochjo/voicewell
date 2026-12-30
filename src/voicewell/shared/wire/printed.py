import json
import textwrap
import types
import typing
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import NewType, TypeAliasType, Union

from typing_extensions import TypeForm

from voicewell.shared.wire.shapes import (
    ByName,
    Holds,
    List,
    OrNone,
    Plain,
    Records,
    Words,
    fields_of,
    held,
    kind_of,
    records_in,
)

_TYPES: Mapping[str, str] = {
    "text": "string",
    "number": "number",
    "whole_number": "number",
    "yes_or_no": "boolean",
}


def json_schema(form: type) -> Mapping[str, object]:
    return _schema(held(form))


def _schema(holds: Holds) -> Mapping[str, object]:
    match holds:
        case Plain(schema=schema):
            return schema
        case List(each):
            return {"type": "array", "items": _schema(each)}
        case Records((form,)):
            fields = {name: _schema(field.holds) for name, field in fields_of(form).items()}
            return {"type": "object", "properties": fields, "required": [*fields], "additionalProperties": False}
        case Words() | OrNone() | ByName() | Records():
            raise TypeError(f"no form holds {type(holds).__name__}")


def typescript(
    constants: Mapping[str, object],
    types: Sequence[TypeForm[object]],
    *,
    told_in: Mapping[str, Sequence[type | TypeAliasType]],
) -> str:
    printed = _Printed(told_in)
    for hint in types:
        printed.type_of(hint)
    exported = [
        f"export const {name} = {printed.constant(value)}{' as const' if isinstance(value, Mapping) else ''};\n"
        for name, value in constants.items()
    ]
    return printed.whole_file(exported)


class _Printed:
    def __init__(self, told_in: Mapping[str, Sequence[type | TypeAliasType]]) -> None:
        self._told_in: Mapping[str, str] = {hint.__name__: file for file, hints in told_in.items() for hint in hints}
        self._imported: dict[str, str] = {}
        self._types: dict[str, str] = {}
        self._read: dict[str, dict[str, object]] = {}
        self._names = False
        self._named: dict[str, object] = {}

    def whole_file(self, exported: Sequence[str]) -> str:
        parts = [*self._types.values()]
        if self._read:
            fields = "".join(f"  {kind}: {_literal(each)},\n" for kind, each in self._read.items())
            parts.append(f"export const records = {{\n{fields}}} as const satisfies Records;\n")
        used = [*(["type Named"] if self._names else []), *(["oneOf", "type Records"] if self._read else [])]
        taken = {
            file: [name for name, its in self._imported.items() if its == file] for file in self._imported.values()
        }
        imported = [f'import type {{ {", ".join(sorted(names))} }} from "{file}";\n' for file, names in taken.items()]
        imported += [f'import {{ {", ".join(used)} }} from "./read";\n'] if used else []
        return "\n".join(["".join(imported), *parts, *exported])

    def type_of(self, hint: object) -> str:
        if isinstance(hint, TypeAliasType):
            value = hint.__value__
            return self._named_once(hint.__name__, hint, lambda name: f"export type {name} = {self.type_of(value)};\n")
        if isinstance(hint, NewType) or hint is datetime:
            called, plain = (
                (hint.__name__, self.type_of(hint.__supertype__))
                if isinstance(hint, NewType)
                else ("TimeWritten", "string")
            )
            self._names = True
            return self._named_once(
                called, hint, lambda name: f"export type {name} = Named<{plain}, {_literal(name)}>;\n"
            )
        if typing.get_origin(hint) in (Union, types.UnionType):
            return " | ".join("null" if one is types.NoneType else self.type_of(one) for one in typing.get_args(hint))
        return self._unnamed_type_of(hint)

    def _unnamed_type_of(self, hint: object) -> str:
        match held(hint):
            case Plain(named=named):
                return _TYPES[named]
            case Words(words):
                return " | ".join(map(_literal, words))
            case List():
                each = self.type_of(typing.get_args(hint)[0])
                return f"readonly ({each})[]" if " " in each else f"readonly {each}[]"
            case Records((record,)):
                return self._named_once(record.__name__, record, lambda _name: self._interface(record))
            case Records() | OrNone() | ByName():
                raise TypeError(f"{hint} has no name of its own")

    def _interface(self, record: type) -> str:
        hints = typing.get_type_hints(record)
        fields = "".join(f"  readonly {name}: {self.type_of(hints[name])};\n" for name in fields_of(record))
        kind = f"  readonly kind: {_literal(kind_of(record))};\n"
        return f"export interface {record.__name__} {{\n{kind}{fields}}}\n"

    def _named_once(self, name: str, named: object, printed: Callable[[str], str]) -> str:
        if name in self._told_in:
            self._imported[name] = self._told_in[name]
            return name
        if name in self._named:
            assert self._named[name] is named, f"two types are named {name}"
            return name
        self._named[name] = named
        self._types[name] = ""
        self._types[name] = printed(name)
        return name

    def constant(self, value: object) -> str:
        if isinstance(value, Mapping):
            fields = "".join(f"{_literal(key)}: {self.constant(each)},\n" for key, each in value.items())
            return f"{{\n{textwrap.indent(fields, '  ')}}}"
        if not isinstance(value, type | TypeAliasType | types.UnionType) and typing.get_origin(value) is not Union:
            return _literal(value)
        return f"oneOf<{self.type_of(value)}>(records, {_literal(self._kinds_read(records_in(value)))})"

    def _kinds_read(self, records: tuple[type, ...]) -> list[str]:
        for record in records:
            kind = kind_of(record)
            if kind not in self._read:
                self._read[kind] = {}
                self._read[kind] |= {name: self._as_read(field.holds) for name, field in fields_of(record).items()}
        return [kind_of(record) for record in records]

    def _as_read(self, holds: Holds) -> object:
        match holds:
            case Plain(named=named):
                return named
            case Words(words):
                return {"words": words}
            case List(each):
                return {"list": self._as_read(each)}
            case OrNone(one):
                return {"orNone": self._as_read(one)}
            case ByName():
                raise TypeError("no page reads what is held by name")
            case Records(records):
                return {"records": self._kinds_read(records)}


def _literal(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)
