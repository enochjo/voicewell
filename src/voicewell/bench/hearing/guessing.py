"""How a Hearing side guesses each "…": Haiku's answers remembered on the Mac, each arriving one fixed wait after it
was asked for, so the same code reads the same each time; and how its results keep how it asked."""

from dataclasses import dataclass
from typing import Any

from voicewell.bubbles.translator.replay import Replay

# Each Haiku answer's wait in a Hearing reading, s on the session clock: Haiku's median of 41 real guesses, 2.01 s rounded
# (middle half 1.88-2.16 s), timed playing 2026-12-14-2100-watching-keeps-hearing on the owner's Mac, 15 Dec 2026.
GUESS_SECONDS = 2.0
# How a side asked Haiku, as its results.json keeps it: counts and the wait, not figures, so never compared as figures.
GUESSES = "Haiku guesses"


@dataclass(frozen=True)
class GuessesAsked:
    """How a Hearing side asked Haiku: its asks `fresh` and `remembered`, the fresh ones given no reply, `failed`, and
    how long after it was asked for each answer arrived, `wait_s`."""

    fresh: int
    remembered: int
    failed: int
    wait_s: float


def guesses_results(asking: Replay) -> dict[str, Any]:
    """How a side asked Haiku through `asking`, as results.json keeps it."""
    return {
        GUESSES: {
            "fresh": asking.fresh,
            "remembered": asking.remembered,
            "failed": asking.failed,
            "wait_s": GUESS_SECONDS,
        }
    }


def guesses_asked(results: dict[str, Any]) -> GuessesAsked | None:
    """How the Hearing side of `results` asked Haiku, or None from code that asked it live with its real wait."""
    kept = results.get(GUESSES)
    return None if kept is None else GuessesAsked(**kept)
