"""The Viewer served: a whole run, beside the last run it was compared with, as their folders keep them, with its Errors, shown in
step with a Phone's Recording."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.benchmark.parts.metric import WholeRunMark
from voicewell.benchmark.parts.part import BenchmarkPart, Metrics
from voicewell.benchmark.viewer.errors import ErrorFound, errors_found
from voicewell.benchmark.viewer.first_view import FirstView, WorstEstimated, first_view, marks, worst_estimated
from voicewell.benchmark.viewer.kept import ViewerFile
from voicewell.shared.languages import LANGUAGES
from voicewell.shared.wire import written

# The Viewer's page, built by scripts/bench view before it serves it.
_PAGE = Path(__file__).parent / "page" / "dist"


@dataclass(frozen=True)
class KeptRun:
    """What a run kept: its results, as its folder holds them, and its Viewer file."""

    results: Mapping[str, Any]
    file: ViewerFile


@dataclass(frozen=True)
class ViewerLanguage:
    """A language of a run: its code, and its name in English, as the Viewer labels it."""

    code: str
    name: str


@dataclass(frozen=True)
class ViewerRun:
    """What the Viewer shows of a run: its folder's name and its part; the lines naming the last run, or saying there is
    none, and its Config; its Source language, then any Target language; how each figure moved; its Errors, in order; what
    it shows first; its worst-estimated Clauses; and the last run's Viewer file, None for none, and its own."""

    run: str
    benchmark: BenchmarkPart
    compared_with: str
    config: str
    languages: tuple[ViewerLanguage, ...]
    whole_run: tuple[WholeRunMark, ...]
    errors: tuple[ErrorFound, ...]
    first_view: FirstView
    worst_estimated: tuple[WorstEstimated, ...]
    last_run: ViewerFile | None
    this_run: ViewerFile


def viewer_page(
    name: str, metrics: Metrics, compared_with: str, config: str, last: KeptRun | None, this: KeptRun
) -> Starlette:
    """The Viewer of the run `name`, read by `metrics`: `this`, beside the `last` run it was compared with, if that is still kept,
    with the lines naming that and its Config; and each Phone's Recording to stream."""
    direction = metrics.identity.direction
    last_file = None if last is None else last.file
    errors = errors_found(last_file, this.file, metrics.identity)
    moved = marks(metrics, None if last is None else last.results, this.results)
    codes = (metrics.identity.source, *(() if direction is None else (direction.target,)))
    shown = ViewerRun(
        name,
        metrics.identity.part,
        compared_with,
        config,
        tuple(ViewerLanguage(code, LANGUAGES[code].english_name) for code in codes),
        moved,
        errors,
        first_view(this.file, metrics, moved, errors, last is not None),
        worst_estimated(this.file),
        last_file,
        this.file,
    )
    recordings = {
        (clip.name, phone.name): phone.recording_file
        for file in (last_file, this.file)
        if file is not None
        for clip in file.clips
        for phone in clip.phones
    }

    async def viewed(_request: Request) -> Response:
        return Response(written(shown), media_type="application/json")

    async def recording(request: Request) -> Response:
        file = recordings.get((request.path_params["clip"], request.path_params["phone"]))
        return PlainTextResponse("No such Recording", 404) if file is None else FileResponse(file)

    return Starlette(
        routes=[
            Route("/viewed", viewed),
            Route("/recordings/{clip}/{phone}", recording),
            Mount("/", StaticFiles(directory=_PAGE, html=True, check_dir=False)),
        ]
    )
