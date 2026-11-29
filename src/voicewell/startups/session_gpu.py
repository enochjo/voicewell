"""A session's GPU's startup: puts the session's program together and serves it (ADR 51). Run it as `uv run session-gpu`."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

import uvicorn
from starlette.applications import Starlette

from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.fake import FakeListener
from voicewell.hearing.listener.adapter import CGROUPS, GpuListener, load_gpu_models
from voicewell.phone_link import phone_connections
from voicewell.renting.gpu_startup.gpu_end import gpu_end
from voicewell.session_app import ENGLISH, SessionApp
from voicewell.settings import SettingsError, read_settings


@dataclass(frozen=True)
class SessionGpuSettings:
    """The session's settings, each read from the variable of its name in capitals, such as SHARED_SECRET."""

    # This session's Shared secret, which every Front desk ask it answers carries (ADR 42).
    shared_secret: str


def session_gpu(shared_secret: str, session: SessionApp) -> Starlette:
    """`session`'s web interface, at its Session address.

    It answers the Front desk asks that carry `shared_secret` at the addresses GPU startup defines, and serves
    Phone connections at the paths the Phone link defines.
    """
    return Starlette(routes=[*gpu_end(shared_secret, session), *phone_connections(session)])


def session_hearing_nothing() -> SessionApp:
    """A new session on the machine's own clock, held to English (ADR 60), that hears nothing, as a session on the Mac
    does, which never listens (ADR 24)."""
    return SessionApp(FakeListener([], ("the Listener's fake",)), SystemClock(), ENGLISH)


def main(affinity: int | None = None, cgroups: Path = CGROUPS) -> None:
    """Reads every setting, stopping with each missing or wrong one named, then loads the GPU listener's models and
    serves the session on port 8080, on the machine's own clock, held to English (ADR 60). Hearing is offered the
    cores the machine offers, counted from `affinity`, the cores the process may run on, read from the machine when
    not given, and the container limits kept under `cgroups`, and their number is written to the App log. Stops
    before serving, saying why, when the machine has no working GPU (ADR 24)."""
    try:
        settings = read_settings(SessionGpuSettings, os.environ)
    except SettingsError as missing:
        sys.exit(str(missing))
    session = SessionApp(GpuListener(load_gpu_models(affinity, cgroups)), SystemClock(), ENGLISH)
    # Reached through the GPU's tunnel.
    uvicorn.run(session_gpu(settings.shared_secret, session), host="0.0.0.0", port=8080)
