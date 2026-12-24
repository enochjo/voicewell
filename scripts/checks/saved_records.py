"""The saved records' check: fails, naming each, when a record the live Front desk may have saved, or one a session started
before a deploy may still send or read, no longer reads as it did. `write` adds what is new to saved_records.txt."""

import ast
import dataclasses
import importlib
import inspect
import sys
import types
import typing
from collections.abc import Iterator

from checkout import ROOT, SEAM_TEST, kept_files

from voicewell.shared import desk_link
from voicewell.shared.wire import kind_of, read_any_version

LIST = ROOT / "scripts/checks/saved_records.txt"
MAY_BE_MISSING = "may be missing"


def read_from_the_database() -> Iterator[object]:
    """What each call of `read_any_version` in the Front desk reads: a record, or one of several."""
    for path in kept_files():
        # The trials are never deployed.
        if not path.startswith("src/voicewell/front_desk/") or not path.endswith(".py") or path.endswith("/trials.py"):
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


def said_between_machines() -> Iterator[object]:
    """Every record a session and the Front desk say to each other."""
    for one in vars(desk_link).values():
        if dataclasses.is_dataclass(one) and inspect.getmodule(one) is desk_link:
            yield one


def held(hint: typing.Any) -> Iterator[typing.Any]:
    """Each plain type, word, record or None that what is declared as `hint` may be, or may be a list of."""
    if isinstance(hint, typing.TypeAliasType):
        yield from held(hint.__value__)
    elif isinstance(hint, typing.NewType):
        yield from held(hint.__supertype__)
    elif typing.get_origin(hint) in (typing.Union, types.UnionType):
        for one in typing.get_args(hint):
            yield from held(one)
    elif typing.get_origin(hint) is typing.Literal:
        yield from typing.get_args(hint)
    elif typing.get_origin(hint) is tuple:
        yield from held(typing.get_args(hint)[0])
    else:
        yield hint


def said_of(record: type) -> Iterator[str]:
    """A line for `record`, and for each of its fields a line for each thing it may hold, and one if it has a default."""
    kind = kind_of(record)
    yield kind
    hints = typing.get_type_hints(record)
    for field in dataclasses.fields(record):
        is_list = "a list of " * (typing.get_origin(hints[field.name]) is tuple)
        for one in held(hints[field.name]):
            if one is types.NoneType:
                yield f"{kind}.{field.name}: None"
            elif isinstance(one, type):
                yield f"{kind}.{field.name}: {is_list}{kind_of(one) if dataclasses.is_dataclass(one) else one.__name__}"
            else:
                yield f"{kind}.{field.name}: {one!r}"
        if field.default is not dataclasses.MISSING or field.default_factory is not dataclasses.MISSING:
            yield f"{kind}.{field.name}: {MAY_BE_MISSING}"


def readable_now() -> set[str]:
    """A line for all that today's code reads in every such record, and in each record those hold."""
    lines: set[str] = set()
    records = [one for root in [*read_from_the_database(), *said_between_machines()] for one in held(root)]
    seen = set()
    while records:
        record = records.pop()
        if record in seen or not dataclasses.is_dataclass(record) or not isinstance(record, type):
            continue
        seen.add(record)
        lines |= set(said_of(record))
        records += [one for hint in typing.get_type_hints(record).values() for one in held(hint)]
    return lines


def breaches_of(listed: set[str], now: set[str]) -> list[str]:
    """What in a record from before, all of it `listed`, can't be read by what is read `now`."""
    breaches = []
    for line in sorted(listed - now):
        field, _, held_so = line.partition(": ")
        kind = field.partition(".")[0]
        if kind not in now:
            if line == kind:
                breaches.append(f"{kind}: no record of this name is read any more, so none from before can be")
        elif held_so == MAY_BE_MISSING:
            breaches.append(f"{field}: it lost its default, but some records from before don't have it")
        else:
            breaches.append(f"{field}: records from before may hold {held_so} here, which is no longer read")
    known = {line.partition(": ")[0] for line in listed}
    for field in sorted({line.partition(": ")[0] for line in now} - known):
        kind = field.partition(".")[0]
        if kind in listed and f"{field}: {MAY_BE_MISSING}" not in now:
            breaches.append(f"{field}: it is new and has no default, so no {kind} from before it can be read")
    return breaches


def check_saved_records(*, write: bool) -> int:
    lines = LIST.read_text().splitlines()
    notes = [line for line in lines if line.startswith("#")]
    listed = set(lines) - set(notes)
    now = readable_now()
    if breaches := breaches_of(listed, now):
        print("\n".join(breaches))
        return 1
    if write:
        LIST.write_text("\n".join([*notes, *sorted(listed | now)]) + "\n")
    elif now - listed:
        print("New, and not yet listed:", *sorted(now - listed), sep="\n  ")
        print("Run uv run python scripts/checks/saved_records.py write")
        return 1
    return 0


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["check"]:
            sys.exit(check_saved_records(write=False))
        case ["write"]:
            sys.exit(check_saved_records(write=True))
        case _:
            sys.exit("Usage: saved_records.py check | write")
