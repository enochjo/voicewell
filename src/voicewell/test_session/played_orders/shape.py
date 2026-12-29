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
    held: list[object]
    match thing:
        case dict():
            held = [each for pair in thing.items() for each in pair]
        case list() | tuple():
            held = [*thing]
        case set() | frozenset():
            held = sorted(thing, key=repr)
        case np.ndarray():
            held = [thing.round(6).tobytes()]
        case partial():
            held = [thing.func, thing.args, thing.keywords]
        case types.MethodType():
            held = [thing.__name__, thing.__self__]
        case types.FunctionType():
            held = [thing.__qualname__, [cell.cell_contents for cell in thing.__closure__ or ()]]
        case _:
            held = [type(thing).__name__, getattr(thing, "__dict__", None)]
    return held
