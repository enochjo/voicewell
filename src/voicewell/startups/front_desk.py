"""The Front desk's startup: puts the Front desk together and serves it. Run it as `uv run front-desk`.

It also makes the deploy gate's ask of a running Front desk, as `uv run deploy-gate`.
"""

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import assert_never

import httpx2
import uvicorn
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles

from voicewell.clock.adapter import SystemClock
from voicewell.phone_link import (
    DEPLOY_GATE,
    NoSessionLiveOrStarting,
    SessionLiveOrStarting,
    answering_at_the_front_desk,
)
from voicewell.candidates import TODAY
from voicewell.renting import Renting, Sessions
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import read_settings
from voicewell.startups import log_to_output

# Where the Phone page's built files are, as vite.config.ts builds them.
PHONE_PAGE_FILES = Path(__file__).resolve().parents[3] / "phone_page/dist"
# How long the deploy gate waits for the Front desk to answer, in seconds. An unmeasured starting value.
DEPLOY_GATE_WAIT_SECONDS = 30


@dataclass(frozen=True)
class FrontDeskSettings:
    """The Front desk's settings, each read from the variable of its name in capitals, such as OWNER_PASS."""

    # The RunPod account's API key, which rents and ends every session's GPU.
    runpod_api_key: str
    # The Owner pass: until sign-in exists, only a start of a session carrying it is let in.
    owner_pass: str


def front_desk(renting: Renting, phone_page_files: Path, owner_pass: str) -> Starlette:
    """The Front desk's web interface.

    Its address shows the Phone page: GET / answers with the page's index.html, and every other file in
    `phone_page_files`, the folder of the page's built files, is served at its path under the address.

    Every Phone page ask, such as starting a session, and the deploy gate, which `deploy-gate` asks and a merge waits
    on before deploying the Front desk, is answered where the Phone link defines it, through `renting`'s job
    for it. Until sign-in exists, starting a session is let in only with `owner_pass`, the Owner pass.
    """
    return Starlette(
        routes=[
            *answering_at_the_front_desk(renting, owner_pass),
            Mount("/", StaticFiles(directory=phone_page_files, html=True)),
        ]
    )


def main() -> None:
    """Sends the App log to the program's output, reads every setting, stopping with each missing or wrong one named,
    then serves the Front desk on port 8080.

    The Phone page must be built first, into PHONE_PAGE_FILES.
    """
    log_to_output()
    settings = read_settings(os.environ, FrontDeskSettings)
    clock = SystemClock()
    renting = Renting(
        RunPodAdapter(settings.runpod_api_key),
        clock,
        Sessions(
            # No Session GPUs: Session GPUs has no production adapter yet, and GPU startup is built as that adapter
            # and nothing else. Until then sessions can't start and no GPU is rented for one.
            None,
            # A session hears as today's build.
            TODAY.memory_gb,
        ),
    )
    app = front_desk(renting, PHONE_PAGE_FILES, settings.owner_pass)
    uvicorn.run(app, host="0.0.0.0", port=8080)  # the Front desk answers on every interface of its host


def deploy_gate_main() -> None:
    """`uv run deploy-gate ADDRESS` asks the Front desk at ADDRESS, such as https://voicewell.stream, whether any
    session is live or starting.

    It prints yes or no and exits 0, or prints nothing and exits 1 when no Front desk there answers within
    DEPLOY_GATE_WAIT_SECONDS, or its answer can't be read as the deploy gate's.
    """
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
