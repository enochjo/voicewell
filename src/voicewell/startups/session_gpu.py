"""A session's GPU's startup: puts the session's program together and serves it. Run it as `uv run session-gpu`."""

import os
from dataclasses import dataclass

import uvicorn
from starlette.applications import Starlette

from voicewell.bubbles import TODAYS_BUBBLE_DIALS
from voicewell.bubbles.translator import (
    Guess,
    GuessToTranslate,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
)
from voicewell import languages
from voicewell.clock import Clock
from voicewell.clock.adapter import SystemClock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.intestines import KEEPS_NOTHING
from voicewell.phone_link import phone_connections
from voicewell.renting.front_desk_asks.gpu_end import gpu_end
from voicewell.session_app import SessionApp
from voicewell.settings import read_settings
from voicewell.startups import log_to_output
from voicewell.transcript import TODAYS_DIALS


@dataclass(frozen=True)
class SessionGpuSettings:
    """The session's settings, each read from the variable of its name in capitals, such as SHARED_SECRET."""

    # This session's Shared secret, which every Front desk ask it answers carries.
    shared_secret: str


def session_gpu(
    shared_secret: str,
    listener: Listener,
    clock: Clock,
    voices: GroupVoices,
    translator: Translator,
) -> Starlette:
    """The web interface, at its Session address, of a new session hearing the speakable languages its Phones speak,
    its clock started from `clock` now. It answers only Front desk asks carrying `shared_secret`, and Phones."""
    speakable = frozenset(languages.speakable())
    session = SessionApp(
        listener, clock, voices, speakable, TODAYS_DIALS, TODAYS_BUBBLE_DIALS, translator, KEEPS_NOTHING
    )
    return Starlette(routes=[*gpu_end(shared_secret, session), *phone_connections(session)])


def main() -> None:
    """Serves the session on port 8080, first stopping with each missing or wrong setting named. Stops
    before serving, saying why, when the machine has no working GPU."""
    log_to_output()
    settings = read_settings(os.environ, SessionGpuSettings)
    clock = SystemClock()
    # Until a GPU gets its Group's file and the Anthropic key, a session keeps its Remembered voices in memory, gone with
    # it, and translates nothing: real behaviour, not the fakes, which are for tests alone.
    web_interface = session_gpu(
        settings.shared_secret,
        GpuListener(GpuModels()),
        clock,
        GroupVoices.kept_in_memory(),
        _NoTranslator(),
    )
    # Reached through the GPU's tunnel.
    uvicorn.run(web_interface, host="0.0.0.0", port=8080)


class _NoTranslator:
    """The translator of a session whose GPU has no Anthropic key yet: every translation is no answer, so a reader of
    another Reading language sees the words as heard, and every guess is no answer, so each "…" stays."""

    async def translate(self, asked: ToTranslate) -> Translation | None:
        return None

    async def guess(self, asked: ToGuess) -> Guess | None:
        return None

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        return None
