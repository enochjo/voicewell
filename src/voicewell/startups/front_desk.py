"""The Front desk's startup: puts the Front desk together and serves it (ADR 27). Run it as `uv run front-desk`.

It also holds the deploy gate's one ask of a running Front desk, made as `uv run deploy-gate` (ADR 28).
"""

import os
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import httpx2
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.clock.adapter import SystemClock
from voicewell.phone_link import phone_page_asks
from voicewell.renting import Renting
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import read_settings
from voicewell.startups import log_to_output

# Where the Phone page's built files are, as vite.config.ts builds them (ADR 54).
PHONE_PAGE_FILES = Path(__file__).resolve().parents[3] / "phone_page/dist"

# Where the deploy gate asks, and the one field of its answer: whether any session is live or starting (ADR 28).
DEPLOY_GATE_ASK = "/sessions"
LIVE_OR_STARTING = "live_or_starting"


@dataclass(frozen=True)
class FrontDeskSettings:
    """The Front desk's settings, each read from the variable of its name in capitals, such as PRICE_LIMIT."""

    # The RunPod account's API key, which rents and ends every session's GPU.
    runpod_api_key: str
    # The Price limit: the most a session's GPU may cost, in dollars an hour (ADR 26).
    price_limit: Decimal


def front_desk(renting: Renting, phone_page_files: Path) -> Starlette:
    """The Front desk's web interface.

    Its address shows the Phone page: GET / answers with the page's index.html, and every other file in
    `phone_page_files`, the folder of the page's built files, is served at its path under the address.

    Every Phone page ask, such as starting a session, is answered where the Phone link defines it, through
    `renting`'s job for it (ADR 69).

    The deploy gate's ask, a GET at DEPLOY_GATE_ASK, answers whether any session is live or starting, and is made by
    `deploy-gate`; a merge waits on it before deploying the Front desk (ADR 28).
    """

    async def sessions_live_or_starting(request: Request) -> JSONResponse:
        return JSONResponse({LIVE_OR_STARTING: await renting.any_session_live_or_starting()})

    return Starlette(
        routes=[
            *phone_page_asks(renting),
            Route(DEPLOY_GATE_ASK, sessions_live_or_starting, methods=["GET"]),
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
        RunPodAdapter(settings.runpod_api_key, clock),
        # GPU startup isn't built yet, so sessions can't start, no GPU is rented for one and none is asked
        # anything (issue #311). Reaching sessions' GPUs, and the settings for it, come with GPU startup.
        None,
        None,
        clock,
        settings.price_limit,
    )
    app = front_desk(renting, PHONE_PAGE_FILES)
    uvicorn.run(app, host="0.0.0.0", port=8080)  # the Front desk answers on every interface of its host


def deploy_gate_main() -> None:
    """`uv run deploy-gate ADDRESS` asks the Front desk at ADDRESS, such as https://voicewell.stream, whether any
    session is live or starting.

    It prints yes or no and exits 0, or prints nothing and exits 1 when no Front desk there answers within 30 seconds.
    """
    try:
        response = httpx2.get(sys.argv[1].rstrip("/") + DEPLOY_GATE_ASK, timeout=30)
        live_or_starting = response.raise_for_status().json()[LIVE_OR_STARTING]
    except (httpx2.HTTPError, ValueError, KeyError):
        # Not reached, or something other than this build's Front desk answered; every caller waits or fails on it.
        sys.exit(1)
    print("yes" if live_or_starting else "no")
