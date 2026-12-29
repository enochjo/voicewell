import ast
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet

from mypy.nodes import Decorator, FuncDef, TypeInfo
from mypy.types import CallableType, Instance, NoneType, Type, get_proper_type

from lint.breach import Breach
from lint.machines import machines_in
from lint.reached import imported_into, reached_by
from lint.typed import Function, TypedFile, everything_in, functions_by_name
from lint.unions import Classes, fields_of, is_a_record

_DECIDE = ("voicewell.session.conversation", "voicewell.session.taps")
_ONLY_WORK_THINGS_OUT = frozenset(
    {
        *("array", "bisect", "collections", "dataclasses", "datetime", "decimal", "enum", "fractions", "functools"),
        *("heapq", "itertools", "json", "logging", "math", "numpy", "re", "statistics", "string", "textwrap", "typing"),
        *("typing_extensions", "unicodedata", "voicewell"),
    }
)
_REACHES_OUT = frozenset(
    {
        *("asyncio", "concurrent", "ftplib", "glob", "http", "httpx2", "importlib", "io", "multiprocessing", "os"),
        *("pathlib", "platform", "queue", "random", "sched", "secrets", "select", "selectors", "shutil", "signal"),
        *("smtplib", "socket", "sqlite3", "ssl", "starlette", "subprocess", "sys", "tempfile", "threading", "time"),
        *("urllib", "uuid", "uvicorn", "websockets"),
    }
)
_REACHES_OUT_IN = frozenset(
    {
        *("datetime.date.today", "datetime.datetime.now", "datetime.datetime.today", "datetime.datetime.utcnow"),
        *("numpy.fromfile", "numpy.load", "numpy.random", "numpy.save", "torch.load", "torch.normal", "torch.rand"),
        *("torch.randint", "torch.randn", "torch.randperm", "torch.save"),
    }
)
_BUILT_IN = frozenset({"__import__", "breakpoint", "eval", "exec", "input", "open", "print"})
_TOLD_BY_A_CLOCK = frozenset({"builtins.float", "builtins.int", "datetime.datetime", "datetime.timedelta"})
_GIVES_ONE_BY_ONE = frozenset({"typing.AsyncIterator", "typing.Generator", "typing.Iterator"})
_INSTEAD = "Ask for it through a port, as Asks does, and be told the answer"


def deciders_that_reach_out(classes: Classes) -> Iterator[Breach]:
    files = {file.module: file for file in classes.files}
    functions = functions_by_name(classes.files)
    homes = {machine.home for machine in machines_in(classes) if files[machine.home].path.parts[0] == "src"}
    deciders = {*_DECIDE, *homes} & files.keys()
    reached = {name for name, (file, _) in functions.items() if file.module in deciders}
    to_follow = list(reached)
    while to_follow:
        file, function = functions[to_follow.pop()]
        found = {name for node in ast.walk(function) for name in _asked_by(file, node, functions)}
        deciders |= {name for node in ast.walk(function) for name in _keepers_made(file, node, classes)}
        new = found | {name for name, (file, _) in functions.items() if file.module in deciders}
        to_follow += new - reached
        reached |= new
    ports = _ports_of(classes)
    for module in sorted(deciders):
        yield from _reaches_out(files[module])
        yield from _given_a_port(files[module], ports)
    yield from _answered_at_once([files[module] for module in sorted(deciders)], files)
    for name in sorted(reached):
        file, function = functions[name]
        if file.module not in deciders and (said := next(_reached_in(file, function), None)) is not None:
            yield from _is_led_outside([files[module] for module in sorted(deciders)], name, said=said)


def _asked_by(file: TypedFile, node: ast.AST, functions: Mapping[str, object]) -> Iterator[str]:
    names = list[str]()
    if isinstance(node, ast.Name | ast.Attribute):
        names += [file.asked(node), file.full_name(node)]
        names += [f"{made.fullname}.{step}" for made in file.classes_said(node) for step in made.names if "__" in step]
    if isinstance(node, ast.Attribute):
        names += [f"{base.fullname}.{node.attr}" for made in file.classes_of(node.value) for base in made.mro]
    yield from (name for name in names if name in functions)


def _keepers_made(file: TypedFile, node: ast.AST, classes: Classes) -> Iterator[str]:
    if isinstance(node, ast.Call):
        for made in file.classes_said(node.func):
            is_a_keeper = made.fullname in classes.ours and not is_a_record(made)
            if is_a_keeper and _program(made.module_name) == _program(file.module):
                yield made.module_name


def _program(module: str) -> list[str]:
    return module.split(".")[:2]


def _reaches_out(file: TypedFile) -> Iterator[Breach]:
    imported = imported_into(file)
    for module, line in dict.fromkeys(imported.values()):
        if module.partition(".")[0] not in _ONLY_WORK_THINGS_OUT:
            says = f"This decides, and {module} waits, draws luck or touches the machine"
            yield _breach(file, line, about=module, says=says)
    for node in file.nodes:
        if isinstance(node, ast.Await | ast.AsyncFor | ast.AsyncWith):
            says = "This decides, and waits halfway, while others change things"
            yield _breach(file, node.lineno, about="await", says=says)
        for said, line in (
            *_built_in(node, imported),
            *reached_by(file, node, imported=imported, banned=_REACHES_OUT_IN),
        ):
            says = f"This decides, and {said} isn't worked out from what it is told"
            yield _breach(file, line, about=said, says=says)


def _given_a_port(file: TypedFile, ports: AbstractSet[str]) -> Iterator[Breach]:
    given = [(held, line) for (line, _), signature in file.signatures.items() for held in signature.arg_types]
    given += [(held, line) for line, made in file.classes.items() for held in fields_of(made).values()]
    for held, line in given:
        for value in everything_in(held, into_functions=True):
            if isinstance(value, Instance) and (value.type.fullname in ports or _is_a_clock(value.type)):
                says = f"This decides, and the {value.type.name} it is given reaches outside or tells the time"
                yield _breach(file, line, about=value.type.fullname, says=says)
            elif (isinstance(value, CallableType) and _tells_the_time(value)) or _gives_times(value):
                says = "This decides, and a function it is given tells the time, or draws luck"
                yield _breach(file, line, about="a function", says=says)


def _is_a_clock(port: TypeInfo) -> bool:
    asks = [kept.node.func if isinstance(kept.node, Decorator) else kept.node for kept in port.names.values()]
    given = [ask.type for ask in asks if isinstance(ask, FuncDef) and isinstance(ask.type, CallableType)]
    return port.is_protocol and any(len(ask.arg_types) == 1 and _gives_the_time(ask) for ask in given)


def _answered_at_once(deciders: Sequence[TypedFile], files: Mapping[str, TypedFile]) -> Iterator[Breach]:
    given = [held for file in deciders for signature in file.signatures.values() for held in signature.arg_types]
    held = [value for each in given for value in everything_in(each, into_functions=False)]
    for port in dict.fromkeys(value.type for value in held if isinstance(value, Instance)):
        if port.module_name in files and (told := _answers_at_once(port)) is not None:
            says = f"{port.name}.{told} answers what decides at once, with what is so outside just then"
            yield _breach(files[port.module_name], port.line, about=f"{port.fullname}.{told}", says=says)


def _answers_at_once(port: TypeInfo) -> str | None:
    asks = {name: kept.node.type for name, kept in port.names.items() if isinstance(kept.node, FuncDef)}
    signatures = {name: held for name, held in asks.items() if isinstance(held, CallableType)}
    answers_later = any(isinstance(each, CallableType) for held in signatures.values() for each in _given_to(held))
    if not port.is_protocol or not answers_later:
        return None
    return next((name for name, held in signatures.items() if not _tells_nothing(get_proper_type(held.ret_type))), None)


def _given_to(asked: CallableType) -> Sequence[Type]:
    return [get_proper_type(each) for each in asked.arg_types]


def _tells_nothing(given: Type) -> bool:
    is_an_id = isinstance(given, Instance) and given.type.is_newtype
    return is_an_id or isinstance(given, NoneType | CallableType)


def _gives_the_time(function: CallableType) -> bool:
    given = get_proper_type(function.ret_type)
    return isinstance(given, Instance) and given.type.fullname in _TOLD_BY_A_CLOCK


def _tells_the_time(function: CallableType) -> bool:
    given = get_proper_type(function.ret_type)
    is_a_moment = isinstance(given, Instance) and given.type.module_name == "datetime"
    return is_a_moment or (not function.arg_types and _gives_the_time(function))


def _gives_times(held: Type) -> bool:
    if not isinstance(held, Instance) or held.type.fullname not in _GIVES_ONE_BY_ONE:
        return False
    given = get_proper_type(held.args[0])
    return isinstance(given, Instance) and given.type.fullname in _TOLD_BY_A_CLOCK


def _ports_of(classes: Classes) -> set[str]:
    beside_an_adapter = {file.module.rpartition(".")[0] for file in classes.files if file.path.name == "adapter.py"}
    every = {made.fullname: made for file in classes.files for made in file.classes.values()}
    ports = {
        name
        for name, made in every.items()
        if (made.is_protocol and made.module_name in beside_an_adapter and _may_be_asked_at_once(made))
        or made.module_name.endswith((".adapter", ".fake"))
    }
    grown = True
    while grown:
        holds_one = {
            name
            for name, made in every.items()
            if name not in ports and not made.is_protocol
            for held in fields_of(made).values()
            for value in everything_in(held, into_functions=False)
            if isinstance(value, Instance) and value.type.fullname in ports
        }
        ports |= holds_one
        grown = bool(holds_one)
    return ports


def _may_be_asked_at_once(port: TypeInfo) -> bool:
    return any(isinstance(kept.node, FuncDef) and not kept.node.is_coroutine for kept in port.names.values())


def _reached_in(file: TypedFile, function: Function) -> Iterator[str]:
    imported = imported_into(file)
    for node in ast.walk(function):
        yield from (said for said, _ in _built_in(node, imported))
        yield from (
            said for said, _ in reached_by(file, node, imported=imported, banned=_REACHES_OUT | _REACHES_OUT_IN)
        )


def _is_led_outside(deciders: Sequence[TypedFile], name: str, *, said: str) -> Iterator[Breach]:
    whole, _, step = name.rpartition(".")
    says = f"This decides, and leads to {name}, which reaches {said}"
    for file in deciders:
        for one, line in imported_into(file).values():
            if one in {name, whole, whole.rpartition(".")[0]}:
                yield _breach(file, line, about=name, says=says)
        for node in file.nodes:
            if (
                isinstance(node, ast.Attribute)
                and node.attr == step
                and name in {f"{base.fullname}.{step}" for made in file.classes_of(node.value) for base in made.mro}
            ):
                yield _breach(file, node.lineno, about=name, says=says)


def _built_in(node: ast.AST, imported: Mapping[str, object]) -> Iterator[tuple[str, int]]:
    if isinstance(node, ast.Name) and node.id in _BUILT_IN and node.id not in imported:
        yield node.id, node.lineno


def _breach(file: TypedFile, line: int, *, about: str, says: str) -> Breach:
    return Breach("deciders", file.path, line, f"{file.module}: {about}", f"{says}. {_INSTEAD}")
