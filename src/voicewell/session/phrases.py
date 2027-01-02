from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from voicewell.session.hearing import SaidPhrase
from voicewell.session.ids import PhraseId, TurnId
from voicewell.session.listener import HeardAs, letters, spelled_as
from voicewell.session.messages import Words, plain, within
from voicewell.session.spoken_language import Misfits
from voicewell.session.spoken_words import finished, shared_out
from voicewell.shared.languages import SpokenLanguage

__all__ = ["Chosen", "Phrase", "as_heard", "fittest_first", "heard_in", "or_perhaps"]


@dataclass(frozen=True)
class Chosen:
    language: SpokenLanguage
    says: Words
    or_perhaps: tuple[str, ...]
    may_change: bool
    read_with: PhraseId | None

    @property
    def words(self) -> str:
        return plain(self.says)

    @property
    def may_end_a_turn(self) -> bool:
        return self.read_with is None or finished(self.words) == self.words

    def written_as(self, words: str, *, read_with: PhraseId) -> "Chosen":
        was_read_later = self.read_with is not None and self.read_with >= read_with
        if was_read_later or letters(words) != letters(self.words):
            return self
        return replace(self, says=spelled_as(words, self.says), read_with=read_with)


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
        whole, at = self.chosen.words, self.said_by(words)
        rest = whole[len(words) :].lstrip()
        others = [each for other in self.chosen.or_perhaps if (each := shared_out(other, (words, rest))) is not None]
        return (
            replace(
                self._saying(within(self.chosen.says, range(len(words))), or_perhaps=[each[0] for each in others]),
                heard=replace(self.heard, end=at),
            ),
            replace(
                self._saying(
                    within(self.chosen.says, range(len(whole) - len(rest), len(whole))),
                    or_perhaps=[each[1] for each in others],
                ),
                heard=replace(self.heard, start=at),
                turn=goes_on_in,
            ),
        )

    def _saying(self, says: Words, *, or_perhaps: Sequence[str]) -> "Phrase":
        others = tuple(dict.fromkeys(other for other in or_perhaps if other not in {"", plain(says)}))
        return replace(
            self,
            hearings=(HeardAs(self.chosen.language, says, self.hearings[0].fit),),
            chosen=replace(self.chosen, says=says, or_perhaps=others),
        )


def fittest_first(made_out: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return sorted(made_out, key=lambda each: -each.fit)


def as_heard(hearings: Sequence[HeardAs], *, language: SpokenLanguage, may_change: bool) -> Chosen:
    best = hearings[0]
    return Chosen(language, best.says, or_perhaps(best, hearings), may_change, read_with=None)


def heard_in(language: SpokenLanguage, fittest_first: Sequence[HeardAs]) -> Sequence[HeardAs]:
    return [each for each in fittest_first if each.language == language] or fittest_first


def or_perhaps(best: HeardAs, made_out: Sequence[HeardAs]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(each.words for each in made_out if each.words != best.words))
