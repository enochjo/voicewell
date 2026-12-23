"""The Viewer served: a whole run, beside the last run it was compared with, as their run folders keep them, with its
Errors, shown in step with a Phone's Recording."""

from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.benchmark.run import RunFolder
from voicewell.benchmark.run.comparison import marks
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer.errors import errors_found
from voicewell.benchmark.viewer.first_view import first_view, worst_estimated
from voicewell.benchmark.viewer.sent import ViewerLanguage, ViewerRun
from voicewell.benchmark.viewer_file import written
from voicewell.shared import languages

# The Viewer, built by scripts/bench view before it serves it.
_PAGE = Path(__file__).parent / "page" / "dist"


def viewer_page(named: str, runs: Path) -> Starlette:
    """The Viewer of the run `named`, a run folder or a run's name in `runs`, and each Phone's Recording to stream.
    Raises Stopped, in one short line, for a run it can't show."""
    run = Path(named) if Path(named).is_dir() else runs / named
    if not run.is_dir():
        raise Stopped(f"No run {named} in the Benchmark folder's runs, nor such a folder.")
    shown = _viewed(run)
    recordings = {
        (clip.name, phone.name): phone.recording_file
        for viewer_file in (shown.last_run, shown.this_run)
        for clip in (() if viewer_file is None else viewer_file.clips)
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


def _viewed(path: Path) -> ViewerRun:
    """What the Viewer shows of the run in `path`, beside its last run if that is still kept, raising Stopped, in one line,
    for a run it can't show."""
    run = RunFolder.whole(path)
    this_run = run.viewer_file()
    last, compared_with = run.compared_with()
    last_run = None if last is None else last.viewer_file()
    metrics = run.metrics
    direction = metrics.identity.direction
    errors = errors_found(last_run, this_run, metrics)
    moved = marks(metrics, None if last is None else last.results, run.results)
    codes = (metrics.identity.source, *(() if direction is None else (direction.target,)))
    return ViewerRun(
        path.name,
        metrics.identity.part,
        compared_with,
        run.config_said,
        tuple(ViewerLanguage(code, languages.english_name(code)) for code in codes),
        moved,
        errors,
        first_view(this_run, metrics, moved, errors, last is not None),
        worst_estimated(this_run),
        last_run,
        this_run,
    )
