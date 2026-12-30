import ast
import dataclasses
import importlib
import sys
import types
import typing
from collections.abc import Iterator
from collections.abc import Set as AbstractSet

from checkout import ROOT, SEAM_TEST, kept_files

from voicewell.shared import desk_link
from voicewell.shared.keys import Key
from voicewell.shared.wire import kind_of, read_any_version

_LIST = ROOT / "scripts/checks/saved_records.txt"
_MAY_BE_MISSING = "may be missing"


def _read_from_the_database() -> Iterator[object]:
    for path in kept_files():
        if not path.startswith("src/voicewell/front_desk/") or not path.endswith(".py") or "/trials/" in path:
            continue
        if SEAM_TEST.search(path):
            continue
        source = (ROOT / path).read_text()
        for node in ast.walk(ast.parse(source, filename=path)):
            match node:
                case ast.Call(func=ast.Name(id=read_any_version.__name__), args=[_, one_of]):
                    name = path.removeprefix("src/").removesuffix(".py").removesuffix("/__init__").replace("/", ".")
                    try:
                        yield eval(ast.unparse(one_of), vars(importlib.import_module(name)))
                    except NameError:
                        sys.exit(f"{path}:{node.lineno}: name here the type of the record read, so it can be listed")
                case _:
                    pass


def _said_between_machines() -> Iterator[object]:
    for one in vars(desk_link).values():
        if dataclasses.is_dataclass(one) and one.__module__.startswith(desk_link.__name__):
            yield one


def _held(hint: object) -> Iterator[object]:
    if isinstance(hint, typing.TypeAliasType):
        yield from _held(hint.__value__)
    elif isinstance(hint, typing.NewType):
        yield from _held(hint.__supertype__)
    elif typing.get_origin(hint) in (typing.Union, types.UnionType):
        for one in typing.get_args(hint):
            yield from _held(one)
    elif typing.get_origin(hint) is typing.Literal:
        yield from typing.get_args(hint)
    elif typing.get_origin(hint) is tuple:
        yield from _held(typing.get_args(hint)[0])
    else:
        yield str if hint is Key else hint


def _said_of(record: type) -> Iterator[str]:
    kind = kind_of(record)
    yield kind
    hints = typing.get_type_hints(record)
    for field in dataclasses.fields(record):
        is_list = "a list of " * (typing.get_origin(hints[field.name]) is tuple)
        for one in _held(hints[field.name]):
            if one is types.NoneType:
                yield f"{kind}.{field.name}: None"
            elif isinstance(one, type):
                yield f"{kind}.{field.name}: {is_list}{kind_of(one) if dataclasses.is_dataclass(one) else one.__name__}"
            else:
                yield f"{kind}.{field.name}: {one!r}"
        if field.default is not dataclasses.MISSING:
            yield f"{kind}.{field.name}: {_MAY_BE_MISSING}"


def _readable_now() -> set[str]:
    lines: set[str] = set()
    records = [one for root in [*_read_from_the_database(), *_said_between_machines()] for one in _held(root)]
    seen = set()
    while records:
        record = records.pop()
        if record in seen or not dataclasses.is_dataclass(record) or not isinstance(record, type):
            continue
        seen.add(record)
        lines |= set(_said_of(record))
        records += [one for hint in typing.get_type_hints(record).values() for one in _held(hint)]
    return lines


def _breaches_of(listed: AbstractSet[str], *, now: AbstractSet[str]) -> list[str]:
    breaches = []
    for line in sorted(listed - now):
        field, _, held_so = line.partition(": ")
        kind = field.partition(".")[0]
        if kind not in now:
            if line == kind:
                breaches.append(f"{kind}: no record of this name is read any more, so none from before can be")
        elif held_so == _MAY_BE_MISSING:
            breaches.append(f"{field}: it lost its default, but some records from before don't have it")
        else:
            breaches.append(f"{field}: records from before may hold {held_so} here, which is no longer read")
    known = {line.partition(": ")[0] for line in listed}
    for field in sorted({line.partition(": ")[0] for line in now} - known):
        kind = field.partition(".")[0]
        if kind in listed and f"{field}: {_MAY_BE_MISSING}" not in now:
            breaches.append(f"{field}: it is new and has no default, so no {kind} from before it can be read")
    return breaches


def _saved_records_checked() -> str | None:
    listed, now = _listed(), _readable_now()
    if breaches := _breaches_of(listed, now=now):
        return "\n".join(breaches)
    if new := sorted(now - listed):
        return "\n  ".join(["New, and not yet listed:", *new]) + "\nRun scripts/check write saved-records"
    return None


def _saved_records_written() -> str | None:
    listed, now = _listed(), _readable_now()
    if breaches := _breaches_of(listed, now=now):
        return "\n".join(breaches)
    _LIST.write_text("\n".join(sorted(listed | now)) + "\n")
    return None


def _listed() -> set[str]:
    return set(_LIST.read_text().splitlines())


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["check"]:
            sys.exit(_saved_records_checked())
        case ["write"]:
            sys.exit(_saved_records_written())
        case _:
            sys.exit("Usage: saved_records.py check | write")
