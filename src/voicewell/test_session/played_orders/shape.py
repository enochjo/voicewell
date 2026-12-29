import types
from collections.abc import MutableMapping
from functools import partial

import numpy as np


def shape_of(thing: object) -> object:
    return _shape(thing, {})


def _shape(thing: object, met: MutableMapping[int, int]) -> object:
    if thing is None or isinstance(thing, str | int | float | bytes):
        return thing
    if id(thing) in met:
        return met[id(thing)]
    met[id(thing)] = len(met)
    return tuple([_shape(each, met) for each in _held_by(thing)])


def _held_by(thing: object) -> list[object]:
    if isinstance(thing, dict):
        return [each for pair in thing.items() for each in pair]
    if isinstance(thing, list | tuple):
        return [*thing]
    if isinstance(thing, set | frozenset):
        return sorted(thing, key=repr)
    if isinstance(thing, partial | types.MethodType | types.FunctionType):
        return _held_by_a_function(thing)
    return (
        [thing.round(6).tobytes()]
        if isinstance(thing, np.ndarray)
        else [type(thing).__name__, getattr(thing, "__dict__", None)]
    )


def _held_by_a_function(thing: partial[object] | types.MethodType | types.FunctionType) -> list[object]:
    match thing:
        case partial():
            return [thing.func, thing.args, thing.keywords]
        case types.MethodType():
            return [thing.__name__, thing.__self__]
        case types.FunctionType():
            return [thing.__qualname__, [cell.cell_contents for cell in thing.__closure__ or ()]]
