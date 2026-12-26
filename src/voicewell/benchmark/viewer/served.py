from dataclasses import dataclass
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.benchmark.parts.part import BenchmarkPart, Identity
from voicewell.benchmark.viewer.errors import ErrorFound, errors_found
from voicewell.benchmark.viewer.kept import ViewerFile
from voicewell.benchmark.viewer.worst_estimated import WorstEstimated, worst_estimated
from voicewell.shared.wire import written

_PAGE = Path(__file__).parent / "page" / "dist"


@dataclass(frozen=True)
class KeptRun:
    name: str
    config_said: str
    file: ViewerFile


@dataclass(frozen=True)
class ViewerRun:
    run: str
    benchmark: BenchmarkPart
    compared_with: str
    config: str
    errors: tuple[ErrorFound, ...]
    worst_estimated: tuple[WorstEstimated, ...]
    last_run: ViewerFile | None
    this_run: ViewerFile


def viewer_page(identity: Identity, compared_with: str, last: KeptRun | None, *, this: KeptRun) -> Starlette:
    last_file = None if last is None else last.file
    errors = errors_found(last_file, this_run=this.file, identity=identity)
    shown = ViewerRun(
        this.name,
        identity.part,
        compared_with,
        this.config_said,
        errors,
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
