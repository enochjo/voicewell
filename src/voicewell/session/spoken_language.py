import unicodedata
from collections.abc import Mapping, Sequence

from voicewell.session.listener import HeardAs
from voicewell.session.spoken_words import letters
from voicewell.shared.languages import SPEAKABLE, LanguageCode

__all__ = ["Misfits", "are_in_other_languages", "likeliest_language", "misfits_of", "together"]

_MOST_HABIT = 50.0
_NOT_HEARD_COSTS_PER_LETTER = 5.0
_NOT_HEARD_COSTS_AT_MOST = 100.0

type Misfits = Mapping[LanguageCode, float]


def misfits_of(fittest_first: Sequence[HeardAs]) -> Misfits:
    best = fittest_first[0]
    said = len(unicodedata.normalize("NFD", letters(best.words)))
    not_heard = -min(_NOT_HEARD_COSTS_PER_LETTER * said, _NOT_HEARD_COSTS_AT_MOST)
    misfits = dict[LanguageCode, float]()
    for each in fittest_first:
        misfits.setdefault(each.language, each.fit - best.fit)
    return dict.fromkeys(SPEAKABLE, not_heard) | misfits


def together(misfits: Sequence[Misfits]) -> Misfits:
    return {language: sum(each[language] for each in misfits) for language in SPEAKABLE}


def likeliest_language(misfits: Misfits, *, habits: Misfits) -> LanguageCode:
    strongest = max(habits.values())
    return max(SPEAKABLE, key=lambda each: misfits[each] + max(habits[each] - strongest, -_MOST_HABIT))


def are_in_other_languages(one: Misfits, other: Misfits) -> bool:
    ones, others = max(one, key=one.__getitem__), max(other, key=other.__getitem__)
    return one[others] < -_MOST_HABIT and other[ones] < -_MOST_HABIT
