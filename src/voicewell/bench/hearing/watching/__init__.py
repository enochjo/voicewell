"""Watching: one side of a Hearing run, as its run folder keeps it, shown on the Watching page in step with a Phone's
Recording. It plays nothing. The page, in page/, is built apart from the Phone page, so it never ships with the Front
desk."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import get_args

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.bench.hearing.watching.watching_file import (
    WATCHING_FILE,
    Side,
    Watched,
    WatchingFile,
    read_watching,
    written,
)
from voicewell.bench.stopped import Stopped

# The Watching page, built by scripts/bench watch before it serves it.
_PAGE = Path(__file__).parent / "page" / "dist"
_HEARING = "hearing"
_SIDES: tuple[Side, ...] = get_args(Side.__value__)


def watching_page(asked: Sequence[str], runs: Path) -> Starlette:
    """The Watching page of the side `asked` names, a run folder or the name of a run kept in `runs`, then before or after,
    and each Phone's Recording to stream. Raises Stopped, in one short line, for a side it can't show."""
    match asked:
        case [named, side] if side in _SIDES:
            pass
        case _:
            raise Stopped(f"Give scripts/bench watch a run folder and a side: {' or '.join(_SIDES)}.")
    run = Path(named) if Path(named).is_dir() else runs / named
    if not run.is_dir():
        raise Stopped(f"No run {named} in the Bench folder's runs, nor such a folder.")
    played = run / side
    route = json.loads((played / "results.json").read_text())["route"]
    if route != _HEARING:
        raise Stopped(
            f"Watching shows only the Hearing route; the {side} side of {run.name} read {route.capitalize()}."
        )
    if not (played / WATCHING_FILE).exists():
        raise Stopped(f"The {side} side of {run.name} kept no Watching file: its code is older than Watching files.")
    kept = read_watching((played / WATCHING_FILE).read_text(), WatchingFile)
    comparison = run / "comparison.json"
    kept_from = json.loads(comparison.read_text())["before"]["kept_from"] if comparison.exists() else None
    shown = Watched(**vars(kept), run=run.name, side=side, kept_from=kept_from if side == "before" else None)
    recordings = {(clip.name, phone.name): phone.recording_file for clip in kept.clips for phone in clip.phones}

    async def watched(_request: Request) -> Response:
        return Response(written(shown), media_type="application/json")

    async def recording(request: Request) -> Response:
        file = recordings.get((request.path_params["clip"], request.path_params["phone"]))
        return PlainTextResponse("No such Recording", 404) if file is None else FileResponse(file)

    return Starlette(
        routes=[
            Route("/watched", watched),
            Route("/recordings/{clip}/{phone}", recording),
            Mount("/", StaticFiles(directory=_PAGE, html=True, check_dir=False)),
        ]
    )
