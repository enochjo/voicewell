import itertools
import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial

from voicewell.played_phone import Screen
from voicewell.session.conversation import Conversation
from voicewell.session.hearing import CarriesOn, LivePhrase, PhraseGone, SaidPhrase, SettledPhrase
from voicewell.session.ids import AudioKey, PhraseId
from voicewell.session.listener import HeardAs, HeardLive
from voicewell.session.messages import CaughtUp, EndSession, FromPhoneLetIn, LanguageChosen, NameVoice, ToPhone
from voicewell.shared.desk_link import Orders
from voicewell.shared.languages import LanguageCode, SpokenLanguage
from voicewell.shared.wire import written
from voicewell.test_session.played_orders.events import (
    SPOKEN,
    Arrives,
    Chooses,
    CreditsAre,
    EndsIt,
    Event,
    FrontDeskEndsIt,
    Goes,
    IsAnswered,
    IsSaid,
    Leaves,
    Names,
    Question,
    Settles,
    TimePasses,
)
from voicewell.test_session.played_orders.held_asks import KOREAN_FOR, Asked, HeldAsks
from voicewell.test_session.played_table import an_order

_ENOUGH_EVENTS = 100
_LONGER_THAN_ANYONE_WAITS_SECONDS = 600.0
_WHEN = datetime(2026, 1, 1, tzinfo=UTC)
_LESS_FIT = 5.0

type _Events = Iterator[tuple[Event, Callable[[], None]]]


@dataclass(frozen=True)
class Cast:
    speakers: int
    phrases: int
    phones: tuple[str, ...]
    languages: tuple[LanguageCode, ...]
    names: tuple[str, ...]
    translated: bool
    phrase_seconds: float = 1.0
    pause_seconds: float = 0.5
    says: tuple[str, ...] = ("point",)
    speaks: tuple[tuple[SpokenLanguage, SpokenLanguage | None], ...] = ((SPOKEN, None),)
    phones_stay: bool = False


@dataclass(frozen=True)
class _MadeUpHeard:
    hearings: tuple[HeardAs, ...]
    voiceprint: tuple[float, ...]

    async def judged(self, readings: object, *, language: SpokenLanguage) -> tuple[HeardAs, ...]:
        raise AssertionError(f"what decides waited for {readings} to be judged in {language}")


class PlayedPhone:
    def __init__(self, audio_key: AudioKey) -> None:
        self.audio_key = audio_key
        self.screen = Screen()
        self.language: LanguageCode | None = None
        self.last_told: dict[type[ToPhone], ToPhone] = {}
        self.read_as_it_caught_up: int | None = None

    def tell(self, message: ToPhone) -> None:
        self.screen.follow(written(message))
        self.last_told[type(message)] = message
        if isinstance(message, CaughtUp) and self.read_as_it_caught_up is None:
            self.read_as_it_caught_up = len(self.screen.bubbles)

    async def told_all(self) -> None:
        raise AssertionError(f"what decides waited for {self.audio_key}")


@dataclass(frozen=True)
class Moment:
    event: Event
    answered: Asked | None
    asked: Sequence[Asked]
    phones: Mapping[str, PlayedPhone]
    is_over: bool
    all_saved: bool
    names_kept: Sequence[str]


class Play:
    def __init__(self, cast: Cast) -> None:
        self._cast = cast
        self._order = an_order()
        self._asks = HeldAsks(has_a_writer=cast.translated)
        self._conversation = Conversation(self._order.keys, (), self._asks)
        self._phones: dict[str, PlayedPhone] = {}
        self._carries_on: dict[PhraseId, PhraseId | None] = {}
        self._last_said_live: dict[PhraseId, str] = {}
        self._live: set[PhraseId] = set()
        self._gone: set[PhraseId] = set()
        self._credits_low = False

    def may_happen(self) -> Sequence[Event]:
        return [event for event, _ in self._events()]

    def happens(self, event: Event) -> Moment:
        asked = self._asked_by(event) if isinstance(event, IsAnswered) else None
        next(happen for each, happen in self._events() if each == event)()
        return Moment(
            event,
            asked,
            tuple(self._asks.held),
            self._phones,
            self._conversation.is_over,
            self._conversation.all_saved,
            [voice.name for voice in self._asks.kept.values()],
        )

    def all_goes_well(self) -> Iterator[Event]:
        for phrase in () if self._conversation.is_over else sorted(self._live):
            yield self._settlings(phrase, before=self._carries_on[phrase])[0]
        for _ in range(_ENOUGH_EVENTS):
            answer = next((event for _, event in self._answers()), None)
            if answer is not None:
                yield answer
            elif not self._conversation.all_saved:
                yield TimePasses(min(self._asks.moments))

    def _events(self) -> _Events:
        if not self._conversation.is_over:
            yield from self._somebody_talks()
        for asked, event in self._answers():
            yield event, partial(self._answer, asked, event)
        seconds = min(
            (moment for moment in self._asks.moments if moment > 0), default=_LONGER_THAN_ANYONE_WAITS_SECONDS
        )
        yield TimePasses(seconds), partial(self._asks.pass_time, seconds)
        yield CreditsAre(low=not self._credits_low), partial(self._credits_are, low=not self._credits_low)
        ends = Orders(credits_low=self._credits_low, end=True)
        yield FrontDeskEndsIt(), partial(self._conversation.ordered, ends)
        for name in self._cast.phones:
            yield from self._somebody_taps(name)

    def _answers(self) -> Iterator[tuple[Asked, IsAnswered]]:
        alike = Counter[tuple[Question, float]]()
        for asked in self._asks.held:
            before = alike[asked.question, asked.seconds]
            alike[asked.question, asked.seconds] += 1
            for how in asked.may_answer:
                yield asked, IsAnswered(asked.question, how, asked.seconds, before)

    def _asked_by(self, event: IsAnswered) -> Asked:
        return next(asked for asked, each in self._answers() if each == event)

    def _answer(self, asked: Asked, event: IsAnswered) -> None:
        self._asks.held.remove(asked)
        asked.may_answer[event.how]()

    def _somebody_talks(self) -> _Events:
        carried_on = set(self._carries_on.values())
        for phrase, before in self._carries_on.items():
            if phrase in self._live or (phrase in self._gone and not self._is_followed_for_good(phrase)):
                yield from self._is_heard(phrase, before=before, is_over=phrase in carried_on)
            if phrase in self._live:
                yield Goes(phrase), partial(self._goes, phrase)
        if (newest := len(self._carries_on) + 1) <= self._cast.phrases:
            speakers = sum(before is None for before in self._carries_on.values())
            somebody_new = [None] if speakers < self._cast.speakers else []
            for before in [*somebody_new, *(each for each in self._carries_on if each not in carried_on)]:
                yield from self._is_heard(PhraseId(newest), before=before, is_over=False)

    def _is_followed_for_good(self, phrase: PhraseId) -> bool:
        following = [each for each, before in self._carries_on.items() if before == phrase]
        return any(each not in self._live | self._gone or self._is_followed_for_good(each) for each in following)

    def _is_heard(self, phrase: PhraseId, *, before: PhraseId | None, is_over: bool) -> _Events:
        if not is_over:
            words = self._words(phrase)
            says = IsSaid(phrase, f"{words} and more" if self._last_said_live.get(phrase) == words else words, before)
            yield says, partial(self._is_said, says)
        if not self._is_still_said(before):
            for settling in self._settlings(phrase, before=before):
                yield settling, partial(self._settles, settling)

    def _is_still_said(self, phrase: PhraseId | None) -> bool:
        while phrase in self._gone:
            phrase = self._carries_on[phrase]
        return phrase in self._live

    def _settlings(self, phrase: PhraseId, *, before: PhraseId | None) -> Sequence[Settles]:
        words, seconds = self._words(phrase), self._cast.phrase_seconds
        return [
            Settles(phrase, _said_in(language, words), before, seconds, language, or_else)
            for language, or_else in self._cast.speaks
        ]

    def _words(self, phrase: PhraseId) -> str:
        says = self._cast.says[phrase % len(self._cast.says)]
        return re.sub(r"\w+", rf"\g<0> {phrase}", says)

    def _after(self, phrase: PhraseId | None) -> CarriesOn | None:
        return None if phrase is None else CarriesOn(phrase, self._cast.pause_seconds)

    def _is_said(self, says: IsSaid) -> None:
        phrase = says.phrase
        self._carries_on[phrase] = says.carries_on
        self._last_said_live[phrase] = says.words
        self._gone.discard(phrase)
        self._live.add(phrase)
        live = HeardLive(says.words, self._sound(phrase))
        self._conversation.turns.heard(LivePhrase(phrase, self._after(says.carries_on), 1.0, live))

    def _settles(self, settling: Settles) -> None:
        phrase, seconds = settling.phrase, settling.seconds
        self._carries_on[phrase] = settling.carries_on
        self._gone.discard(phrase)
        self._live.discard(phrase)
        hearings = [HeardAs(settling.language, settling.words, -1.0, frozenset())]
        if settling.or_else is not None:
            hearings.append(
                HeardAs(
                    settling.or_else, _said_in(settling.or_else, self._words(phrase)), -1.0 - _LESS_FIT, frozenset()
                )
            )
        heard = _MadeUpHeard(tuple(hearings), self._sound(phrase))
        start = _WHEN + timedelta(seconds=phrase * seconds)
        self._conversation.turns.heard(
            SettledPhrase(
                SaidPhrase(
                    phrase,
                    self._after(settling.carries_on),
                    1.0,
                    heard.hearings,
                    heard.voiceprint,
                    start,
                    start + timedelta(seconds=seconds),
                ),
                judge=heard,
            )
        )

    def _goes(self, phrase: PhraseId) -> None:
        self._live.discard(phrase)
        self._gone.add(phrase)
        self._conversation.turns.heard(PhraseGone(phrase, self._after(self._carries_on[phrase])))

    def _sound(self, phrase: PhraseId) -> tuple[float, ...]:
        while (before := self._carries_on[phrase]) is not None:
            phrase = before
        return (1.0, 0.0) if phrase % 2 else (0.0, 1.0)

    def _credits_are(self, *, low: bool) -> None:
        self._credits_low = low
        self._conversation.ordered(Orders(credits_low=low, end=False))

    def _somebody_taps(self, name: str) -> _Events:
        phone = self._phones.get(name)
        if phone is None:
            yield Arrives(name), partial(self._arrives, name)
            return
        if not self._cast.phones_stay:
            yield Leaves(name), partial(self._leaves, name)
        for language in self._cast.languages:
            if language != phone.language:
                yield Chooses(name, language), partial(self._chooses, phone, language)
        for bubble, given, remember in itertools.product(phone.screen.bubbles, self._cast.names, (True, False)):
            if phone.screen.said_by.get(bubble.id) is not None:
                naming = NameVoice(bubble.id, given, remember)
                yield Names(name, bubble.id, given, remember), partial(self._says, phone, naming)
        yield EndsIt(name), partial(self._says, phone, EndSession())

    def _chooses(self, phone: PlayedPhone, language: LanguageCode) -> None:
        phone.language = language
        self._says(phone, LanguageChosen(language))

    def _says(self, phone: PlayedPhone, message: FromPhoneLetIn) -> None:
        self._conversation.phones.heard_from(phone, message)

    def _arrives(self, name: str) -> None:
        phone = self._phones[name] = PlayedPhone(AudioKey(name))
        key = self._order.host_key if name == self._cast.phones[0] else self._order.guest_key
        self._conversation.phones.let_in(key, phone)

    def _leaves(self, name: str) -> None:
        self._conversation.phones.left(self._phones.pop(name))


def _said_in(language: SpokenLanguage, words: str) -> str:
    if language == SPOKEN:
        return words
    return " ".join(KOREAN_FOR.get(word, word) for word in words.split())
