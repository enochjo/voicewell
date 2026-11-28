"""The Front desk's startup: puts the Front desk together and serves it (ADR 27). Run it as `uv run front-desk`."""

import os
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.clock.adapter import SystemClock
from voicewell.renting import Renting, StartFailed
from voicewell.renting.gpu_startup.adapter import FrontDeskEnd
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import SettingsError, read_settings

# Where the Phone page's built files are, as vite.config.ts builds them (ADR 54).
PHONE_PAGE_FILES = Path(__file__).resolve().parents[3] / "phone_page/dist"


@dataclass(frozen=True)
class FrontDeskSettings:
    """The Front desk's settings, each read from the variable of its name in capitals, such as PRICE_LIMIT."""

    # The RunPod account's API key, which rents and ends every session's GPU.
    runpod_api_key: str
    # The secret each session's Shared secret is derived from, by the GPU's name (ADR 42).
    shared_secret_key: str
    # The Session address: where Phones and the Front desk asks reach a session's GPU, such as https://session.voicewell.stream.
    session_address: str
    # The Price limit: the most a session's GPU may cost, in dollars an hour (ADR 26).
    price_limit: Decimal


def front_desk(renting: Renting, phone_page_files: Path) -> Starlette:
    """The Front desk's web interface.

    Its address shows the Phone page: GET / answers with the page's index.html, and every other file in
    `phone_page_files`, the folder of the page's built files, is served at its path under the address.

    POST /sessions starts a session and answers, once its GPU's session answers, with the Host's Phone's way in:
    {"session_address": ..., "host_pass": ...}. A start that fails answers {"start_failed": ...}, saying why
    in words for the Host, and leaves no GPU running.

    GET /sessions answers {"live_or_starting": true} while any session is live or starting, and false otherwise;
    a merge waits on it before deploying the Front desk (ADR 28).
    """

    async def start_session(request: Request) -> JSONResponse:
        try:
            way_in = await renting.start_session()
        except StartFailed as failed:
            return JSONResponse({"start_failed": str(failed)}, status_code=503)
        return JSONResponse({"session_address": way_in.session_address, "host_pass": way_in.host_pass})

    async def sessions_live_or_starting(request: Request) -> JSONResponse:
        return JSONResponse({"live_or_starting": await renting.any_session_live_or_starting()})

    return Starlette(
        routes=[
            Route("/sessions", start_session, methods=["POST"]),
            Route("/sessions", sessions_live_or_starting, methods=["GET"]),
            Mount("/", StaticFiles(directory=phone_page_files, html=True)),
        ]
    )


def main() -> None:
    """Reads every setting, stopping with each missing or wrong one named, then serves the Front desk on port 8080.

    The Phone page must be built first, into PHONE_PAGE_FILES.
    """
    try:
        settings = read_settings(FrontDeskSettings, os.environ)
    except SettingsError as missing:
        sys.exit(str(missing))
    clock = SystemClock()
    renting = Renting(
        RunPodAdapter(settings.runpod_api_key, clock),
        FrontDeskEnd(settings.session_address, settings.shared_secret_key),
        clock,
        settings.price_limit,
    )
    app = front_desk(renting, PHONE_PAGE_FILES)
    uvicorn.run(app, host="0.0.0.0", port=8080)  # the Front desk answers on every interface of its host
