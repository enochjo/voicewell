import typing
from collections.abc import Mapping
from enum import IntEnum

__all__ = ["schema_of"]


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
