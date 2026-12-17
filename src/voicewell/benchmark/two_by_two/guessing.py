"""How a side asks Haiku, guessing each "…" and translating: Haiku's answers remembered on the Mac, each
arriving one fixed wait after it was asked for, so the same code reads the same each time; and how its results keep how
it asked."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from voicewell.bubbles.translator import (
    TranslatorRequest,
    Guess,
    GuessToTranslate,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
)
from voicewell.bubbles.translator.replay import KeptReplies, Replay

# Each Haiku answer's wait in a run, s on the session clock, Translation requests' too: Haiku's median of
# 41 real guesses, 2.01 s rounded, timed playing 2026-12-14-2100-watching-keeps-hearing on the owner's Mac, 15 Dec 2026.
GUESS_SECONDS = 2.0
# How a side asked Haiku, as its results.json keeps it: counts and the wait, not figures, so never compared as figures.
GUESSES = "Haiku guesses"
TRANSLATION_REQUESTS = "Translation requests"


@dataclass(frozen=True)
class RequestsMade:
    """How a side asked Haiku, for guesses or for translations: its requests `fresh` and `remembered`, the
    fresh ones given no reply, `failed`, and how long after it was asked for each answer arrived, `wait_s`."""

    fresh: int
    remembered: int
    failed: int
    wait_s: float


class HaikuRequests:
    """`translator`, its replies kept in `kept` by each request whole as `sent` says it, counting guesses apart from
    Translation requests, each guess put into a Target language counted as a Translation request."""

    def __init__(self, translator: Translator, sent: Callable[[TranslatorRequest], str], kept: KeptReplies) -> None:
        self.guesses = Replay(translator, sent, kept)
        self.translations = Replay(translator, sent, kept)

    async def translate(self, request: ToTranslate) -> Translation | None:
        return await self.translations.translate(request)

    async def guess(self, request: ToGuess) -> Guess | None:
        return await self.guesses.guess(request)

    async def translate_guess(self, request: GuessToTranslate) -> TranslatedGuess | None:
        return await self.translations.translate_guess(request)


def requests_results(requests: HaikuRequests) -> dict[str, Any]:
    """How a side asked Haiku through `requests`, as a side's results keep it."""
    return {
        name: {"fresh": replay.fresh, "remembered": replay.remembered, "failed": replay.failed, "wait_s": GUESS_SECONDS}
        for name, replay in ((GUESSES, requests.guesses), (TRANSLATION_REQUESTS, requests.translations))
    }


def requests_made(results: dict[str, Any], kind: str = GUESSES) -> RequestsMade | None:
    """How the side of `results` asked Haiku for `kind`, guesses or Translation requests; None for a side
    played before it asked for that kind."""
    return RequestsMade(**results[kind]) if kind in results else None
