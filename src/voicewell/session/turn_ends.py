from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from voicewell.session.ids import PhraseId
from voicewell.session.phrases import Phrase
from voicewell.session.spoken_words import finished

__all__ = ["End", "end_of"]

_LONG = timedelta(seconds=8)
_LONGEST = timedelta(seconds=20)
_REAL_PAUSE_SECONDS = 0.5


@dataclass(frozen=True)
class End:
    phrase: PhraseId
    words: str


def end_of(so_far: Sequence[Phrase], *, pause: float, is_answered: bool, goes_on: bool) -> End | None:
    after_the_last = End(so_far[-1].heard.id, so_far[-1].chosen.words)
    end = after_the_last if _ends_with_a_pause(so_far, pause=pause) else _longest_it_may_be(so_far)
    if end is None or not is_answered:
        return end
    return None if goes_on else after_the_last


def _ends_with_a_pause(so_far: Sequence[Phrase], *, pause: float) -> bool:
    last = so_far[-1]
    is_long = last.heard.end >= _may_end_from(so_far)
    return is_long and pause >= _REAL_PAUSE_SECONDS and last.chosen.may_end_a_turn


def _longest_it_may_be(so_far: Sequence[Phrase]) -> End | None:
    last = so_far[-1]
    if last.heard.end - so_far[0].heard.start < _LONGEST:
        return None
    sentences = [
        End(phrase.heard.id, words)
        for phrase in so_far
        if (words := finished(phrase.chosen.words)) and phrase.said_by(words) >= _may_end_from(so_far)
    ]
    return sentences[-1] if sentences else End(last.heard.id, last.chosen.words)


def _may_end_from(so_far: Sequence[Phrase]) -> datetime:
    return so_far[0].heard.start + _LONG
