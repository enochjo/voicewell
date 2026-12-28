import asyncio
from collections.abc import Callable, Iterable
from datetime import timedelta
from typing import Protocol

from voicewell.session.phones.captions import Captions, Turn
from voicewell.session.phones.messages import (
    Bubble,
    BubbleGone,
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
from voicewell.session.voices import VoicesChanged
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


class _Here:
    def __init__(self, phone: Phone, *, hosts: bool) -> None:
        self.hosts = hosts
        self._phone = phone
        self._passed_over: frozenset[int] = frozenset()

    def pass_over(self, bubbles: Iterable[Bubble]) -> None:
        self._passed_over = frozenset(bubble.id for bubble in bubbles)

    def show(self, told: Bubble | BubbleGone) -> None:
        match told:
            case Bubble(speaking=True):
                self._passed_over -= {told.id}
                self._phone.tell(told)
            case Bubble() | BubbleGone():
                if told.id not in self._passed_over:
                    self._phone.tell(told)


class Phones:
    def __init__(
        self,
        order: SessionOrder,
        captions: Captions,
        clock: Clock,
        *,
        asked: Callable[[NameVoice | EndSession], None],
    ) -> None:
        self._order = order
        self._clock = clock
        self._asked = asked
        self._captions = captions
        self._here: dict[Phone, _Here] = {}
        self._names: dict[int, str] = {}
        self._emptied_at = clock.now()
        self._voices_read: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self._credits_low = False
        self._ended = False

    def open(self, *, voices_read: bool) -> None:
        self._voices_read.set_result(voices_read)

    async def let_in(self, key: str, phone: Phone) -> bool:
        voices_read = await asyncio.shield(self._voices_read)
        if key not in (self._order.host_key, self._order.guest_key):
            return False
        here = _Here(phone, hosts=key == self._order.host_key)
        phone.tell(LetIn(phone.audio_key))
        if here.hosts:
            phone.tell(HostsCredits(self._credits_low))
            if not voices_read:
                phone.tell(VoicesNotRead())
        for voice, name in self._names.items():
            phone.tell(VoiceNamed(voice, name))
        self._here[phone] = here
        self._tell_languages(phone, "joined", None)
        if self._ended:
            phone.tell(SessionEnded())
        return True

    def heard_from(self, phone: Phone, message: FromPhoneLetIn) -> None:
        match message:
            case LanguageChosen(language):
                if not self._ended:
                    self._chose(phone, language)
            case NameVoice():
                self._asked(message)
            case EndSession():
                if self._here[phone].hosts:
                    self._asked(message)

    def left(self, phone: Phone) -> None:
        here = self._here.pop(phone)
        self._emptied_at = self._clock.now()
        read_in = self._captions.language_of(here)
        self._captions.left_by(here)
        self._tell_languages(phone, "left", read_in)

    async def left_empty(self) -> None:
        while True:
            now = self._clock.now()
            left = (now if self._here else self._emptied_at) + _ENDS_LEFT_EMPTY - now
            if left <= timedelta(0):
                return
            await self._clock.sleep(left.total_seconds())

    def heard(self, turn: Turn) -> None:
        self._captions.heard(turn)

    def heard_nothing(self, turn: int) -> None:
        self._captions.gone(turn)

    def follow(self, change: VoicesChanged) -> None:
        for voice, name in change.names.items():
            self._names[voice] = name
            self._tell_everyone(VoiceNamed(voice, name))
        self._captions.moved(change.moved)
        for voice in sorted(set(change.moved.values())):
            self._tell_everyone(SaidBy(voice, tuple(turn for turn, now in change.moved.items() if now == voice)))

    async def caught_up(self) -> None:
        await self._captions.all_written()
        await self.told_all()

    def credits_are(self, *, low: bool) -> None:
        if low != self._credits_low:
            self._credits_low = low
            for phone, here in self._here.items():
                if here.hosts:
                    phone.tell(HostsCredits(low))

    def say_ended(self) -> None:
        self._ended = True
        self._captions.end()
        self._tell_everyone(SessionEnded())

    async def told_all(self) -> None:
        for phone in list(self._here):
            await phone.told_all()

    def _chose(self, phone: Phone, language: str) -> None:
        here = self._here[phone]
        before = self._captions.language_of(here)
        shown = self._captions.read_by(here, language)
        if before is None:
            for bubble in shown:
                phone.tell(bubble)
        elif before != language:
            here.pass_over(bubble for bubble in shown if not bubble.speaking)
        self._tell_languages(phone, "joined" if before is None else "changed", language)

    def _tell_languages(self, changed: Phone, change: SessionChange, language: str | None) -> None:
        read = {self._captions.language_of(here) for here in self._here.values()}
        in_order = tuple(code for code in SPEAKABLE if code in read)
        for phone in self._here:
            phone.tell(SessionLanguages(in_order, len(self._here), change, language, phone is changed))

    def _tell_everyone(self, message: ToPhone) -> None:
        for phone in self._here:
            phone.tell(message)
