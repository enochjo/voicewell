"""The Phones in one session: who is here, the language each reads, and what each is told. What the Transcript changes, it
shows them as the session's Bubbles, which only it knows of."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from voicewell.session.bubbles import BubbleNow, Bubbles, BubblesChanged
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import TranslationSection
from voicewell.session.phones.messages import (
    Arrived,
    Bubble,
    BubbleGone,
    Corrected,
    EndSession,
    FromPhone,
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
from voicewell.session.watcher import Watcher
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import SessionOrder
from voicewell.shared.languages import READABLE

__all__ = ["Phones"]

# How long a session goes on with no Phone in it, while its Host pays: long enough to unlock a phone, find a signal or come
# back from waiting for the start. The owner's choice.
ENDS_LEFT_EMPTY = timedelta(minutes=5)

# How long a language is still heard and translated into once a Phone reading it leaves, as the Host pays for it: the owner's
# choice.
READ_ON_FOR = timedelta(minutes=1)


class Phone(Protocol):
    """One Phone, as the session reaches it."""

    @property
    def audio_key(self) -> str:
        """What starts each Recording of this Phone alone, once it is let in."""
        ...

    def tell(self, message: ToPhone) -> None:
        """Sends `message` after everything told before, without waiting for it to arrive, so a slow Phone holds nothing up.
        Once the Phone has gone, nothing told it reaches it."""
        ...

    async def told_all(self) -> None:
        """Returns once everything told this Phone so far has been sent to it, or it has gone."""
        ...


@dataclass
class _Here:
    # Whether it is the Host's, and the language it reads in and so speaks, None until it chooses.
    hosts: bool
    reads_in: str | None = None
    # The Bubbles begun before it changed to that language, by id. It isn't sent them in it, so those it shows stay as they
    # were, and only speech from its change on follows its language.
    passed_over: frozenset[int] = frozenset()


class Phones:
    """Every Phone let in that hasn't left. `may_hear` are the languages the session may hear spoken, of which its Source
    languages are those its Phones speak. A Phone that names a voice has `name_voice` called, and the Host's, once its Host
    ends the session, `end_session`. How Bubbles are translated is by `translator` and the Config's `entries`."""

    def __init__(
        self,
        order: SessionOrder,
        may_hear: frozenset[str],
        translator: Translator,
        clock: Clock,
        entries: TranslationSection,
        name_voice: Callable[[int, str], None],
        end_session: Callable[[], None],
        watcher: Watcher,
    ) -> None:
        self._order = order
        self._may_hear = may_hear
        self._clock = clock
        self._name_voice = name_voice
        self._end_session = end_session
        self._bubbles = Bubbles(may_hear, translator, clock, entries, self._show, watcher)
        self._here: dict[Phone, _Here] = {}
        # Every Voice name so far, for a Phone let in later.
        self._names: dict[int, str] = {}
        # When the last Phone left, or the session was made: since when it is empty, while it is.
        self._emptied_at = clock.now()
        # Each language a Phone that left was reading, with when it stops being read on in for the last such Phone.
        self._read_on_until: dict[str, datetime] = {}
        # Set once Phones are let in, with whether the Group's voices were read.
        self._open = asyncio.Event()
        self._voices_read = True
        self._credits_low = False
        self._ended = False

    def open(self, *, voices_read: bool) -> None:
        """Lets Phones in from now on, those already waiting too, telling the Host's if its Group's voices weren't read."""
        self._voices_read = voices_read
        self._open.set()

    async def let_in(self, key: str, phone: Phone) -> bool:
        """Whether `phone`, arriving with `key`, is let in, once Phones are: as the Host's by the Host key, as a Guest's by the
        Guests'. It is told all it needs of the session so far but its Bubbles, and every Phone that it joined."""
        await self._open.wait()
        if key not in (self._order.host_key, self._order.guest_key):
            return False
        here = _Here(hosts=key == self._order.host_key)
        phone.tell(LetIn(phone.audio_key))
        if here.hosts:
            phone.tell(HostsCredits(self._credits_low))
            if not self._voices_read:
                phone.tell(VoicesNotRead())
        for voice, name in self._names.items():
            phone.tell(VoiceNamed(voice, name))
        self._here[phone] = here
        self._tell_languages(phone, "joined", None)
        if self._ended:
            phone.tell(SessionEnded())
        return True

    def heard_from(self, phone: Phone, message: FromPhone) -> None:
        """`phone`, one here, said `message`."""
        match message:
            case LanguageChosen(language):
                # Once the session has ended, nothing more is shown.
                if not self._ended:
                    self._chose(phone, language)
            case NameVoice(voice, name):
                self._name_voice(voice, name)
            case EndSession():
                # A Guest's Phone can't end the session for everyone, so its ask is dropped.
                if self._here[phone].hosts:
                    self._end_session()
            case Arrived():
                # It is here already.
                pass

    def left(self, phone: Phone) -> None:
        """`phone` left; every other is told, and the language it read is read on in for a while."""
        spoke = self._here.pop(phone).reads_in
        self._emptied_at = self._clock.now()
        if spoke is not None:
            self._read_on_until[spoke] = self._emptied_at + READ_ON_FOR
        self._tell_languages(phone, "left", spoke)
        self._follow_languages()

    async def left_empty(self) -> None:
        """Returns once no Phone has been here for ENDS_LEFT_EMPTY."""
        while True:
            now = self._clock.now()
            left = (now if self._here else self._emptied_at) + ENDS_LEFT_EMPTY - now
            if left <= timedelta(0):
                return
            await self._clock.sleep(left.total_seconds())

    @property
    def source_languages(self) -> frozenset[str]:
        """The languages the session may hear that Phones here speak, or one that just left did, as what was said before it
        left may still be being heard."""
        return self._read_now() & self._may_hear

    def follow(self, change: TranscriptChange) -> None:
        """Shows every Phone what the Transcript changed, in its language."""
        # A language read on in may have run out, and nothing more is translated into it.
        self._follow_languages()
        for each in change.names:
            self._names[each.voice] = each.name
            self._tell_everyone(VoiceNamed(each.voice, each.name))
        self._bubbles.follow(change)

    async def caught_up(self) -> None:
        """Returns once every translation asked for so far has answered or been given up, and every Phone here has been sent
        all it was told."""
        await self._bubbles.translated_everything()
        await self.told_all()

    def credits_are(self, *, low: bool) -> None:
        """Holds whether the Host's Credits are `low` from now on, telling every Host's Phone when that changes."""
        if low != self._credits_low:
            self._credits_low = low
            for phone, here in self._here.items():
                if here.hosts:
                    phone.tell(HostsCredits(low))

    def say_ended(self) -> None:
        """Tells every Phone, and each let in from now on, that the session has ended. Nothing more is translated."""
        self._ended = True
        self._follow_languages()
        self._tell_everyone(SessionEnded())

    async def told_all(self) -> None:
        """Returns once every Phone here has been sent all it was told."""
        for phone in list(self._here):
            await phone.told_all()

    def _chose(self, phone: Phone, language: str) -> None:
        """`phone` reads in `language` from now on: if that is its first, sent every Bubble so far in it; else shown only
        those begun from now on."""
        here = self._here[phone]
        before, here.reads_in = here.reads_in, language
        self._follow_languages()
        if before is None:
            for bubble in self._bubbles.shown_in(language):
                phone.tell(_sent(bubble))
        elif before != language:
            here.passed_over = frozenset(bubble.id for bubble in self._bubbles.shown_in(language))
        self._tell_languages(phone, "joined" if before is None else "changed", language)

    def _follow_languages(self) -> None:
        self._bubbles.languages_are(self.source_languages, self._read_now(), kept=frozenset(self._read_on_until))

    def _read_now(self) -> frozenset[str]:
        """The languages read now, one just left too, so a Phone whose connection dropped misses nothing; none once the
        session has ended."""
        if self._ended:
            return frozenset()
        now = self._clock.now()
        just_left = {language for language, until in self._read_on_until.items() if now < until}
        return self._read_here() | just_left

    def _read_here(self) -> frozenset[str]:
        return frozenset(here.reads_in for here in self._here.values() if here.reads_in is not None)

    def _show(self, changed: BubblesChanged) -> None:
        for phone, here in self._here.items():
            if here.reads_in != changed.language:
                continue
            if changed.correction:
                _correct(phone, here, changed)
                continue
            for bubble in changed.bubbles:
                if bubble.id not in here.passed_over:
                    phone.tell(_sent(bubble))
            for gone in changed.gone:
                if gone.id not in here.passed_over:
                    phone.tell(BubbleGone(gone.id))

    def _tell_languages(self, changed: Phone, change: SessionChange, language: str | None) -> None:
        spoken = self._read_here() & self._may_hear
        in_order = tuple(code for code in READABLE if code in spoken)
        for phone in self._here:
            phone.tell(SessionLanguages(in_order, len(self._here), change, language, phone is changed))

    def _tell_everyone(self, message: ToPhone) -> None:
        for phone in self._here:
            phone.tell(message)


def _correct(phone: Phone, here: _Here, correction: BubblesChanged) -> None:
    """Tells `phone`, which is `here`, what of `correction` it shows, if anything."""
    # One it was passed over that has become part of one it shows, or the other way round, is shown it from now on: words it
    # shows would vanish, or show twice.
    joined = [{gone.id, gone.into} for gone in correction.gone]
    here.passed_over -= {id for both in joined if not both <= here.passed_over for id in both if id is not None}
    bubbles = tuple(_sent(bubble) for bubble in correction.bubbles if bubble.id not in here.passed_over)
    gone = tuple(gone.id for gone in correction.gone if gone.id not in here.passed_over)
    if bubbles or gone:
        phone.tell(Corrected(bubbles, gone))


def _sent(bubble: BubbleNow) -> Bubble:
    """`bubble` as a Phone is sent it."""
    return Bubble(
        bubble.id, bubble.voice, bubble.final, bubble.partial, bubble.heard, bubble.speaking, bubble.not_translated
    )
