"""The Front desk's startup: puts the Front desk together and serves it, as `uv run front-desk`. It also asks a running
Front desk the deploy gate's ask, as `uv run deploy-gate`."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import assert_never

import httpx2
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.clock.adapter import SystemClock
from voicewell.phone_link import (
    DEPLOY_GATE,
    NOT_LET_IN_STATUS,
    NoSessionLiveOrStarting,
    SessionLiveOrStarting,
    answering_at_the_front_desk,
)
from voicewell.candidates import TODAY
from voicewell.renting import CODE_PATH, Renting, Sessions
from voicewell.renting.code import packed_code
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.renting.session_gpus.adapter import RunPodSecrets, RunPodSessionGpus
from voicewell.settings import read_settings
from voicewell.startups import log_to_output

# The checkout the Front desk runs from, and where its Phone page's built files are, as vite.config.ts builds them.
CHECKOUT = Path(__file__).resolve().parents[3]
PHONE_PAGE_FILES = CHECKOUT / "phone_page/dist"
# How long the deploy gate waits for the Front desk to answer, in seconds. An unmeasured starting value.
DEPLOY_GATE_WAIT_SECONDS = 30


@dataclass(frozen=True)
class FrontDeskSettings:
    """The Front desk's settings, each read from the variable of its name in capitals, such as OWNER_PASS."""

    # The RunPod account's API key, which rents and ends every session's GPU.
    runpod_api_key: str
    # The Owner pass: until sign-in exists, only a start of a session carrying it is let in.
    owner_pass: str
    # The one fixed Session address, such as https://session.voicewell.stream, where Phones reach every session.
    session_address: str
    # Where a session's GPU reaches this Front desk, such as https://voicewell.stream.
    front_desk_address: str
    # The Home shelf's bucket, where a session keeps its Group's Remembered voices.
    tigris_home_bucket: str
    # The names of the RunPod secrets a session's GPU reads its keys from, so no key travels in a rental request: the
    # Anthropic key, the Session key's id and secret, and the tunnel's token.
    anthropic_key_runpod_secret: str
    session_key_id_runpod_secret: str
    session_key_secret_runpod_secret: str
    tunnel_token_runpod_secret: str


def front_desk(renting: Renting, phone_page_files: Path, owner_pass: str, code: bytes) -> Starlette:
    """The Phone page, every Phone page ask and the deploy gate, answered through `renting`, starting only with
    `owner_pass`; and `code`, handed out only with the Shared secret of the session starting or live."""

    async def hand_out_the_code(request: Request) -> Response:
        if not await renting.carries_the_live_shared_secret(request.headers):
            return Response(status_code=NOT_LET_IN_STATUS)
        return Response(code, media_type="application/gzip")

    return Starlette(
        routes=[
            *answering_at_the_front_desk(renting, owner_pass),
            Route(CODE_PATH, hand_out_the_code),
            Mount("/", StaticFiles(directory=phone_page_files, html=True)),
        ]
    )


def main() -> None:
    """Serves the Front desk on port 8080, first stopping with each missing or wrong setting named. The Phone page must
    be built first, into PHONE_PAGE_FILES."""
    log_to_output()
    settings = read_settings(os.environ, FrontDeskSettings)
    clock = SystemClock()
    runpod = RunPodAdapter(settings.runpod_api_key)
    session_gpus = RunPodSessionGpus(
        runpod,
        settings.session_address,
        settings.front_desk_address,
        settings.tigris_home_bucket,
        RunPodSecrets(
            settings.anthropic_key_runpod_secret,
            settings.session_key_id_runpod_secret,
            settings.session_key_secret_runpod_secret,
            settings.tunnel_token_runpod_secret,
        ),
    )
    # A session hears as today's build.
    renting = Renting(runpod, clock, Sessions(session_gpus, TODAY.memory_gb))
    # The code this Front desk was deployed with, so every session runs the newest merge.
    app = front_desk(renting, PHONE_PAGE_FILES, settings.owner_pass, packed_code(CHECKOUT))
    uvicorn.run(app, host="0.0.0.0", port=8080)  # the Front desk answers on every interface of its host


def deploy_gate_main() -> None:
    """`uv run deploy-gate ADDRESS` prints yes or no: whether any session is live or starting at the Front desk at
    ADDRESS. It prints nothing and exits 1 when no Front desk there answers in time, or its answer can't be read."""
    try:
        response = httpx2.request(
            DEPLOY_GATE.method, sys.argv[1].rstrip("/") + DEPLOY_GATE.path, timeout=DEPLOY_GATE_WAIT_SECONDS
        )
        answer = DEPLOY_GATE.read(response.raise_for_status().text)
    except (httpx2.HTTPError, ValueError):
        # Not reached, or something other than this build's Front desk answered; every caller waits or fails on it.
        sys.exit(1)
    match answer:
        case SessionLiveOrStarting():
            print("yes")
        case NoSessionLiveOrStarting():
            print("no")
        case _:
            assert_never(answer)
