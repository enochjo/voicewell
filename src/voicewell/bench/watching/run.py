"""The command scripts/bench watch: the Watching page, showing the newest Bench run's saved screens of each language
(ADR 159)."""

import asyncio
import os
import socket
import webbrowser
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.bench.command_line import ON_THE_MAC, parser
from voicewell.bench.mac import RUNS
from voicewell.bench.report import newest_saved_run, recording_file
from voicewell.bench.settings import MacBenchFolder
from voicewell.settings import read_settings
from voicewell.startups import log_to_output

# The Watching page, built by scripts/bench watch before it serves it, apart from the Phone page's build (ADR 158).
PAGE = Path(__file__).parent / "page" / "dist"


def watching_page(runs: Path) -> Starlette:
    """The Watching page and what it asks for: the newest saved run in `runs` read as heard, and the newest
    translated into Korean, each with every Test clip's screens; and a Phone's Recording, which the browser streams."""
    saved = {"english": newest_saved_run(runs, translated=False), "korean": newest_saved_run(runs, translated=True)}

    async def shown(_request: Request) -> Response:
        return JSONResponse({language: None if run is None else vars(run) for language, run in saved.items()})

    async def recording(request: Request) -> Response:
        run = saved.get(request.path_params["language"])
        file = None if run is None else recording_file(run, request.path_params["clip"], request.path_params["phone"])
        return PlainTextResponse("No such Recording", 404) if file is None else FileResponse(file)

    return Starlette(
        routes=[
            Route("/runs", shown),
            Route("/recordings/{language}/{clip}/{phone}", recording),
            Mount("/", StaticFiles(directory=PAGE, html=True)),
        ]
    )


def main() -> None:
    """scripts/bench watch: serves the Watching page on the Mac alone and opens it in the browser, until stopped."""
    log_to_output(ON_THE_MAC)
    parser().parse_args()
    page = watching_page(read_settings(os.environ, MacBenchFolder).folder / RUNS)
    listening = socket.create_server(("127.0.0.1", 0))
    address = f"http://127.0.0.1:{listening.getsockname()[1]}/"
    print(f"Watching at {address}. Ctrl-C stops it.", flush=True)
    webbrowser.open(address)
    asyncio.run(uvicorn.Server(uvicorn.Config(page, lifespan="off", log_level="warning")).serve(sockets=[listening]))
