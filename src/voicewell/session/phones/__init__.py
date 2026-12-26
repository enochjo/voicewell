import asyncio
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import Protocol

from voicewell.session.bubbles import BubbleNow, Bubbles, BubblesChanged, BubblesCorrected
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
from voicewell.session.transcript import TranscriptChange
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

    def pass_over(self, bubbles: Iterable[BubbleNow]) -> None:
        self._passed_over = frozenset(bubble.id for bubble in bubbles)

    def show(self, told: BubblesChanged | BubblesCorrected) -> None:
        match told:
            case BubblesCorrected():
                self._correct(told)
            case BubblesChanged(_, bubbles, gone):
                for bubble in bubbles:
                    if bubble.id not in self._passed_over:
                        self._phone.tell(_sent(bubble))
                for bubble_id in gone:
                    if bubble_id not in self._passed_over:
                        self._phone.tell(BubbleGone(bubble_id))

    def _correct(self, correction: BubblesCorrected) -> None:
        joined = [{gone.id, gone.into} for gone in correction.gone]
        self._passed_over -= {each for both in joined if not both <= self._passed_over for each in both}
        bubbles = tuple(_sent(bubble) for bubble in correction.bubbles if bubble.id not in self._passed_over)
        gone = tuple(gone.id for gone in correction.gone if gone.id not in self._passed_over)
        if bubbles or gone:
            self._phone.tell(Corrected(bubbles, gone))


class Phones:
    def __init__(
        self,
        order: SessionOrder,
        may_hear: frozenset[str],
        clock: Clock,
        *,
        bubbles_shown_to: Callable[[Callable[[BubblesChanged | BubblesCorrected], None]], Bubbles],
        asked: Callable[[NameVoice | EndSession], None],
    ) -> None:
        self._order = order
        self._may_hear = may_hear
        self._clock = clock
        self._asked = asked
        self._bubbles = bubbles_shown_to(self._show)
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

    @property
    def source_languages(self) -> frozenset[str]:
        return self._read_now() & self._may_hear

    def follow(self, change: TranscriptChange) -> None:
        self._follow_languages()
        for each in change.names:
            self._names[each.voice] = each.name
            self._tell_everyone(VoiceNamed(each.voice, each.name))
        self._bubbles.follow(change)

    async def caught_up(self) -> None:
        await self._bubbles.translated_everything()
        await self.told_all()

    def credits_are(self, *, low: bool) -> None:
        if low != self._credits_low:
            self._credits_low = low
            for phone, here in self._here.items():
                if here.hosts:
                    phone.tell(HostsCredits(low))

    def say_ended(self) -> None:
        self._ended = True
        self._bubbles.show_as_ended()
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
            for bubble in self._bubbles.shown_in(language):
                phone.tell(_sent(bubble))
        elif before != language:
            here.pass_over(self._bubbles.shown_in(language))
        self._tell_languages(phone, "joined" if before is None else "changed", language)

    def _follow_languages(self) -> None:
        self._bubbles.languages_are(self.source_languages, read=self._read_now(), kept=frozenset(self._read_on_until))

    def _read_now(self) -> frozenset[str]:
        if self._ended:
            return frozenset()
        now = self._clock.now()
        just_left = {language for language, until in self._read_on_until.items() if now < until}
        return self._read_here() | just_left

    def _read_here(self) -> frozenset[str]:
        return frozenset(here.reads_in for here in self._here.values() if here.reads_in is not None)

    def _show(self, told: BubblesChanged | BubblesCorrected) -> None:
        for here in self._here.values():
            if here.reads_in == told.language:
                here.show(told)

    def _tell_languages(self, changed: Phone, change: SessionChange, language: str | None) -> None:
        spoken = self._read_here() & self._may_hear
        in_order = tuple(code for code in READABLE if code in spoken)
        for phone in self._here:
            phone.tell(SessionLanguages(in_order, len(self._here), change, language, phone is changed))

    def _tell_everyone(self, message: ToPhone) -> None:
        for phone in self._here:
            phone.tell(message)


def _sent(bubble: BubbleNow) -> Bubble:
    return Bubble(
        bubble.id, bubble.voice, bubble.final, bubble.partial, bubble.heard, bubble.speaking, bubble.not_translated
    )
