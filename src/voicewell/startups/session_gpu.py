"""A session's GPU's startup: puts the session's program together and serves it (ADR 102). Run it as `uv run session-gpu`."""

import os
from dataclasses import dataclass

import uvicorn
from starlette.applications import Starlette

from voicewell.bubbles import TODAYS_BUBBLE_DIALS
from voicewell.bubbles.translator import Guess, ToGuess, ToTranslate, Translation, Translator
from voicewell.clock import Clock
from voicewell.clock.adapter import SystemClock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.intestines import KEEPS_NOTHING
from voicewell.phone_link import phone_connections
from voicewell.renting.front_desk_asks.gpu_end import gpu_end
from voicewell.session_app import ENGLISH, SessionApp
from voicewell.settings import read_settings
from voicewell.startups import log_to_output
from voicewell.transcript import TODAYS_DIALS


@dataclass(frozen=True)
class SessionGpuSettings:
    """The session's settings, each read from the variable of its name in capitals, such as SHARED_SECRET."""

    # This session's Shared secret, which every Front desk ask it answers carries (ADR 131).
    shared_secret: str


def session_gpu(
    shared_secret: str,
    listener: Listener,
    clock: Clock,
    voices: GroupVoices,
    spoken_languages: frozenset[str],
    translator: Translator,
) -> Starlette:
    """The web interface, at its Session address, of a new session that hears through `listener`, on the session's
    clock started from `clock` now, its Group's Remembered voices kept by `voices`, its transcription held to
    `spoken_languages`, translating through `translator`.

    It answers the Front desk asks that carry `shared_secret` at the addresses their definitions give, and serves
    Phone connections at the paths the Phone link defines.
    """
    session = SessionApp(
        listener, clock, voices, spoken_languages, TODAYS_DIALS, TODAYS_BUBBLE_DIALS, translator, KEEPS_NOTHING
    )
    return Starlette(routes=[*gpu_end(shared_secret, session), *phone_connections(session)])


def main() -> None:
    """Sends the App log to the program's output, reads every setting, stopping with each missing or wrong one named,
    then loads the GPU listener's models and serves the session on port 8080, on the machine's own clock, held to
    English (ADR 100). Hearing is offered the cores the machine offers, and their number is written to the App log.
    Stops before serving, saying why, when the machine has no working GPU (ADR 130)."""
    log_to_output()
    settings = read_settings(os.environ, SessionGpuSettings)
    clock = SystemClock()
    # A GPU gets its Group's file on the Home shelf, and the Anthropic key, only in the milestone after spec #470. Until
    # then a session keeps its Remembered voices in memory, gone with it, and translates nothing: real behaviour, not
    # the fakes, which are for tests alone (ADRs 131 and 150).
    web_interface = session_gpu(
        settings.shared_secret,
        GpuListener(GpuModels()),
        clock,
        GroupVoices.kept_in_memory(),
        ENGLISH,
        _NoTranslator(),
    )
    # Reached through the GPU's tunnel.
    uvicorn.run(web_interface, host="0.0.0.0", port=8080)


class _NoTranslator:
    """The translator of a session whose GPU has no Anthropic key yet: every translation is no answer, so a reader of
    another Reading language sees the words as heard (ADR 167), and every guess is no answer, so each "…" stays."""

    async def translate(self, asked: ToTranslate) -> Translation | None:
        return None

    async def guess(self, asked: ToGuess) -> Guess | None:
        return None
