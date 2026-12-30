from collections.abc import Callable, Iterable, Iterator, Sequence
from collections.abc import Set as AbstractSet
from typing import Protocol

from voicewell.session.asks import Asks, ItsSession
from voicewell.session.captions import Captions
from voicewell.session.ids import AudioKey, TurnId, VoiceNumber
from voicewell.session.messages import (
    CaughtUp,
    EndSession,
    FromPhoneLetIn,
    HostsCredits,
    LanguageChange,
    LanguageChosen,
    LanguagesChanged,
    LetIn,
    NameVoice,
    NotTranslated,
    PeopleHere,
    SaidBy,
    SessionEnded,
    ToPhone,
    VoiceNamed,
    VoicesNotRead,
)
from voicewell.session.voices import Voices, WhoIsWho
from voicewell.shared.desk_link import SessionKey, SessionOrder
from voicewell.shared.languages import LanguageCode

__all__ = ["Phones"]

_ENDS_LEFT_EMPTY_SECONDS = 5 * 60


type _Fact = (
    LetIn | HostsCredits | NotTranslated | VoicesNotRead | VoiceNamed | SaidBy | PeopleHere | CaughtUp | SessionEnded
)


class Phone(Protocol):
    @property
    def audio_key(self) -> AudioKey: ...

    def tell(self, message: ToPhone) -> None: ...

    async def told_all(self) -> None: ...


class _Here:
    def __init__(self, phone: Phone, *, hosts: bool) -> None:
        self.hosts = hosts
        self._phone = phone
        self._known = dict[object, _Fact]()
        self._said_by = dict[TurnId, VoiceNumber | None]()

    def should_know(self, facts: Iterable[_Fact]) -> None:
        for fact in facts:
            match fact:
                case SaidBy(voice, turns):
                    news = tuple(turn for turn in turns if self._said_by.get(turn) != voice)
                    self._said_by |= dict.fromkeys(news, voice)
                    if news:
                        self._phone.tell(SaidBy(voice, news))
                case VoiceNamed(voice):
                    self._knows(fact, about=(VoiceNamed, voice))
                case (
                    LetIn()
                    | HostsCredits()
                    | NotTranslated()
                    | VoicesNotRead()
                    | PeopleHere()
                    | CaughtUp()
                    | SessionEnded()
                ):
                    self._knows(fact, about=type(fact))

    def _knows(self, fact: _Fact, *, about: object) -> None:
        if self._known.get(about) != fact:
            self._known[about] = fact
            self._phone.tell(fact)


class Phones:
    def __init__(
        self,
        order: SessionOrder,
        captions: Captions,
        voices: Voices,
        *,
        asks: Asks,
        session: ItsSession,
    ) -> None:
        self._order = order
        self._captions = captions
        self._voices = voices
        self._asks = asks
        self._session = session
        self._here: dict[Phone, _Here] = {}
        self._who = WhoIsWho({}, {}, {})
        self._credits_low = False
        self._stop_waiting_for_someone = self._ends_left_empty()

    @property
    def here(self) -> Sequence[Phone]:
        return tuple(self._here)

    def let_in(self, key: SessionKey, phone: Phone) -> bool:
        if key not in (self._order.host_key, self._order.guest_key):
            return False
        self._stop_waiting_for_someone()
        self._here[phone] = _Here(phone, hosts=key == self._order.host_key)
        self.bring_up_to_date()
        return True

    def heard_from(self, phone: Phone, message: FromPhoneLetIn) -> None:
        match message:
            case LanguageChosen(language):
                self._chose(phone, language)
            case NameVoice(bubble, name, remember):
                self._voices.name(bubble, name, remember=remember)
            case EndSession():
                if self._here[phone].hosts:
                    self._session.end()

    def left(self, phone: Phone) -> None:
        before, language = self._read_here(), self._captions.language_of(phone)
        self._captions.left_by(phone)
        del self._here[phone]
        if not self._here and not self._session.is_over:
            self._stop_waiting_for_someone = self._ends_left_empty()
        self.bring_up_to_date()
        if language is not None:
            self._tell_if_languages_changed(phone, "left", language, before=before)

    def follow(self, who: WhoIsWho) -> None:
        self._who = who
        self.bring_up_to_date()

    def credits_are(self, *, low: bool) -> None:
        self._credits_low = low
        self.bring_up_to_date()

    def bring_up_to_date(self) -> None:
        for phone, here in self._here.items():
            here.should_know(self._facts_for(phone, hosts=here.hosts))

    def _facts_for(self, phone: Phone, *, hosts: bool) -> Iterator[_Fact]:
        yield LetIn(phone.audio_key)
        if self._asks.writer is None:
            yield NotTranslated()
        if hosts:
            yield HostsCredits(self._credits_low)
            if not self._session.voices_read:
                yield VoicesNotRead()
        for voice, name in self._who.names.items():
            yield VoiceNamed(voice, name)
        for by in dict.fromkeys(self._who.said.values()):
            yield SaidBy(by, tuple(turn for turn, voice in self._who.said.items() if voice == by))
        yield PeopleHere(len(self._here))
        if self._captions.language_of(phone) is not None:
            yield CaughtUp()
        if self._session.is_over:
            yield SessionEnded()

    def _ends_left_empty(self) -> Callable[[], object]:
        return self._asks.after(_ENDS_LEFT_EMPTY_SECONDS, self._session.end)

    def _chose(self, phone: Phone, language: LanguageCode) -> None:
        before, had_chosen = self._read_here(), self._captions.language_of(phone) is not None
        self._captions.read_by(phone, language)
        self.bring_up_to_date()
        self._tell_if_languages_changed(phone, "changed" if had_chosen else "joined", language, before=before)

    def _read_here(self) -> AbstractSet[LanguageCode]:
        return {language for phone in self._here if (language := self._captions.language_of(phone)) is not None}

    def _tell_if_languages_changed(
        self, whose: Phone, change: LanguageChange, language: LanguageCode, *, before: AbstractSet[LanguageCode]
    ) -> None:
        if before and before != self._read_here():
            for phone in self._here:
                if self._captions.language_of(phone) is not None:
                    phone.tell(LanguagesChanged(change, language, phone is whose))
