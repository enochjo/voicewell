"""A session's GPU's startup: puts the session's program together and serves it (ADR 51). Run it as `uv run session-gpu`."""

import os
import sys
from dataclasses import dataclass

import uvicorn
from starlette.applications import Starlette

from voicewell.phone_link import phone_connections
from voicewell.renting.gpu_startup.gpu_end import gpu_end
from voicewell.session_app import SessionApp
from voicewell.settings import SettingsError, read_settings


@dataclass(frozen=True)
class SessionGpuSettings:
    """The session's settings, each read from the variable of its name in capitals, such as SHARED_SECRET."""

    # This session's Shared secret, which every Front desk ask it answers carries (ADR 42).
    shared_secret: str


def session_gpu(shared_secret: str) -> Starlette:
    """A new session's web interface, at its Session address.

    It answers the Front desk asks that carry `shared_secret` at the addresses GPU startup defines, and serves
    Phone connections at the paths the Phone link defines.
    """
    session = SessionApp()
    return Starlette(routes=[*gpu_end(shared_secret, session), *phone_connections(session)])


def main() -> None:
    """Reads every setting, stopping with each missing or wrong one named, then serves the session on port 8080."""
    try:
        settings = read_settings(SessionGpuSettings, os.environ)
    except SettingsError as missing:
        sys.exit(str(missing))
    uvicorn.run(session_gpu(settings.shared_secret), host="0.0.0.0", port=8080)  # reached through the GPU's tunnel
