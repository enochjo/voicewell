"""How a run asks Haiku to translate: Haiku's answers remembered on the Mac, each arriving one fixed wait after it was
asked for, so the same code reads the same each time; and how its results keep how it asked."""

from dataclasses import dataclass
from typing import Any

from voicewell.bubbles.translator.replay import Replay

# Each Haiku answer's wait in a run, s on the session clock: Haiku's median of 41 real requests, 2.01 s rounded, timed
# playing 2026-12-14-2100-watching-keeps-hearing on the owner's Mac, 15 Dec 2026.
ANSWER_SECONDS = 2.0
# How a run asked Haiku, as its results.json keeps it: counts and the wait, not figures, so never compared as figures.
TRANSLATION_REQUESTS = "Translation requests"


@dataclass(frozen=True)
class RequestsMade:
    """How a run asked Haiku for translations: its requests `fresh` and `remembered`, the fresh ones given no reply,
    `failed`, and how long after it was asked for each answer arrived, `wait_s`."""

    fresh: int
    remembered: int
    failed: int
    wait_s: float


def requests_results(requests: Replay) -> dict[str, Any]:
    """How a run asked Haiku through `requests`, as a run's results keep it."""
    return {
        TRANSLATION_REQUESTS: {
            "fresh": requests.fresh,
            "remembered": requests.remembered,
            "failed": requests.failed,
            "wait_s": ANSWER_SECONDS,
        }
    }


def requests_made(results: dict[str, Any]) -> RequestsMade:
    """How the run of `results` asked Haiku for translations."""
    return RequestsMade(**results[TRANSLATION_REQUESTS])
