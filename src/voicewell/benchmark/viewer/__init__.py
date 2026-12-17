"""The Viewer: a whole run, both its sides at once, as its run folder keeps them, with its Errors, shown in the Viewer
in step with a Phone's Recording. It plays nothing. The page, in page/, is built apart from the Phone page, so it never
ships with the Front desk."""

from collections.abc import Sequence
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell import languages
from voicewell.benchmark.run_folder import AFTER, BEFORE, Before, comparison_of, results_of
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer.first_view import Played, first_view, worst_estimated
from voicewell.benchmark.viewer.errors import errors_found
from voicewell.benchmark.viewer.whole_run import whole_run
from voicewell.benchmark.viewer_file import (
    LAYOUT,
    VIEWER_FILE,
    SentToViewer,
    ViewerDiarizationRun,
    ViewerDiarizationSide,
    ViewerLanguage,
    read_viewer_file,
    written,
)

# The Viewer, built by scripts/bench view before it serves it.
_PAGE = Path(__file__).parent / "page" / "dist"


def viewer_page(asked: Sequence[str], runs: Path) -> Starlette:
    """The Viewer of the run `asked` names, a run folder or a run's name in `runs`, and each Phone's Recording to
    stream. Raises Stopped, in one short line, for a run it can't show."""
    match asked:
        case [named]:
            pass
        case _:
            raise Stopped("Give scripts/bench view a run folder, or the name of a run.")
    run = Path(named) if Path(named).is_dir() else runs / named
    if not run.is_dir():
        raise Stopped(f"No run {named} in the Benchmark folder's runs, nor such a folder.")
    shown = _viewed(run)
    recordings = {
        (clip.name, phone.name): phone.recording_file
        for side in (shown.before, shown.after)
        for clip in side.clips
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


def _viewed(run: Path) -> SentToViewer:
    """What the Viewer shows of `run`, raising Stopped, in one line, for a run it can't show."""
    if not (run / AFTER).is_dir():
        raise Stopped(f"{run.name} kept no sides, so there is nothing to view.")
    before, after = results_of(run, BEFORE), results_of(run, AFTER)
    if after["benchmark"] != "diarization":
        # Runs of the Translation benchmark's plans, deleted in #968, may still sit in the Mac's runs.
        raise Stopped(f"{run.name} was played by the old Translation benchmark, which this Viewer no longer shows.")
    played_before = _side(run, BEFORE)
    played_after = _side(run, AFTER)
    # The run's one Translation direction, as "eng_Latn→kor_Hang", kept by every side in today's Viewer file layout.
    source, target = after["direction"].split("→")
    errors = errors_found(played_before, played_after, source, target)
    # A run stopped before it compared its sides shows nothing.
    _comparison(run)
    marks = whole_run(source, target, before, after)
    first = first_view(
        Played(
            source,
            marks,
            errors,
            played_after.clips[0].name,
            {clip.name: clip.condition for clip in played_after.clips},
        )
    )
    return ViewerDiarizationRun(
        run.name,
        Before.of(run).kept_from,
        tuple(ViewerLanguage(code, languages.english_name(code)) for code in (source, target)),
        (source,),
        marks,
        errors,
        first,
        worst_estimated(played_after),
        "diarization",
        played_before,
        played_after,
    )


def _side(run: Path, side: str) -> ViewerDiarizationSide:
    """The Viewer file `side` of `run`; raises Stopped, in one line, when it isn't in this Viewer's layout."""
    try:
        return read_viewer_file((run / side / VIEWER_FILE).read_text(), ViewerDiarizationSide)
    except (FileNotFoundError, ValueError) as unreadable:
        raise Stopped(
            f"The {side} side of {run.name} has no Viewer file in layout {LAYOUT}, the only one this Viewer reads; "
            "play it again to view it."
        ) from unreadable


def _comparison(run: Path) -> None:
    """Raises Stopped, in one line, for a run stopped before it compared its sides."""
    try:
        comparison_of(run)
    except FileNotFoundError as stopped:
        raise Stopped(f"{run.name} stopped before comparing its sides, so there is nothing to view.") from stopped
