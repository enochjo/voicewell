"""A session's GPU's startup: puts the session's program together and serves it. Run it as `uv run session-gpu`."""

import asyncio
import functools
import os
import sys
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass
from datetime import datetime

import httpx2
import uvicorn
from starlette.applications import Starlette

from voicewell.bubbles.translator import MeteredTranslator
from voicewell.bubbles.translator.adapter import HaikuTranslator
from voicewell import languages
from voicewell.clock import Clock
from voicewell.clock.adapter import SystemClock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.trace import KEEPS_NOTHING
from voicewell.phone_link import phone_connections
from voicewell.renting.front_desk_asks import carrying
from voicewell.renting.front_desk_asks.gpu_end import gpu_end
from voicewell.renting.session_gpus import SessionGpuSettings
from voicewell.session_app import SessionApp
from voicewell.settings import read_settings
from voicewell.startups import log_to_output
from voicewell.settings import Config, ConfigProblems, shipped_config
from voicewell.transcript import Dials
from voicewell.voice_files import through_the_front_desk

# How long the session gives the Front desk to answer one ask for its Group's voices, in seconds, before it counts as
# unreachable. An unmeasured starting value.
FRONT_DESK_SECONDS = 30
# How long an ended session waits for the Front desk to ask for Haiku's tokens, in seconds: twice how often it asks.
HAIKU_REPORT_SECONDS = 120


@dataclass(frozen=True)
class SessionGpu:
    """A new session, as its GPU runs it."""

    # Its web interface, at its Session address.
    web_interface: Starlette
    # Returns once the session has ended, by the Host or shortly before its GPU's stop, each Phone told so and its last
    # Enrolled voice saved; call it once.
    ended: Callable[[], Awaitable[None]]
    # Returns once, the session ended, the Front desk has been told every token Haiku used, so it charges them all.
    haiku_reported: Callable[[], Coroutine[object, object, None]]


def session_gpu(
    shared_secret: str,
    listener: Listener,
    clock: Clock,
    voices: GroupVoices,
    group_name: str,
    translator: MeteredTranslator,
    stop_at: datetime,
    config: Config,
) -> SessionGpu:
    """A new session of the Group named `group_name`, playing `config` from `clock`'s now on a GPU RunPod stops at
    `stop_at`, answering Phones and Front desk asks, Haiku's among them, with `shared_secret`. Raises as Dials.of does."""
    speakable = frozenset(languages.speakable())
    session = SessionApp(
        listener,
        clock,
        voices,
        group_name,
        speakable,
        Dials.of(config),
        config.translation,
        translator,
        KEEPS_NOTHING,
        haiku_used=lambda: translator.used,
    )
    return SessionGpu(
        Starlette(routes=[*gpu_end(shared_secret, session), *phone_connections(session)]),
        functools.partial(session.ended, stop_at),
        session.haiku_reported,
    )


def main() -> None:
    """Serves the session on port 8080 until it has ended, then exits, so RunPod deletes its GPU. Stops first naming
    each wrong setting and shipped Config problem, and before serving, saying why, when the machine has no working GPU."""
    log_to_output()
    settings = read_settings(os.environ, SessionGpuSettings)
    clock = SystemClock()
    # The GPU holds no storage key: its Group's voices are reached through the Front desk.
    front_desk = httpx2.Client(base_url=settings.front_desk_address, timeout=FRONT_DESK_SECONDS)
    try:
        config = shipped_config()
        session = session_gpu(
            settings.shared_secret,
            GpuListener(GpuModels()),
            clock,
            GroupVoices.kept_in(through_the_front_desk(front_desk, carrying(settings.shared_secret)), clock),
            settings.group_name,
            HaikuTranslator(settings.anthropic_api_key, clock, config.translation),
            settings.stop_at,
            config,
        )
    except ConfigProblems as problems:
        # scripts/check stops a shipped Config that can't be played before it is pushed, so this is never reached.
        sys.exit(problems.said("The shipped Config"))
    asyncio.run(_serve_until_ended(session))


async def _serve_until_ended(session: SessionGpu) -> None:
    # Reached through the GPU's tunnel. A Phone slow to let go of its connection never keeps the GPU, and its bill,
    # running long after the session ended.
    server = uvicorn.Server(
        uvicorn.Config(session.web_interface, host="0.0.0.0", port=8080, timeout_graceful_shutdown=10)
    )
    async with asyncio.TaskGroup() as running:
        running.create_task(server.serve())
        await session.ended()
        # Kept reachable until the Front desk's next ask, so the Host is charged for Haiku's last minute too.
        reported = running.create_task(session.haiku_reported())
        await asyncio.wait([reported], timeout=HAIKU_REPORT_SECONDS)
        reported.cancel()
        server.should_exit = True
