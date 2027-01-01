from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from voicewell.session.hearing import SettledPhrase
from voicewell.session.ids import PhraseId, TurnId
from voicewell.session.listener import HeardAs
from voicewell.session.spoken_language import Misfits
from voicewell.session.spoken_words import finished, letters, shared_out
from voicewell.shared.languages import SpokenLanguage

__all__ = ["Chosen", "Phrase", "as_heard", "fittest_first", "heard_in", "is_sure", "or_perhaps"]

_IN_DOUBT_PER_LETTER = -1.0


@dataclass(frozen=True)
class Chosen:
    language: SpokenLanguage
    words: str
    or_perhaps: tuple[str, ...]
    sure: bool
    may_change: bool
    read_with: PhraseId | None

    @property
    def may_end_a_turn(self) -> bool:
        return self.read_with is None or finished(self.words) == self.words


@dataclass(frozen=True)
class Phrase:
    turn: TurnId
    heard: SettledPhrase
    hearings: Sequence[HeardAs]
    misfits: Misfits
    chosen: Chosen

    def written_as(self, words: str, *, read_with: PhraseId) -> "Phrase":
        was_read_later = self.chosen.read_with is not None and self.chosen.read_with >= read_with
        if was_read_later or letters(words) != letters(self.chosen.words):
            return self
        return replace(self, chosen=replace(self.chosen, words=words, read_with=read_with))

    def said_by(self, words: str) -> datetime:
        share = len(words) / len(self.chosen.words)
        return self.heard.start + share * (self.heard.end - self.heard.start)

    def parted_after(self, words: str, *, goes_on_in: TurnId) -> "tuple[Phrase, Phrase]":
        rest, at = self.chosen.words[len(words) :].strip(), self.said_by(words)
        parted = [each for other in self.chosen.or_perhaps if (each := shared_out(other, (words, rest))) is not None]
        return (
            replace(self._saying(words, or_perhaps=[each[0] for each in parted]), heard=replace(self.heard, end=at)),
            replace(
                self._saying(rest, or_perhaps=[each[1] for each in parted]),
                heard=replace(self.heard, start=at),
                turn=goes_on_in,
            ),
        )

    def _saying(self, words: str, *, or_perhaps: Sequence[str]) -> "Phrase":
        others = tuple(dict.fromkeys(other for other in or_perhaps if other not in {"", words}))
        return replace(
            self,
            hearings=(HeardAs(self.chosen.language, words, self.hearings[0].fit),),
            chosen=replace(self.chosen, words=words, or_perhaps=others),
        )


def fittest_first(made_out: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return sorted(made_out, key=lambda each: -each.fit)


def as_heard(hearings: Sequence[HeardAs], *, language: SpokenLanguage, may_change: bool) -> Chosen:
    best = hearings[0]
    return Chosen(language, best.words, or_perhaps(best, hearings), is_sure(best), may_change, read_with=None)


def heard_in(language: SpokenLanguage, fittest_first: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return [each for each in fittest_first if each.language == language] or fittest_first


def or_perhaps(best: HeardAs, made_out: Sequence[HeardAs]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(each.words for each in made_out if each.words != best.words))


def is_sure(best: HeardAs) -> bool:
    return best.fit >= _IN_DOUBT_PER_LETTER * len(letters(best.words))
