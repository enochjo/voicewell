from collections.abc import Iterator, Sequence

from lint.breach import Breach
from lint.reached import imported_into, reached_by
from lint.rules import stands_in
from lint.typed import TypedFile

_OUTSIDE = frozenset(
    {
        *("aiohttp", "anthropic", "asyncio.create_subprocess_exec", "asyncio.create_subprocess_shell"),
        *("asyncio.open_connection", "asyncio.start_server", "boto3", "botocore", "ftplib", "http.client", "httpx"),
        *("httpx2", "multiprocessing", "os.environ", "os.environb", "os.getenv", "os.popen", "os.putenv", "os.system"),
        *("requests", "smtplib", "socket", "sqlite3", "stripe", "subprocess", "urllib.request", "websockets"),
    }
)
_ONLY_A_TYPE = frozenset({"sqlite3.Connection", "sqlite3.Error", "sqlite3.Row"})
_STARTS_A_PROGRAM = frozenset({"__main__", "command", "main"})


def reaches_outside(files: Sequence[TypedFile]) -> Iterator[Breach]:
    for file in files:
        if stands_in(file.path) or file.path.name == "adapter.py" or file.path.stem in _STARTS_A_PROGRAM:
            continue
        imported = imported_into(file)
        for node in file.nodes:
            for said, line in reached_by(file, node, imported=imported, banned=_OUTSIDE):
                if said not in _ONLY_A_TYPE:
                    says = (
                        f"{said} reaches outside from here, where no fake can stand in. Reach it in an adapter, through a "
                        "port, or hand in what it says"
                    )
                    yield Breach("outside", file.path, line, f"{file.module}: {_first(said)}", says)


def _first(said: str) -> str:
    return next(one for one in _OUTSIDE if said == one or said.startswith(f"{one}."))
