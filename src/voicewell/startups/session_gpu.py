"""A session's GPU's startup: puts the session's program together and serves it (ADR 102). Run it as `uv run session-gpu`."""

import os
from dataclasses import dataclass

import uvicorn
from starlette.applications import Starlette

from voicewell.clock import Clock
from voicewell.clock.adapter import SystemClock
from voicewell.hearing import Listener
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.phone_link import phone_connections
from voicewell.renting.front_desk_asks.gpu_end import gpu_end
from voicewell.session_app import ENGLISH, SessionApp
from voicewell.settings import read_settings
from voicewell.startups import log_to_output
from voicewell.transcript import TODAYS_DIALS, Transcript


@dataclass(frozen=True)
class SessionGpuSettings:
    """The session's settings, each read from the variable of its name in capitals, such as SHARED_SECRET."""

    # This session's Shared secret, which every Front desk ask it answers carries (ADR 131).
    shared_secret: str


def session_gpu(shared_secret: str, listener: Listener, clock: Clock, spoken_languages: frozenset[str]) -> Starlette:
    """The web interface, at its Session address, of a new session that hears through `listener`, on the session's
    clock started from `clock` now, its transcription held to `spoken_languages`.

    It answers the Front desk asks that carry `shared_secret` at the addresses their definitions give, and serves
    Phone connections at the paths the Phone link defines.
    """
    session = SessionApp(listener, clock, Transcript(spoken_languages, TODAYS_DIALS))
    return Starlette(routes=[*gpu_end(shared_secret, session), *phone_connections(session)])


def main() -> None:
    """Sends the App log to the program's output, reads every setting, stopping with each missing or wrong one named,
    then loads the GPU listener's models and serves the session on port 8080, on the machine's own clock, held to
    English (ADR 100). Hearing is offered the cores the machine offers, and their number is written to the App log.
    Stops before serving, saying why, when the machine has no working GPU (ADR 130)."""
    log_to_output()
    settings = read_settings(os.environ, SessionGpuSettings)
    web_interface = session_gpu(settings.shared_secret, GpuListener(GpuModels()), SystemClock(), ENGLISH)
    # Reached through the GPU's tunnel.
    uvicorn.run(web_interface, host="0.0.0.0", port=8080)
