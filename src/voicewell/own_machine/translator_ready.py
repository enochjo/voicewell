import sys
from dataclasses import dataclass
from pathlib import Path

from voicewell.own_machine.sessions import OneAtATime
from voicewell.own_machine.terminal import Terminal
from voicewell.shared.clock import Clock
from voicewell.shared.translator import Haiku, NoAnswer, OpenAiCompatible, Translator

__all__ = ["answers_or_stops", "keep_ready"]

_LOOKS_AGAIN_AFTER_SECONDS = 5
_TRIES_AGAIN_AFTER_SECONDS = 60


@dataclass(frozen=True)
class _ToCheck:
    who: str
    key: str
    model: str
    within_reach_if: str


async def answers_or_stops(
    translator: Translator, choice: Haiku | OpenAiCompatible, terminal: Terminal, *, file: Path
) -> None:
    match choice:
        case Haiku():
            terminal.say("Asking Claude Haiku for one short translation, to see that your key works.")
        case OpenAiCompatible(address, model):
            terminal.say(
                f"Waiting for {model} at {address} to translate something short. If it has to be loaded first, that can "
                "take a few minutes."
            )
    if (no_answer := await translator.made_ready()) is not None:
        sys.exit(
            f"Nothing would be translated. {_why(no_answer, choice)}\n"
            f"The settings are in {file}. Correct them there or with scripts/run-at-home --ask, and run "
            "scripts/run-at-home again. To go on without translation, set TRANSLATOR=none."
        )


async def keep_ready(translator: Translator, sessions: OneAtATime, clock: Clock) -> None:
    while True:
        no_answer = await translator.made_ready() if sessions.are_likely_soon else None
        await clock.sleep(_LOOKS_AGAIN_AFTER_SECONDS if no_answer is None else _TRIES_AGAIN_AFTER_SECONDS)


def _why(no_answer: NoAnswer, choice: Haiku | OpenAiCompatible) -> str:
    server = _named(choice)
    why = {
        "out_of_reach": f"can't be reached. Check {server.within_reach_if}",
        "too_slow": "took too long to answer. Check that the model fits in its memory",
        "key_refused": f"refused the key ({no_answer.said}). Check {server.key}",
        "not_found": f"doesn't know the model ({no_answer.said}). Check {server.model}",
        "refused": f"refused to translate ({no_answer.said})",
        "not_understood": f"answered with something else than a translation. Check {server.within_reach_if}",
        "not_filled_in": f"answered, but without the translation it was asked for. Check {server.model}",
    }
    return f"{server.who} {why[no_answer.why]}."


def _named(choice: Haiku | OpenAiCompatible) -> _ToCheck:
    match choice:
        case Haiku():
            return _ToCheck("Anthropic", "ANTHROPIC_API_KEY", "for a newer Voicewell", "the internet connection")
        case OpenAiCompatible(address):
            return _ToCheck(
                f"The server at {address}",
                "SERVER_KEY",
                "SERVER_MODEL and SERVER_ADDRESS",
                "that it is running, and SERVER_ADDRESS",
            )
