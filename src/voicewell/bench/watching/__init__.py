"""Watching: a whole run of either route, both its sides at once, as its run folder keeps them, with its Flags, shown
on the Watching page, a Hearing run in step with a Phone's Recording. It plays nothing. The page, in page/, is built
apart from the Phone page, so it never ships with the Front desk."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.bench.stopped import Stopped
from voicewell.bench.watching.flags import flagged
from voicewell.bench.watching.whole_run import whole_run
from voicewell.bench.watching_file import (
    WATCHING_FILE,
    Watched,
    WatchedHearingRun,
    WatchedHearingSide,
    WatchedTranslationRun,
    WatchedTranslationSide,
    read_watching,
    written,
)

# The Watching page, built by scripts/bench watch before it serves it.
_PAGE = Path(__file__).parent / "page" / "dist"


def watching_page(asked: Sequence[str], runs: Path) -> Starlette:
    """The Watching page of the run `asked` names, a run folder or the name of a run kept in `runs`, and each Phone's
    Recording to stream. Raises Stopped, in one short line, for a run it can't show."""
    match asked:
        case [named]:
            pass
        case _:
            raise Stopped("Give scripts/bench watch a run folder, or the name of a run.")
    run = Path(named) if Path(named).is_dir() else runs / named
    if not run.is_dir():
        raise Stopped(f"No run {named} in the Bench folder's runs, nor such a folder.")
    shown = _watched(run)
    recordings = {
        (clip.name, phone.name): phone.recording_file
        for side in ((shown.before, shown.after) if isinstance(shown, WatchedHearingRun) else ())
        for clip in side.clips
        for phone in clip.phones
    }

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


def _watched(run: Path) -> Watched:
    """What Watching shows of `run`, raising Stopped, in one line, for a run it can't show."""
    before, after = _results(run, "before"), _results(run, "after")
    if after["route"] == "hearing":
        hearing = _side(run, "before", WatchedHearingSide), _side(run, "after", WatchedHearingSide)
        compared = _comparison(run)
        return WatchedHearingRun(
            run.name,
            compared["before"]["kept_from"],
            whole_run(before, after, compared),
            flagged(*hearing),
            "hearing",
            *hearing,
        )
    translation = _side(run, "before", WatchedTranslationSide), _side(run, "after", WatchedTranslationSide)
    compared = _comparison(run)
    return WatchedTranslationRun(
        run.name,
        compared["before"]["kept_from"],
        whole_run(before, after, compared),
        flagged(*translation),
        "translation",
        *translation,
    )


def _side[Side: (WatchedHearingSide, WatchedTranslationSide)](run: Path, side: str, route: type[Side]) -> Side:
    """The Watching file `side` of `run` kept, raising Stopped, in one line, when older code kept none or another
    layout."""
    try:
        return read_watching((run / side / WATCHING_FILE).read_text(), route)
    except (FileNotFoundError, ValueError) as older:
        raise Stopped(
            f"The {side} side of {run.name} was played by code older than this Watching page; read its plan again to "
            "watch it."
        ) from older


def _comparison(run: Path) -> dict[str, Any]:
    """`run`'s comparison, raising Stopped, in one line, for a run stopped before it compared its sides."""
    try:
        compared: dict[str, Any] = json.loads((run / "comparison.json").read_text())
    except FileNotFoundError as stopped:
        raise Stopped(f"{run.name} stopped before comparing its sides, so there is nothing to watch.") from stopped
    return compared


def _results(run: Path, side: str) -> dict[str, Any]:
    results: dict[str, Any] = json.loads((run / side / "results.json").read_text())
    return results
