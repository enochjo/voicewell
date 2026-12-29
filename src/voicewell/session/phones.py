import asyncio
from collections.abc import Iterator, Mapping
from collections.abc import Set as AbstractSet
from datetime import timedelta
from typing import Protocol

from voicewell.session.captions import Captions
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
from voicewell.session.voices import Voices, WhoIsWho
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import SessionOrder

__all__ = ["Phones"]

_ENDS_LEFT_EMPTY = timedelta(minutes=5)


class Phone(Protocol):
    @property
    def audio_key(self) -> str: ...

    def tell(self, message: ToPhone) -> None: ...

    async def told_all(self) -> None: ...


class ItsSession(Protocol):
    @property
    def is_over(self) -> bool: ...

    def end(self) -> None: ...


class Phones:
    def __init__(
        self,
        order: SessionOrder,
        captions: Captions,
        voices: Voices,
        *,
        clock: Clock,
        session: ItsSession,
    ) -> None:
        self._order = order
        self._captions = captions
        self._voices = voices
        self._clock = clock
        self._session = session
        self._here: dict[Phone, bool] = {}
        self._emptied_at = clock.now()
        self._voices_read: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self._told = WhoIsWho({}, {}, {})
        self._credits_low = False

    def open(self, *, voices_read: bool) -> None:
        self._voices_read.set_result(voices_read)

    async def let_in(self, key: str, phone: Phone) -> bool:
        voices_read = await asyncio.shield(self._voices_read)
        if key not in (self._order.host_key, self._order.guest_key):
            return False
        hosts = key == self._order.host_key
        phone.tell(LetIn(phone.audio_key))
        if hosts:
            phone.tell(HostsCredits(self._credits_low))
            if not voices_read:
                phone.tell(VoicesNotRead())
        for voice, name in self._told.names.items():
            phone.tell(VoiceNamed(voice, name))
        for said_by in _by_voice(self._told.said):
            phone.tell(said_by)
        self._here[phone] = hosts
        self._tell_everyone(PeopleHere(len(self._here)))
        if self._session.is_over:
            phone.tell(SessionEnded())
        return True

    def heard_from(self, phone: Phone, message: FromPhoneLetIn) -> None:
        match message:
            case LanguageChosen(language):
                self._chose(phone, language)
            case NameVoice(bubble, name, remember):
                self._voices.name(bubble, name, remember=remember)
            case EndSession():
                if self._here[phone]:
                    self._session.end()

    def left(self, phone: Phone) -> None:
        before, language = self._read_here(), self._captions.language_of(phone)
        self._captions.left_by(phone)
        del self._here[phone]
        self._emptied_at = self._clock.now()
        self._tell_everyone(PeopleHere(len(self._here)))
        if language is not None:
            self._tell_if_languages_changed(phone, "left", language, before=before)

    async def left_empty(self) -> None:
        while True:
            now = self._clock.now()
            left = (now if self._here else self._emptied_at) + _ENDS_LEFT_EMPTY - now
            if left <= timedelta(0):
                return
            await self._clock.sleep(left.total_seconds())

    def follow(self, who: WhoIsWho) -> None:
        told, self._told = self._told, who
        for voice, name in who.names.items():
            if told.names.get(voice) != name:
                self._tell_everyone(VoiceNamed(voice, name))
        for said_by in _by_voice({turn: voice for turn, voice in who.said.items() if told.said.get(turn) != voice}):
            self._tell_everyone(said_by)

    def credits_are(self, *, low: bool) -> None:
        if low != self._credits_low:
            self._credits_low = low
            for phone, hosts in self._here.items():
                if hosts:
                    phone.tell(HostsCredits(low))

    def say_ended(self) -> None:
        self._tell_everyone(SessionEnded())

    async def told_all(self) -> None:
        for phone in list(self._here):
            await phone.told_all()

    def _chose(self, phone: Phone, language: str) -> None:
        before, had_chosen = self._read_here(), self._captions.language_of(phone) is not None
        self._captions.read_by(phone, language)
        if not had_chosen:
            phone.tell(CaughtUp())
        self._tell_if_languages_changed(phone, "changed" if had_chosen else "joined", language, before=before)

    def _read_here(self) -> AbstractSet[str]:
        return {language for phone in self._here if (language := self._captions.language_of(phone)) is not None}

    def _tell_if_languages_changed(
        self, whose: Phone, change: LanguageChange, language: str, *, before: AbstractSet[str]
    ) -> None:
        if before and before != self._read_here():
            for phone in self._here:
                if self._captions.language_of(phone) is not None:
                    phone.tell(LanguagesChanged(change, language, phone is whose))

    def _tell_everyone(self, message: ToPhone) -> None:
        for phone in self._here:
            phone.tell(message)


def _by_voice(said: Mapping[int, int | None]) -> Iterator[SaidBy]:
    for voice in dict.fromkeys(said.values()):
        yield SaidBy(voice, tuple(turn for turn, by in said.items() if by == voice))
