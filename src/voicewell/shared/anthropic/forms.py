import typing
from collections.abc import Mapping
from enum import IntEnum

__all__ = ["filled_in", "schema_of"]


def schema_of(held: type) -> Mapping[str, object]:
    if held is str:
        return {"type": "string"}
    if held is int:
        return {"type": "integer"}
    if typing.get_origin(held) is tuple:
        return {"type": "array", "items": schema_of(typing.get_args(held)[0])}
    if issubclass(held, IntEnum):
        return {"type": "integer", "enum": list(held)}
    fields = {name: schema_of(each) for name, each in typing.get_type_hints(held).items()}
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def filled_in[Form](form: type[Form], written: Mapping[str, object]) -> Form:
    return form(**{name: _as_held(held, written[name]) for name, held in typing.get_type_hints(form).items()})


def _as_held(held: type, written: object) -> object:
    match written:
        case dict():
            return filled_in(held, written)
        case list() | tuple():
            return tuple(_as_held(typing.get_args(held)[0], each) for each in written)
        case str() | int() | float():
            return held(written)
        case _:
            raise TypeError(f"no form holds {written!r}")
