"""A session's GPU's startup: puts the session's program together and serves it. Run it as `uv run session-gpu`."""

import asyncio
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx2
import uvicorn
from starlette.applications import Starlette

from voicewell.front_desk.renting.session_gpus import SessionGpuSettings
from voicewell.session.app import HeardThrough, SessionApp
from voicewell.session.bubbles.translator import MeteredTranslator
from voicewell.session.bubbles.translator.adapter import HaikuTranslator
from voicewell.session.config import Config, ConfigProblems, shipped_config
from voicewell.session.group_voices import GroupVoices
from voicewell.session.hearing import Listener
from voicewell.session.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.session.trace import KEEPS_NOTHING
from voicewell.session.transcript import Dials
from voicewell.shared import languages
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.front_desk_asks import SessionReport, SessionReports, carrying, gpu_end
from voicewell.shared.front_desk_asks.adapter import FrontDeskSessionReports
from voicewell.shared.phone_link import phone_connections
from voicewell.shared.settings import read_settings
from voicewell.shared.voice_files import through_the_front_desk
from voicewell.startups import log_to_output

# How long the session gives the Front desk to answer one ask for its Group's voices, in seconds, before it counts as
# unreachable. An unmeasured starting value.
FRONT_DESK_SECONDS = 30
# How long an ended session tries to report its end and save its last Enrolled voices before it exits regardless. Long
# enough for the Front desk to restart, and within the 5 minutes left before RunPod's stop. Guessed.
GIVES_UP_AFTER = timedelta(minutes=4)
# How long after a report that got no answer it is made again, in seconds. Guessed.
REPORT_AGAIN_SECONDS = 2

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SessionGpu:
    """A new session, as its GPU runs it."""

    # Its web interface, at its Session address.
    web_interface: Starlette
    # Returns once the session has ended and may exit: the Front desk has its report, each Phone was told and its last
    # Enrolled voice is saved, or it gave up trying. Fails if any of that failed, the rest tried first. Call it once.
    ended: Callable[[], Awaitable[None]]


def session_gpu(
    shared_secret: str,
    listener: Listener,
    clock: Clock,
    voices: GroupVoices,
    group_name: str,
    translator: MeteredTranslator,
    stop_at: datetime,
    config: Config,
    front_desk: SessionReports,
) -> SessionGpu:
    """A new session of the Group named `group_name`, playing `config` from `clock`'s now on a GPU RunPod stops at
    `stop_at`, and told to `front_desk` once it ended. Raises as Dials.of does."""
    speakable = frozenset(languages.speakable())
    session = SessionApp(
        HeardThrough(listener),
        clock,
        voices,
        group_name,
        speakable,
        Dials.of(config),
        config.translation,
        translator,
        KEEPS_NOTHING,
    )

    async def reported(ended_at: datetime) -> None:
        while not await front_desk.report(SessionReport(translator.used, clock.now() - ended_at)):
            await clock.sleep(REPORT_AGAIN_SECONDS)

    async def ended() -> None:
        ended_at = await session.ended(stop_at)
        # Side by side, so voices that can't be saved never hold up the Receipt, nor lose it by failing.
        leaving = [asyncio.ensure_future(reported(ended_at)), asyncio.ensure_future(session.finished())]
        giving_up = asyncio.ensure_future(clock.sleep(GIVES_UP_AFTER.total_seconds()))
        both = asyncio.gather(*leaving, return_exceptions=True)
        await asyncio.wait((both, giving_up), return_when=asyncio.FIRST_COMPLETED)
        giving_up.cancel()
        if not both.done():
            log.error("The session exits with its end unreported or a voice unsaved, after trying for a while")
        for each in leaving:
            each.cancel()
        # What it gave up on has no failure to raise.
        for each in leaving:
            if each.done():
                each.result()

    return SessionGpu(Starlette(routes=[*gpu_end(shared_secret, session), *phone_connections(session)]), ended)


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
            FrontDeskSessionReports(settings.front_desk_address, settings.shared_secret),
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
