"""A session's GPU's startup: puts the session's program together and serves it. Run it as `uv run session-gpu`."""

import asyncio
import functools
import os
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

import uvicorn
from starlette.applications import Starlette

from voicewell.bubbles.translator import Translator
from voicewell.bubbles.translator.adapter import HaikuTranslator
from voicewell import languages
from voicewell.clock import Clock
from voicewell.clock.adapter import SystemClock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.home_shelf.adapter import VOICES_FOLDER, TigrisHomeShelf
from voicewell.trace import KEEPS_NOTHING
from voicewell.phone_link import phone_connections
from voicewell.renting.front_desk_asks.gpu_end import gpu_end
from voicewell.renting.session_gpus import SessionGpuSettings
from voicewell.session_app import SessionApp
from voicewell.settings import read_settings
from voicewell.startups import log_to_output
from voicewell.settings import Config, ConfigProblems, shipped_config
from voicewell.transcript import Dials


@dataclass(frozen=True)
class SessionGpu:
    """A new session, as its GPU runs it."""

    # Its web interface, at its Session address.
    web_interface: Starlette
    # Returns once the session has ended, by the Host or shortly before its GPU's stop, each Phone told so and its last
    # Enrolled voice saved; call it once.
    ended: Callable[[], Awaitable[None]]


def session_gpu(
    shared_secret: str,
    listener: Listener,
    clock: Clock,
    voices: GroupVoices,
    translator: Translator,
    stop_at: datetime,
    config: Config,
) -> SessionGpu:
    """A new session playing `config`, its clock from `clock` now, on a GPU RunPod stops at `stop_at`, answering Phones
    and Front desk asks with `shared_secret`. Raises ConfigProblems as Dials.of does."""
    speakable = frozenset(languages.speakable())
    session = SessionApp(
        listener, clock, voices, speakable, Dials.of(config), config.translation, translator, KEEPS_NOTHING
    )
    return SessionGpu(
        Starlette(routes=[*gpu_end(shared_secret, session), *phone_connections(session)]),
        functools.partial(session.ended, stop_at),
    )


def main() -> None:
    """Serves the session on port 8080 until it has ended, then exits, so RunPod deletes its GPU. Stops first naming
    each wrong setting and shipped Config problem, and before serving, saying why, when the machine has no working GPU."""
    log_to_output()
    settings = read_settings(os.environ, SessionGpuSettings)
    clock = SystemClock()
    shelf = TigrisHomeShelf(
        settings.tigris_home_bucket, VOICES_FOLDER, settings.tigris_session_key_id, settings.tigris_session_secret
    )
    try:
        config = shipped_config()
        session = session_gpu(
            settings.shared_secret,
            GpuListener(GpuModels()),
            clock,
            GroupVoices.on_the_home_shelf(shelf, settings.group),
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
        server.should_exit = True
