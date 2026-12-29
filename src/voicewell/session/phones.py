from collections.abc import Callable, Iterator, Sequence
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
    PeopleHere,
    SaidBy,
    SessionEnded,
    ToPhone,
    VoiceNamed,
    VoicesNotRead,
)
from voicewell.session.voices import Voices
from voicewell.shared.desk_link import PageKey, SessionOrder
from voicewell.shared.languages import Language
from voicewell.shared.names import MadeName

__all__ = ["Phones"]

_ENDS_LEFT_EMPTY_SECONDS = 5 * 60


type _Fact = LetIn | HostsCredits | VoicesNotRead | VoiceNamed | SaidBy | PeopleHere | CaughtUp | SessionEnded


class Phone(Protocol):
    @property
    def audio_key(self) -> AudioKey: ...

    def tell(self, message: ToPhone) -> None: ...

    async def told_all(self) -> None: ...


class _Here:
    def __init__(self, phone: Phone, *, hosts: bool) -> None:
        self.hosts = hosts
        self._phone = phone
        self._told: Sequence[_Fact] = ()

    def should_know(self, facts: Sequence[_Fact]) -> None:
        before, self._told = self._told, facts
        for fact in facts:
            match fact:
                case SaidBy(voice, turns):
                    if news := tuple(turn for turn in turns if turn not in _turns_of(voice, told=before)):
                        self._phone.tell(SaidBy(voice, news))
                case (LetIn() | HostsCredits() | VoicesNotRead() | VoiceNamed()) | (
                    PeopleHere() | CaughtUp() | SessionEnded()
                ):
                    if fact not in before:
                        self._phone.tell(fact)


def _turns_of(voice: VoiceNumber | None, *, told: Sequence[_Fact]) -> AbstractSet[TurnId]:
    return {turn for fact in told if isinstance(fact, SaidBy) and fact.voice == voice for turn in fact.bubbles}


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
        self._credits_low = False
        self._stop_waiting_for_someone = self._ends_left_empty()

    @property
    def here(self) -> Sequence[Phone]:
        return tuple(self._here)

    def let_in(self, key: PageKey, phone: Phone) -> bool:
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

    def credits_are(self, *, low: bool) -> None:
        self._credits_low = low
        self.bring_up_to_date()

    def bring_up_to_date(self) -> None:
        for phone, here in self._here.items():
            here.should_know(tuple(self._facts_for(phone, hosts=here.hosts)))

    def _facts_for(self, phone: Phone, *, hosts: bool) -> Iterator[_Fact]:
        yield LetIn(phone.audio_key)
        if hosts:
            yield HostsCredits(self._credits_low)
            if not self._session.voices_read:
                yield VoicesNotRead()
        for voice, name in self._voices.names.items():
            yield VoiceNamed(voice, MadeName(name))
        said_by = self._voices.said_by
        for by in dict.fromkeys(said_by.values()):
            yield SaidBy(by, tuple(turn for turn, voice in said_by.items() if voice == by))
        yield PeopleHere(len(self._here))
        if self._captions.language_of(phone) is not None:
            yield CaughtUp()
        if self._session.is_over:
            yield SessionEnded()

    def _ends_left_empty(self) -> Callable[[], object]:
        return self._asks.after(_ENDS_LEFT_EMPTY_SECONDS, self._session.end)

    def _chose(self, phone: Phone, language: Language) -> None:
        before, had_chosen = self._read_here(), self._captions.language_of(phone) is not None
        self._captions.read_by(phone, language)
        self.bring_up_to_date()
        self._tell_if_languages_changed(phone, "changed" if had_chosen else "joined", language, before=before)

    def _read_here(self) -> AbstractSet[Language]:
        return {language for phone in self._here if (language := self._captions.language_of(phone)) is not None}

    def _tell_if_languages_changed(
        self, whose: Phone, change: LanguageChange, language: Language, *, before: AbstractSet[Language]
    ) -> None:
        if before and before != self._read_here():
            for phone in self._here:
                if self._captions.language_of(phone) is not None:
                    phone.tell(LanguagesChanged(change, language, phone is whose))
