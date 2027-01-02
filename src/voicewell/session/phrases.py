from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from voicewell.session.hearing import SaidPhrase
from voicewell.session.ids import PhraseId, TurnId
from voicewell.session.listener import HeardAs, letters
from voicewell.session.spoken_language import Misfits
from voicewell.session.spoken_words import finished, in_doubt_after, shared_out
from voicewell.shared.languages import SpokenLanguage

__all__ = ["Chosen", "Phrase", "as_heard", "fittest_first", "heard_in", "or_perhaps"]


@dataclass(frozen=True)
class Chosen:
    language: SpokenLanguage
    words: str
    or_perhaps: tuple[str, ...]
    in_doubt: frozenset[int]
    may_change: bool
    read_with: PhraseId | None

    @property
    def may_end_a_turn(self) -> bool:
        return self.read_with is None or finished(self.words) == self.words

    def written_as(self, words: str, *, read_with: PhraseId) -> "Chosen":
        was_read_later = self.read_with is not None and self.read_with >= read_with
        if was_read_later or letters(words) != letters(self.words):
            return self
        return replace(self, words=words, read_with=read_with)


@dataclass(frozen=True)
class Phrase:
    turn: TurnId
    heard: SaidPhrase
    hearings: Sequence[HeardAs]
    misfits: Misfits
    chosen: Chosen

    def said_by(self, words: str) -> datetime:
        share = len(words) / len(self.chosen.words)
        return self.heard.start + share * (self.heard.end - self.heard.start)

    def parted_after(self, words: str, *, goes_on_in: TurnId) -> "tuple[Phrase, Phrase]":
        rest, at = self.chosen.words[len(words) :].strip(), self.said_by(words)
        parted = [each for other in self.chosen.or_perhaps if (each := shared_out(other, (words, rest))) is not None]
        in_doubt = self.chosen.in_doubt
        in_rest = in_doubt_after(words, in_doubt)
        return (
            replace(
                self._saying(words, or_perhaps=[each[0] for each in parted], in_doubt=in_doubt),
                heard=replace(self.heard, end=at),
            ),
            replace(
                self._saying(rest, or_perhaps=[each[1] for each in parted], in_doubt=in_rest),
                heard=replace(self.heard, start=at),
                turn=goes_on_in,
            ),
        )

    def _saying(self, words: str, *, or_perhaps: Sequence[str], in_doubt: frozenset[int]) -> "Phrase":
        others = tuple(dict.fromkeys(other for other in or_perhaps if other not in {"", words}))
        return replace(
            self,
            hearings=(HeardAs(self.chosen.language, words, self.hearings[0].fit, in_doubt),),
            chosen=replace(self.chosen, words=words, or_perhaps=others, in_doubt=in_doubt),
        )


def fittest_first(made_out: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return sorted(made_out, key=lambda each: -each.fit)


def as_heard(hearings: Sequence[HeardAs], *, language: SpokenLanguage, may_change: bool) -> Chosen:
    best = hearings[0]
    return Chosen(language, best.words, or_perhaps(best, hearings), best.in_doubt, may_change, read_with=None)


def heard_in(language: SpokenLanguage, fittest_first: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return [each for each in fittest_first if each.language == language] or fittest_first


def or_perhaps(best: HeardAs, made_out: Sequence[HeardAs]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(each.words for each in made_out if each.words != best.words))
