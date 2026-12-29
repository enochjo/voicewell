import asyncio
from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import Protocol

from voicewell.session.captions import Captions
from voicewell.session.messages import (
    EndSession,
    FromPhoneLetIn,
    HostsCredits,
    LanguageChosen,
    LetIn,
    NameVoice,
    SaidBy,
    SessionChange,
    SessionEnded,
    SessionLanguages,
    ToPhone,
    VoiceNamed,
    VoicesNotRead,
)
from voicewell.session.voices import Voices, WhoIsWho
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import SessionOrder
from voicewell.shared.languages import SPEAKABLE

__all__ = ["Phones"]

_ENDS_LEFT_EMPTY = timedelta(minutes=5)


class Phone(Protocol):
    @property
    def audio_key(self) -> str: ...

    def tell(self, message: ToPhone) -> None: ...

    async def told_all(self) -> None: ...


class Phones:
    def __init__(
        self,
        order: SessionOrder,
        captions: Captions,
        voices: Voices,
        *,
        clock: Clock,
        end: Callable[[], None],
    ) -> None:
        self._order = order
        self._captions = captions
        self._voices = voices
        self._clock = clock
        self._end = end
        self._here: dict[Phone, bool] = {}
        self._emptied_at = clock.now()
        self._voices_read: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self._told_who_said: Mapping[int, int | None] = {}
        self._told_names: dict[int, str] = {}
        self._credits_low = False
        self._ended = False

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
        for voice, name in self._told_names.items():
            phone.tell(VoiceNamed(voice, name))
        self._here[phone] = hosts
        self._tell_languages(phone, "joined", None)
        if self._ended:
            phone.tell(SessionEnded())
        return True

    def heard_from(self, phone: Phone, message: FromPhoneLetIn) -> None:
        match message:
            case LanguageChosen(language):
                if not self._ended:
                    self._chose(phone, language)
            case NameVoice(bubble, name, remember):
                self._voices.name(bubble, name, remember=remember)
            case EndSession():
                if self._here[phone]:
                    self._end()

    def left(self, phone: Phone) -> None:
        del self._here[phone]
        self._emptied_at = self._clock.now()
        read_in = self._captions.language_of(phone)
        self._captions.left_by(phone)
        self._tell_languages(phone, "left", read_in)

    async def left_empty(self) -> None:
        while True:
            now = self._clock.now()
            left = (now if self._here else self._emptied_at) + _ENDS_LEFT_EMPTY - now
            if left <= timedelta(0):
                return
            await self._clock.sleep(left.total_seconds())

    def follow(self, who: WhoIsWho) -> None:
        for named, name in who.names.items():
            if self._told_names.get(named) != name:
                self._told_names[named] = name
                self._tell_everyone(VoiceNamed(named, name))
        moved: dict[int | None, list[int]] = {}
        for turn, voice in who.said.items():
            if self._told_who_said.get(turn, voice) != voice:
                moved.setdefault(voice, []).append(turn)
        self._told_who_said = who.said
        for speaker, turns in moved.items():
            self._tell_everyone(SaidBy(speaker, tuple(turns)))

    def credits_are(self, *, low: bool) -> None:
        if low != self._credits_low:
            self._credits_low = low
            for phone, hosts in self._here.items():
                if hosts:
                    phone.tell(HostsCredits(low))

    def say_ended(self) -> None:
        self._ended = True
        self._tell_everyone(SessionEnded())

    async def told_all(self) -> None:
        for phone in list(self._here):
            await phone.told_all()

    def _chose(self, phone: Phone, language: str) -> None:
        before = self._captions.language_of(phone)
        self._captions.read_by(phone, language)
        self._tell_languages(phone, "joined" if before is None else "changed", language)

    def _tell_languages(self, changed: Phone, change: SessionChange, language: str | None) -> None:
        read = {self._captions.language_of(phone) for phone in self._here}
        in_order = tuple(code for code in SPEAKABLE if code in read)
        for phone in self._here:
            phone.tell(SessionLanguages(in_order, len(self._here), change, language, phone is changed))

    def _tell_everyone(self, message: ToPhone) -> None:
        for phone in self._here:
            phone.tell(message)
