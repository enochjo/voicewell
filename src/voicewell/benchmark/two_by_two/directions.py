"""The Translation directions scripts/bench is asked to play once, beside the one every run plays (ADR 179): a language
alone, English into it and back when it has Clips, or a direction written `from→to`."""

import re

from voicewell import languages
from voicewell.benchmark.two_by_two.translating import TranslationDirection
from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.stopped import Stopped

_ENGLISH = "eng_Latn"
# The arrow between a direction's two codes, typed as "→" or "->".
_ARROW = re.compile(r"\s*(?:→|->)\s*")


def directions_asked(asked: str, material: BenchmarkMaterial) -> tuple[TranslationDirection, ...]:
    """The directions `asked` names, in order: "zho_Hans" English → Chinese, and back if Chinese has Clips; "a→b" just
    that. Raises Stopped, in one line, for an unknown code, a language into itself, or a Source language with no Clips."""
    codes = _ARROW.split(asked.strip())
    if len(codes) > 2:
        raise Stopped(
            f"Give scripts/bench one language, such as zho_Hans, or one direction, such as {_ENGLISH}→zho_Hans."
        )
    for code in codes:
        if not languages.known(code):
            raise Stopped(
                f"scripts/bench doesn't know the language {code}: give a code from the languages table, such as zho_Hans."
            )
    if len(codes) == 2:
        direction = TranslationDirection(codes[0], codes[1])
        _stop_if_into_itself(direction)
        if not material.has_clips(direction.source):
            raise Stopped(
                f"{languages.english_name(direction.source)} has no Clips to translate from yet, so "
                f"{direction.said()} can't be played: make its Test set first."
            )
        return (direction,)
    there = TranslationDirection(_ENGLISH, codes[0])
    _stop_if_into_itself(there)
    back = TranslationDirection(codes[0], _ENGLISH)
    return (there, back) if material.has_clips(back.source) else (there,)


def _stop_if_into_itself(direction: TranslationDirection) -> None:
    if direction.source == direction.target:
        raise Stopped(
            f"{direction.said()} isn't a Translation direction: name a language other than {direction.source}."
        )
