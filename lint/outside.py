import ast
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePath

from lint.breach import Breach
from lint.reached import imported_into, whole_name
from lint.rules import is_test
from lint.typed import TypedFile

_ANYWHERE = (
    *("argparse", "array", "base64", "bisect", "collections", "contextlib", "dataclasses", "datetime", "decimal"),
    *("enum", "errno", "fractions", "functools", "hashlib", "heapq", "hmac", "io.BytesIO", "itertools", "json"),
    *("logging.getLogger", "math", "operator", "pathlib", "re", "statistics", "string", "sys.exit", "textwrap"),
    *("types", "typing", "unicodedata", "urllib.parse"),
    *("asyncio.CancelledError", "asyncio.Event", "asyncio.Future", "asyncio.Lock", "asyncio.Queue", "asyncio.Task"),
    *("asyncio.TaskGroup", "asyncio.gather", "asyncio.get_running_loop", "asyncio.shield"),
    *("httpx2.AsyncBaseTransport", "httpx2.HTTPError", "httpx2.HTTPStatusError", "httpx2.TransportError"),
    *("httpx2.ConnectError", "httpx2.ReadTimeout", "httpx2.TimeoutException", "httpx2.codes"),
    *("numpy", "starlette", "torch", "torchaudio", "typing_extensions", "voicewell"),
)
_NOT_EVEN_THERE = (
    *("datetime.date.today", "datetime.datetime.now", "datetime.datetime.today", "datetime.datetime.utcnow"),
    *("numpy.fromfile", "numpy.load", "numpy.random", "numpy.save", "torch.load", "torch.normal", "torch.rand"),
    *("torch.manual_seed", "torch.randint", "torch.randn", "torch.randperm", "torch.save", "torch.cuda"),
    *("starlette.staticfiles", "starlette.responses.FileResponse"),
)
_OF_THE_LANGUAGE = frozenset({"breakpoint", "compile", "eval", "exec", "input", "open", "print"})
_OFFERED_BY: Mapping[str, frozenset[str]] = {
    "asyncio.events.AbstractEventLoop": frozenset({"create_future"}),
    "pathlib.Path": frozenset(
        {
            *("anchor", "is_absolute", "is_relative_to", "joinpath", "match", "name", "parent", "parents", "parts"),
            *("relative_to", "stem", "suffix", "suffixes", "with_name", "with_stem", "with_suffix"),
        }
    ),
    "random.Random": frozenset(),
}


_OF_A_FILE = ("pathlib.Path",)
_LOOPS_CLOCK = "asyncio.events.AbstractEventLoop.time"
_PLAYED = ("voicewell.faked_voicewell", "voicewell.front_desk.trials")
_RUN_PROGRAMS = ("voicewell.test_benchmark", "voicewell.test_front_desk")
_TESTS_LEAVE_ALONE = ("socket", "subprocess")


@dataclass(frozen=True)
class _Allowed:
    reaches: tuple[str, ...]
    because: str


_A_PROGRAM = "it starts a program: its words, its settings and the real things outside are handed in from here"
_SPEAKS_AND_STARTS = ("asyncio.run", "httpx2.AsyncHTTPTransport", "os.environ", "print", "sys.argv", "sys.stderr")
_GIVEN_TO_ALL = frozenset(_SPEAKS_AND_STARTS)
_A_PLAY = "it is outside for whatever is played, so it makes up what the real thing would say"
_LUCK = ("random.Random",)
_ITS_MODELS = "the models it hears with are read from the disk, onto the GPU"
_MARKS = "nobody may guess what it makes, and a test reads it from what is sent"
_JOBS: Mapping[str, _Allowed] = {
    "voicewell.benchmark": _Allowed(
        (*_OF_A_FILE, "soundfile"), "a Room is a folder of files, and this is the one module that reads and writes them"
    ),
    "voicewell.benchmark.command": _Allowed(_SPEAKS_AND_STARTS, _A_PROGRAM),
    "voicewell.benchmark.playing": _Allowed(("numpy.random",), "a silent room hums, always with the same noise"),
    "voicewell.benchmark.renting": _Allowed(
        (*_OF_A_FILE, "print", "tarfile"), "it carries Rooms to a rented GPU and back, and says how far that has got"
    ),
    "voicewell.benchmark.rooms.cloner.adapter": _Allowed(
        ("huggingface_hub", "omnivoice", *_OF_A_FILE, "soundfile", "tarfile", "torch.cuda", "torch.manual_seed"),
        "it is the model that speaks as someone else, with the recordings it learns them from",
    ),
    "voicewell.benchmark.rooms.making": _Allowed(
        ("numpy.random", "pyroomacoustics"), "it works out how a room echoes, always with the same noise"
    ),
    "voicewell.benchmark.rooms.script": _Allowed(_OF_A_FILE, "it reads the script that a person wrote for a Room"),
    "voicewell.faked_voicewell": _Allowed(
        (
            *("asyncio.run", "asyncio.sleep", "asyncio.subprocess", "asyncio.timeout", "asyncio.to_thread"),
            *("asyncio.wait", "asyncio.wait_for", "asyncio.create_subprocess_exec", _LOOPS_CLOCK, "httpx2.AsyncClient"),
            *("logging.WARNING", "os.environ", *_OF_A_FILE, "print", "secrets", "starlette.responses.FileResponse"),
            *("subprocess", "sys.stderr", "tempfile"),
        ),
        "a person or the simulated iPhone uses it in real time, on this machine, and nothing deployed loads it",
    ),
    "voicewell.front_desk.accounts": _Allowed(("secrets",), _MARKS),
    "voicewell.front_desk.accounts.google.adapter": _Allowed(("jwt",), "it checks what Google signed"),
    "voicewell.front_desk.command": _Allowed(_SPEAKS_AND_STARTS, _A_PROGRAM),
    "voicewell.front_desk.database": _Allowed(
        ("asyncio.to_thread", "os.fsync", "os.link", *_OF_A_FILE, "sqlite3", "tempfile"),
        "it alone opens the database, and copies it to the Home shelf",
    ),
    "voicewell.front_desk.faked": _Allowed(("httpx2",), _A_PLAY),
    "voicewell.front_desk.main": _Allowed(
        (*_SPEAKS_AND_STARTS, "logging.INFO", *_OF_A_FILE, "starlette.staticfiles", "uvicorn"), _A_PROGRAM
    ),
    "voicewell.front_desk.sessions.kept": _Allowed(("secrets",), _MARKS),
    "voicewell.front_desk.trials": _Allowed(
        ("asyncio.run", "concurrent.futures", "httpx2", "logging", "print", *_LUCK, "tempfile"),
        "random evenings are drawn by luck, told apart by their number, and nothing deployed loads them",
    ),
    "voicewell.gpus.code": _Allowed(
        (*_OF_A_FILE, "tarfile"), "it packs the checkout it runs from, for a rented GPU to run the same code"
    ),
    "voicewell.gpus.command": _Allowed(_SPEAKS_AND_STARTS, _A_PROGRAM),
    "voicewell.gpus.runpod.adapter": _Allowed(
        ("httpx2.AsyncHTTPTransport", "os.environ"),
        "the cloud holds the owner's key in its proxy, and says where that is",
    ),
    "voicewell.played_phone": _Allowed(
        ("asyncio.timeout", "websockets"),
        "it is a Phone, so it speaks to a session over the web, and gives up in real time",
    ),
    "voicewell.session": _Allowed(("uuid.uuid4",), "it names each Enrolled voice as no other Group does"),
    "voicewell.session.connections": _Allowed(("secrets",), _MARKS),
    "voicewell.session.listener.adapter": _Allowed(
        ("asyncio.to_thread", "os.sched_getaffinity", *_OF_A_FILE, "sys.platform", "torch.cuda"),
        "it asks what the GPU's machine has, and hears on a thread so that nobody waits for it",
    ),
    "voicewell.session.listener.diarizer": _Allowed(("transformers",), _ITS_MODELS),
    "voicewell.session.listener.speech_models": _Allowed(("transformers",), _ITS_MODELS),
    "voicewell.session.main": _Allowed((*_SPEAKS_AND_STARTS, "logging.INFO", "uvicorn"), _A_PROGRAM),
    "voicewell.shared.clock.adapter": _Allowed(
        ("asyncio.sleep", "datetime.datetime.now", "time.perf_counter"), "it is the clock that all others ask"
    ),
    "voicewell.shared.home_shelf.adapter": _Allowed(("boto3", "botocore"), "it is the Home shelf's own way to Tigris"),
    "voicewell.shared.locks": _Allowed(
        ("fcntl", "os.environ", *_OF_A_FILE, "print", "sys.stderr"),
        "it alone locks files, tells who waits, and hears from the entry command where to log that",
    ),
    "voicewell.shared.machine_memory": _Allowed(
        ("os.environ", "os.getpid", "os.sysconf", *_OF_A_FILE, "time.sleep"),
        "every run on this machine shares its memory through one folder and one setting, and waits in turn",
    ),
    "voicewell.shared.serving": _Allowed(
        ("asyncio.wait", "socket", "uvicorn"),
        "it is the one module that listens on this machine, and a fake would hear nobody",
    ),
    "voicewell.shared.settings": _Allowed(("logging.basicConfig",), "it says once how a program logs"),
    "voicewell.shared.shipped": _Allowed(_OF_A_FILE, "it is the one way to read a file shipped beside the code"),
    "voicewell.shared.tasks": _Allowed(
        ("asyncio.FIRST_COMPLETED", "asyncio.create_task", "asyncio.wait", "asyncio.wait_for"),
        "every task begins and ends here, so that none fails unheard",
    ),
    "voicewell.shared.voiceprints": _Allowed(("huggingface_hub", "torch.load"), _ITS_MODELS),
    "voicewell.shared.web": _Allowed(
        ("httpx2.AsyncClient", "httpx2.Response"),
        "every answer from outside comes through it, so none is taken unchecked",
    ),
    "voicewell.shared.wire": _Allowed(("sqlite3.Cursor",), "it reads a row into a record, as it reads all else"),
}


def reaches_outside(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file, reached, line in _reaching(files):
        may_test_so = is_test(file.path) and (
            not _is_in(reached, _TESTS_LEAVE_ALONE) or _is_in(file.module, _RUN_PROGRAMS)
        )
        if not may_test_so and not _jobs_of(file.module, reached=reached):
            says = (
                f"{reached} reaches the machine, the clock, luck or the net, and that is no job of {file.module}. Ask the "
                "module whose job it is, which lint/outside.py names, or have the caller hand in what it says"
            )
            yield Breach("outside", file.path, line, f"{file.module}: {reached}", says)


def jobs_no_longer_done(files: Sequence[TypedFile]) -> Iterator[Breach]:
    done = {job for file, reached, _ in _reaching(files) for job in _jobs_of(file.module, reached=reached)}
    for home, job in _JOBS.items():
        if idle := {each for each in job.reaches if (home, each) not in done} - _GIVEN_TO_ALL:
            says = f"{home} no longer reaches {', '.join(sorted(idle))}, though {job.because}. Take that out"
            yield Breach("outside", PurePath("lint/outside.py"), 1, home, says)


def _reaching(files: Sequence[TypedFile]) -> Iterator[tuple[TypedFile, str, int]]:
    for file in files:
        if file.path.parts[0] == "src" and file.path.name != "fake.py":
            yield from ((file, reached, line) for reached, line in _reached_in(file))


def _jobs_of(module: str, *, reached: str) -> set[tuple[str, str]]:
    return {(home, each) for home in _homes_of(module) for each in _JOBS[home].reaches if _is_in(reached, (each,))}


def _homes_of(module: str) -> list[str]:
    played = [home for home in _PLAYED if _is_in(module, (home,))]
    return played or [home for home in _JOBS if home == module]


def stays_inside(whole: str) -> bool:
    return _is_in(whole, _ANYWHERE) and not _is_in(whole, _NOT_EVEN_THERE)


def _is_in(name: str, homes: Sequence[str]) -> bool:
    return any(name == home or name.startswith(f"{home}.") for home in homes)


def _reached_in(file: TypedFile) -> Iterator[tuple[str, int]]:
    imported = imported_into(file)
    for node in (each for each in file.nodes if isinstance(each, ast.Name | ast.Attribute)):
        whole = whole_name(file, node, imported)
        if whole is not None and not stays_inside(whole):
            yield whole, node.lineno
        if isinstance(node, ast.Attribute):
            yield from ((f"{base}.{node.attr}", node.lineno) for base in _that_offers_less(file, node))
        elif node.id in _OF_THE_LANGUAGE and node.id not in imported:
            yield node.id, node.lineno


def _that_offers_less(file: TypedFile, node: ast.Attribute) -> Iterator[str]:
    bases = {base.fullname for made in file.classes_of(node.value) for base in made.mro}
    yield from (base for base in bases & _OFFERED_BY.keys() if node.attr not in _OFFERED_BY[base])
    yield from (base for base in bases if f"{base}.{node.attr}" in _NOT_EVEN_THERE)
