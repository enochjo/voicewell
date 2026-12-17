"""The Viewer: a whole run, beside the earlier run it was compared with, as their run folders keep them, with its Errors,
shown in the Viewer in step with a Phone's Recording. It plays nothing. The page, in page/, is built apart from the Phone
page, so it never ships with the Front desk."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell import languages
from voicewell.benchmark.run_folder import NO_EARLIER, Earlier, kept_whole, results_of
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer.first_view import Played, first_view, worst_estimated
from voicewell.benchmark.viewer.errors import errors_found
from voicewell.benchmark.viewer.whole_run import whole_run
from voicewell.benchmark.viewer_file import (
    LAYOUT,
    VIEWER_FILE,
    SentToViewer,
    ViewerDiarizationRun,
    ViewerDiarizationFile,
    ViewerLanguage,
    read_viewer_file,
    written,
)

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
        for viewer_file in (shown.earlier_run, shown.this_run)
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
class _EarlierRun:
    """The earlier run a run was compared with, as its own folder still keeps it: its Viewer file and results."""

    viewer_file: ViewerDiarizationFile
    results: dict[str, Any]


def _viewed(run: Path) -> SentToViewer:
    """What the Viewer shows of `run`, beside its earlier run if that is still kept, raising Stopped, in one line, for a
    run it can't show."""
    now, comparison = kept_whole(run)
    this_run = _viewer_file(run)
    earlier, compared_with = _earlier(run, comparison)
    # A Translation benchmark's one direction, as "eng_Latn→kor_Hang"; a Diarization benchmark's keeps none.
    source, target = now["direction"].split("→") if "direction" in now else (now["languages"], None)
    errors = errors_found(None if earlier is None else earlier.viewer_file, this_run, source, target)
    marks = whole_run(source, target, None if earlier is None else earlier.results, now)
    first = first_view(
        Played(
            source,
            marks,
            errors,
            this_run.clips[0].name,
            {clip.name: clip.condition for clip in this_run.clips},
            earlier is not None,
        )
    )
    return ViewerDiarizationRun(
        run.name,
        compared_with,
        tuple(ViewerLanguage(code, languages.english_name(code)) for code in (source, target) if code is not None),
        (source,),
        marks,
        errors,
        first,
        worst_estimated(this_run),
        "diarization",
        None if earlier is None else earlier.viewer_file,
        this_run,
    )


def _earlier(run: Path, comparison: dict[str, Any]) -> tuple[_EarlierRun | None, str]:
    """The earlier run `run` was compared with, from its own folder beside `run`, and the line naming it; None, and a
    line saying so, when there was none or its folder is gone."""
    if comparison["earlier"] is None:
        return None, NO_EARLIER
    named = Earlier(**comparison["earlier"])
    folder = run.parent / named.run
    if not folder.is_dir():
        return (
            None,
            f"Run {named.run}, which this run was compared with, is no longer kept, so it is compared with nothing.",
        )
    return _EarlierRun(_viewer_file(folder), results_of(folder)), named.said()


def _viewer_file(run: Path) -> ViewerDiarizationFile:
    """The Viewer file of `run`; raises Stopped, in one line, when it isn't in this Viewer's layout."""
    try:
        return read_viewer_file((run / VIEWER_FILE).read_text(), ViewerDiarizationFile)
    except (FileNotFoundError, ValueError) as unreadable:
        raise Stopped(
            f"{run.name} has no Viewer file in layout {LAYOUT}, the only one this Viewer reads; play it again to view it."
        ) from unreadable
