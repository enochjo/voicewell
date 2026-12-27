import asyncio
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import Protocol

from voicewell.session.phones.captions import Captions, Show, Turn
from voicewell.session.phones.messages import (
    Bubble,
    BubbleGone,
    Corrected,
    EndSession,
    FromPhoneLetIn,
    HostsCredits,
    LanguageChosen,
    LetIn,
    NameVoice,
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
from voicewell.shared.languages import READABLE

__all__ = ["Phones"]

_ENDS_LEFT_EMPTY = timedelta(minutes=5)

_READ_ON_FOR = timedelta(minutes=1)


class Phone(Protocol):
    @property
    def audio_key(self) -> str: ...

    def tell(self, message: ToPhone) -> None: ...

    async def told_all(self) -> None: ...


class _Here:
    def __init__(self, phone: Phone, *, hosts: bool) -> None:
        self.hosts = hosts
        self.reads_in: str | None = None
        self._phone = phone
        self._passed_over: frozenset[int] = frozenset()

    def choose(self, language: str) -> None:
        self.reads_in = language

    def pass_over(self, bubbles: Iterable[Bubble]) -> None:
        self._passed_over = frozenset(bubble.id for bubble in bubbles)

    def show(self, told: Bubble | BubbleGone | Corrected) -> None:
        match told:
            case Corrected(bubbles, gone):
                self._phone.tell(Corrected(tuple(each for each in bubbles if each.id not in self._passed_over), gone))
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
        may_hear: frozenset[str],
        clock: Clock,
        *,
        captions_shown_to: Callable[[Show], Captions],
        asked: Callable[[NameVoice | EndSession], None],
    ) -> None:
        self._order = order
        self._may_hear = may_hear
        self._clock = clock
        self._asked = asked
        self._captions = captions_shown_to(self._show)
        self._here: dict[Phone, _Here] = {}
        self._names: dict[int, str] = {}
        self._emptied_at = clock.now()
        self._read_on_until: dict[str, datetime] = {}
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
        spoke = self._here.pop(phone).reads_in
        self._emptied_at = self._clock.now()
        if spoke is not None:
            self._read_on_until[spoke] = self._emptied_at + _READ_ON_FOR
        self._tell_languages(phone, "left", spoke)
        self._follow_languages()

    async def left_empty(self) -> None:
        while True:
            now = self._clock.now()
            left = (now if self._here else self._emptied_at) + _ENDS_LEFT_EMPTY - now
            if left <= timedelta(0):
                return
            await self._clock.sleep(left.total_seconds())

    def heard(self, turn: Turn) -> None:
        self._follow_languages()
        self._captions.heard(turn)

    def heard_nothing(self, turn: int) -> None:
        self._captions.gone(turn)

    def follow(self, change: VoicesChanged) -> None:
        for voice, name in change.names.items():
            self._names[voice] = name
            self._tell_everyone(VoiceNamed(voice, name))
        self._captions.joined(change.merged)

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
        self._follow_languages()
        self._tell_everyone(SessionEnded())

    async def told_all(self) -> None:
        for phone in list(self._here):
            await phone.told_all()

    def _chose(self, phone: Phone, language: str) -> None:
        here = self._here[phone]
        before = here.reads_in
        here.choose(language)
        self._follow_languages()
        if before is None:
            for bubble in self._captions.shown_in(language):
                phone.tell(bubble)
        elif before != language:
            here.pass_over(bubble for bubble in self._captions.shown_in(language) if not bubble.speaking)
        self._tell_languages(phone, "joined" if before is None else "changed", language)

    def _follow_languages(self) -> None:
        self._captions.languages_are(self._read_now(), kept=frozenset(self._read_on_until))

    def _read_now(self) -> frozenset[str]:
        if self._ended:
            return frozenset()
        now = self._clock.now()
        just_left = {language for language, until in self._read_on_until.items() if now < until}
        return self._read_here() | just_left

    def _read_here(self) -> frozenset[str]:
        return frozenset(here.reads_in for here in self._here.values() if here.reads_in is not None)

    def _show(self, language: str, told: Bubble | BubbleGone | Corrected) -> None:
        for here in self._here.values():
            if here.reads_in == language:
                here.show(told)

    def _tell_languages(self, changed: Phone, change: SessionChange, language: str | None) -> None:
        spoken = self._read_here() & self._may_hear
        in_order = tuple(code for code in READABLE if code in spoken)
        for phone in self._here:
            phone.tell(SessionLanguages(in_order, len(self._here), change, language, phone is changed))

    def _tell_everyone(self, message: ToPhone) -> None:
        for phone in self._here:
            phone.tell(message)
