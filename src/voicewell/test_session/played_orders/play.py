import itertools
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial

from voicewell.played_phone import Screen
from voicewell.session.conversation import Conversation
from voicewell.session.hearing import LiveTurn, SettledTurn, TurnGone
from voicewell.session.ids import AudioKey, TurnId
from voicewell.session.listener import HeardAs, HeardLive
from voicewell.session.messages import CaughtUp, EndSession, FromPhoneLetIn, LanguageChosen, NameVoice, ToPhone
from voicewell.shared.desk_link import Orders
from voicewell.shared.languages import LanguageCode
from voicewell.shared.wire import written
from voicewell.test_session.played_orders.events import (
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
    SettlesWithMore,
    TimePasses,
)
from voicewell.test_session.played_orders.held_asks import Asked, HeldAsks
from voicewell.test_session.played_table import an_order

SPOKEN: LanguageCode = "eng_Latn"
_ENOUGH_EVENTS = 100
_LONGER_THAN_ANYONE_WAITS_SECONDS = 600.0
_WHEN = datetime(2026, 1, 1, tzinfo=UTC)

type _Events = Iterator[tuple[Event, Callable[[], None]]]


@dataclass(frozen=True)
class Cast:
    turns: int
    phones: tuple[str, ...]
    languages: tuple[LanguageCode, ...]
    names: tuple[str, ...]
    translated: bool


@dataclass(frozen=True)
class _MadeUpHeard:
    hearings: tuple[HeardAs, ...]
    voiceprint: tuple[float, ...]

    async def judged(self, readings: object, *, language: LanguageCode) -> tuple[HeardAs, ...]:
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
        self._said: set[TurnId] = set()
        self._settled = Counter[TurnId]()
        self._live: set[TurnId] = set()
        self._credits_low = False

    def may_happen(self) -> Mapping[Event, Callable[[], None]]:
        return dict(self._events())

    def happens(self, event: Event) -> Moment:
        asked = self._asked_by(event) if isinstance(event, IsAnswered) else None
        self.may_happen()[event]()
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
        for turn in () if self._conversation.is_over else sorted(self._live):
            yield Settles(turn, _words(turn))
        for _ in range(_ENOUGH_EVENTS):
            answers = [event for event in self.may_happen() if isinstance(event, IsAnswered)]
            if answers:
                yield answers[0]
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
        for turn in map(TurnId, range(1, self._cast.turns + 1)):
            words, more = _words(turn), f"{_words(turn)} and more"
            if turn in self._live:
                yield Settles(turn, words), partial(self._settles, turn, words)
                yield SettlesWithMore(turn, more), partial(self._settles, turn, more)
                yield Goes(turn), partial(self._goes, turn)
            elif turn <= len(self._said) + 1:
                says = more if turn in self._said else words
                yield IsSaid(turn, says), partial(self._is_said, turn, says)

    def _is_said(self, turn: TurnId, words: str) -> None:
        self._said.add(turn)
        self._live.add(turn)
        self._conversation.turns.heard(LiveTurn(turn, 1.0, HeardLive(words, _sound(turn))))

    def _settles(self, turn: TurnId, words: str) -> None:
        self._live.discard(turn)
        self._settled[turn] += 1
        self._asks.are_words_of(turn, words)
        heard = _MadeUpHeard((HeardAs(SPOKEN, words, -1.0),), _sound(turn))
        self._conversation.turns.heard(
            SettledTurn(turn, 1.0, heard, _WHEN, _WHEN + timedelta(seconds=self._settled[turn]))
        )

    def _goes(self, turn: TurnId) -> None:
        self._live.discard(turn)
        self._conversation.turns.heard(TurnGone(turn))

    def _credits_are(self, *, low: bool) -> None:
        self._credits_low = low
        self._conversation.ordered(Orders(credits_low=low, end=False))

    def _somebody_taps(self, name: str) -> _Events:
        phone = self._phones.get(name)
        if phone is None:
            yield Arrives(name), partial(self._arrives, name)
            return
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


def _words(turn: TurnId) -> str:
    return f"point {turn}"


def _sound(turn: TurnId) -> tuple[float, ...]:
    return (1.0, 0.0) if turn % 2 else (0.0, 1.0)
