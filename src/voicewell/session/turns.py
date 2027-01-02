from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cached_property, partial

from voicewell.session.asks import Asks
from voicewell.session.hearing import LivePhrase, PhraseGone, SaidPhrase, SettledPhrase
from voicewell.session.ids import PhraseId, TurnId
from voicewell.session.listener import Heard, HeardAs, letters
from voicewell.session.messages import Words, joined
from voicewell.session.phrases import Chosen, Phrase, fittest_first, heard_in, or_perhaps
from voicewell.session.phrases_in_turns import PhrasesInTurns
from voicewell.session.spoken_language import Misfits, together
from voicewell.session.spoken_words import shared_out, with_doubt
from voicewell.session.voices import Voices
from voicewell.session.writer import Said, ToRead
from voicewell.shared.languages import SpokenLanguage

__all__ = ["TURNS_BEFORE", "Settled", "TurnNow", "Turns"]

TURNS_BEFORE = 12
_A_READING_GAINS_PER_LETTER = 1.0


@dataclass(frozen=True)
class Settled:
    language: SpokenLanguage
    said: Said
    phrases: Mapping[PhraseId, str]
    in_doubt: Mapping[PhraseId, frozenset[int]]
    or_perhaps: tuple[str, ...]
    before: tuple[Said, ...]
    may_change: bool
    start: datetime
    end: datetime
    misfits: Misfits

    def same_words_as(self, other: "Settled") -> bool:
        return self.language == other.language and self.letters == other.letters

    @cached_property
    def letters(self) -> str:
        return letters(self.said.words)

    @property
    def words(self) -> Words:
        return self._words_of(self.phrases)

    def _words_of(self, phrases: Iterable[PhraseId]) -> Words:
        return joined(*(with_doubt(self.phrases[phrase], self.in_doubt[phrase]) for phrase in phrases))

    def said_since(self, earlier: "Settled") -> Words | None:
        if self.language != earlier.language or self.phrases.keys().isdisjoint(earlier.phrases):
            return None
        return self._words_of(phrase for phrase in self.phrases if phrase not in earlier.phrases)

    def goes_on_from(self, earlier: "Settled") -> bool:
        return self.language == earlier.language and all(
            letters(words) == letters(self.phrases.get(phrase, "")) for phrase, words in earlier.phrases.items()
        )

    def keeps_some_of(self, earlier: "Settled") -> bool:
        return self.language == earlier.language and any(
            letters(words) == letters(self.phrases.get(phrase, "")) for phrase, words in earlier.phrases.items()
        )


@dataclass(frozen=True)
class TurnNow:
    settled: Settled | None
    being_said: str

    @property
    def may_change(self) -> bool:
        return bool(self.being_said) or self.settled is None or self.settled.may_change


@dataclass(frozen=True)
class _Choice:
    phrase: SaidPhrase
    judge: Heard
    language: SpokenLanguage
    hearings: Sequence[HeardAs]
    earlier: Mapping[PhraseId, str]


@dataclass(frozen=True)
class _Choosing:
    choice: _Choice
    withdraw: Callable[[], object]
    is_late: bool


class Turns:
    def __init__(self, asks: Asks, voices: Voices, *, tell: Callable[[TurnId], None]) -> None:
        self._asks = asks
        self._voices = voices
        self._tell = tell
        self._phrases = PhrasesInTurns(voices)
        self._choosing: dict[PhraseId, _Choosing] = {}
        self._turns: dict[TurnId, TurnNow] = {}

    def now(self, turn: TurnId) -> TurnNow | None:
        return self._turns.get(turn)

    def is_shown(self, phrase: PhraseId) -> bool:
        return phrase in self._phrases

    def in_order(self, turns: Container[TurnId]) -> Sequence[TurnId]:
        return [turn for turn in self._turns if turn in turns]

    def still_changing(self) -> Sequence[TurnId]:
        return [turn for turn, now in self._turns.items() if now.may_change]

    def heard(self, what: LivePhrase | SettledPhrase | PhraseGone) -> None:
        match what:
            case PhraseGone():
                self._follow(self._phrases.goes(what))
            case LivePhrase():
                self._follow(self._phrases.is_said(what))
            case SettledPhrase():
                self._settles(what)

    def _follow(self, changed: AbstractSet[TurnId]) -> None:
        for phrase, choosing in list(self._choosing.items()):
            if self._still_open(choosing.choice) is None:
                self._choose_no_more(phrase)
        for turn in sorted(changed):
            self._look_again(turn)

    def _look_again(self, turn: TurnId) -> None:
        settled, live = self._phrases.settled_in(turn), self._phrases.live_in(turn)
        if settled or live:
            being_said = " ".join(each.heard.words for each in live)
            self._turns[turn] = TurnNow(self._as_one(turn, settled) if settled else None, being_said)
        else:
            self._turns.pop(turn, None)
        self._tell(turn)

    def _as_one(self, turn: TurnId, phrases: Sequence[Phrase]) -> Settled:
        chosen = [phrase.chosen for phrase in phrases]
        words = {phrase.heard.id: phrase.chosen.words for phrase in phrases}
        return Settled(
            chosen[0].language,
            Said(self._voices.who_said(turn), " ".join(words.values())),
            words,
            {phrase.heard.id: phrase.chosen.in_doubt for phrase in phrases},
            tuple(
                " ".join([*list(words.values())[:place], other, *list(words.values())[place + 1 :]])
                for place, each in enumerate(chosen)
                for other in each.or_perhaps
            ),
            self._before(turn),
            may_change=any(each.may_change for each in chosen),
            start=phrases[0].heard.start,
            end=phrases[-1].heard.end,
            misfits=together([phrase.misfits for phrase in phrases]),
        )

    def _settles(self, settled: SettledPhrase) -> None:
        said = settled.said
        self._follow(self._phrases.settles(said, may_change=self._asks.writer is not None))
        phrase = self._phrases.settled(said.id)
        assert phrase is not None, "it has just settled"
        language, in_turn = phrase.chosen.language, self._phrases.settled_in(phrase.turn)
        earlier = {each.heard.id: each.chosen.words for each in in_turn if each.heard.id < said.id}
        hearings = heard_in(language, phrase.hearings)
        self._ask_what_was_said(_Choice(said, settled.judge, language, hearings, earlier), turn=phrase.turn)

    def _ask_what_was_said(self, choice: _Choice, *, turn: TurnId) -> None:
        writer = self._asks.writer
        if writer is None:
            return
        best_last = tuple(
            dict.fromkeys(" ".join([*choice.earlier.values(), each.words]) for each in reversed(choice.hearings))
        )
        for phrase in choice.earlier:
            if (choosing := self._choosing.get(phrase)) is not None and choosing.is_late:
                self._choose_no_more(phrase)
        withdraw = writer.readings(
            ToRead(choice.language, self._voices.who_said(turn), best_last, self._before(turn)),
            partial(self._suggested, choice),
            if_late=partial(self._left_as_heard, choice),
        )
        self._choosing[choice.phrase.id] = _Choosing(choice, withdraw, is_late=False)

    def _choose_no_more(self, phrase: PhraseId) -> None:
        if (choosing := self._choosing.pop(phrase, None)) is not None:
            choosing.withdraw()

    def _left_as_heard(self, choice: _Choice) -> None:
        said = self._still_open(choice)
        if said is not None:
            self._choosing[choice.phrase.id] = replace(self._choosing[choice.phrase.id], is_late=True)
            chosen = replace(said.chosen, may_change=False)
            self._follow(self._phrases.is_decided(choice.phrase.id, chosen, earlier={}))

    def _still_open(self, choice: _Choice) -> Phrase | None:
        said, choosing = self._phrases.settled(choice.phrase.id), self._choosing.get(choice.phrase.id)
        is_open = choosing is not None and choosing.choice is choice
        is_as_asked = said is not None and said.heard is choice.phrase and said.chosen.language == choice.language
        return said if is_open and is_as_asked else None

    def _suggested(self, choice: _Choice, readings: tuple[str, ...] | None) -> None:
        said = self._still_open(choice)
        if said is None:
            return
        among = [*choice.earlier.values(), choice.hearings[0].words]
        shared = [words for reading in readings or () if (words := shared_out(reading, among)) is not None]
        newest = [*dict.fromkeys(words[-1] for words in shared if words[-1])]
        self._choosing[choice.phrase.id] = replace(self._choosing[choice.phrase.id], is_late=False)
        if newest:
            then = partial(self._decided, choice, shared)
            self._asks.judged(choice.judge, newest, language=choice.language, then=then)
        elif readings == ():
            self._follow(self._phrases.goes(PhraseGone(choice.phrase.id, choice.phrase.carries_on)))
        else:
            self._decided(choice, (), None)

    def _decided(self, choice: _Choice, shared: Sequence[Sequence[str]], read: Sequence[HeardAs] | None) -> None:
        said, hearings = self._still_open(choice), choice.hearings
        if said is None:
            return
        best_read = max(read or (), key=_worth_as_read, default=hearings[0])
        best = best_read if _worth_as_read(best_read) >= hearings[0].fit else hearings[0]
        words, read_with = best.words, None if best is hearings[0] else choice.phrase.id
        if said.chosen.read_with is not None and letters(said.chosen.words) == letters(best.words):
            words, read_with = said.chosen.words, said.chosen.read_with
        chosen = Chosen(
            said.chosen.language,
            words,
            or_perhaps(best, fittest_first([*(read or ()), *hearings])),
            in_doubt=best.in_doubt,
            may_change=False,
            read_with=read_with,
        )
        del self._choosing[choice.phrase.id]
        written = next((words for words in shared if words[-1] == best.words), ())
        earlier = dict(zip(choice.earlier, written, strict=False))
        self._follow(self._phrases.is_decided(choice.phrase.id, chosen, earlier=earlier))

    def _before(self, turn: TurnId) -> tuple[Said, ...]:
        before = sorted(
            (other, now.settled.said.words)
            for other, now in self._turns.items()
            if other < turn and now.settled is not None
        )
        return tuple(Said(self._voices.who_said(other), words) for other, words in before[-TURNS_BEFORE:])


def _worth_as_read(reading: HeardAs) -> float:
    return reading.fit + _A_READING_GAINS_PER_LETTER * len(letters(reading.words))
