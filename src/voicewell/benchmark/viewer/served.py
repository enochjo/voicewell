"""The Viewer served: a whole run, beside the last run it was compared with, as their run folders keep them, with its
Errors, shown in step with a Phone's Recording."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell import languages
from voicewell.benchmark.comparison import NO_LAST_RUN, LastRun, config_said, kept_whole, results_of
from voicewell.benchmark.diarization import DiarizationMetrics
from voicewell.benchmark.part import Metrics
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.translation import TranslationMetrics
from voicewell.benchmark.viewer.first_view import Played, first_view, worst_estimated
from voicewell.benchmark.viewer.errors import errors_found
from voicewell.benchmark.viewer.whole_run import whole_run
from voicewell.benchmark.viewer.file import (
    LAYOUT,
    VIEWER_FILE,
    SentToViewer,
    ViewerFile,
    ViewerRun,
    ViewerLanguage,
    read_viewer_file,
    written,
)

# Each part's Metrics, by its name, as a run's results keep it.
_METRICS: dict[str, type[Metrics]] = {metrics.part: metrics for metrics in (DiarizationMetrics, TranslationMetrics)}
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


@dataclass(frozen=True)
class _LastRun:
    """The last run a run was compared with, as its own folder still keeps it: its Viewer file and results."""

    viewer_file: ViewerFile
    results: dict[str, Any]


def _viewed(run: Path) -> SentToViewer:
    """What the Viewer shows of `run`, beside its last run if that is still kept, raising Stopped, in one line, for a
    run it can't show."""
    now, named = kept_whole(run)
    this_run = _viewer_file(run)
    last, compared_with = _last_run(run, named)
    metrics = _METRICS[now["part"]].of(now)
    source, target = metrics.source, metrics.target
    errors = errors_found(None if last is None else last.viewer_file, this_run, source, target, metrics.clause_rules)
    marks = whole_run(metrics, None if last is None else last.results, now)
    first = first_view(
        Played(
            source,
            marks,
            metrics.headline,
            errors,
            this_run.clips[0].name,
            {clip.name: clip.condition for clip in this_run.clips},
            last is not None,
        )
    )
    return ViewerRun(
        run.name,
        metrics.identity.part,
        metrics.identity.direction,
        compared_with,
        config_said(now),
        tuple(ViewerLanguage(code, languages.english_name(code)) for code in (source, target) if code is not None),
        (source,),
        marks,
        errors,
        first,
        worst_estimated(this_run),
        None if last is None else last.viewer_file,
        this_run,
    )


def _last_run(run: Path, named: LastRun | None) -> tuple[_LastRun | None, str]:
    """The last run `run` was compared with, `named`, from its own folder beside `run`, and the line naming it; None,
    and a line saying so, when there was none or its folder is gone."""
    if named is None:
        return None, NO_LAST_RUN
    folder = run.parent / named.run
    if not folder.is_dir():
        return (
            None,
            f"Run {named.run}, which this run was compared with, is no longer kept, so it is compared with nothing.",
        )
    return _LastRun(_viewer_file(folder), results_of(folder)), named.said()


def _viewer_file(run: Path) -> ViewerFile:
    """The Viewer file of `run`; raises Stopped, in one line, when it isn't in this Viewer's layout."""
    try:
        return read_viewer_file((run / VIEWER_FILE).read_text(), ViewerFile)
    except (FileNotFoundError, ValueError) as unreadable:
        raise Stopped(
            f"{run.name} has no Viewer file in layout {LAYOUT}, the only one this Viewer reads; play it again to view it."
        ) from unreadable
