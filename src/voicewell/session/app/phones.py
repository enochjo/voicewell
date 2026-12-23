"""The Phones in one session: who each was let in as, which language each reads and speaks, and what each is sent."""

import secrets
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from voicewell.session.app.lines import LineMessage
from voicewell.session.bubbles import BubbleGone, BubbleNow
from voicewell.shared import languages
from voicewell.shared.clock import Clock
from voicewell.shared.phone_link import (
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    Bubble,
    BubbleEnded,
    Corrected,
    GuestsPhone,
    HostsCredits,
    HostsPhone,
    Phone,
    SessionChange,
    SessionEnded,
    SessionLanguages,
    VoicesNotRead,
)

# A Bubble's voice while it shows none, before its first Saved line.
_NO_VOICE = 0

# How long a session goes on with no Phone in it, while its Host pays: long enough to unlock a phone, find a signal or come
# back from waiting for the start. The owner's choice.
ENDS_LEFT_EMPTY = timedelta(minutes=5)

# How long a language is still translated into once a Phone reading it leaves, as the Host pays for it: the owner's choice.
READ_ON_FOR = timedelta(minutes=1)


@dataclass
class _Here:
    # A Phone in the session: whether it is the Host's, and the language it says it speaks, which it reads in, or None
    # until it chooses.
    hosts: bool
    reads_in: str | None = None
    # The Bubbles in that language that began before it changed to it, which it is never sent, so the Bubbles it already
    # shows stay as they were and only speech from its change on follows its language.
    passed_over: frozenset[int] = frozenset()


class Phones:
    """Every Phone let in that hasn't left. Each is told, as it is let in, the Group's name, and a Host's Phone whether
    the Group's voices were read, `voices_read`. The session may hear `speakable`."""

    def __init__(self, clock: Clock, group_name: str, voices_read: bool, speakable: frozenset[str]) -> None:
        self._clock = clock
        self._group_name = group_name
        self._voices_read = voices_read
        self._speakable = speakable
        # One invite for the whole session, so every Phone the Host shares it with gets in.
        self.invite = secrets.token_urlsafe(16)
        self._unused_host_passes: set[str] = set()
        self._here: dict[Phone, _Here] = {}
        # When the last Phone left, or the session was made: since when it is empty, while it is.
        self._emptied_at = clock.now()
        # Each language a Phone that left was reading, with when it stops being read on in for the last such Phone.
        self._read_on_until: dict[str, datetime] = {}
        self._credits_low = False
        self._session_ended = False

    def new_host_pass(self) -> str:
        """A Host pass, which lets in one Phone as the Host's."""
        host_pass = secrets.token_urlsafe(16)
        self._unused_host_passes.add(host_pass)
        return host_pass

    def let_in(self, arrival: Arrival, phone: Phone, so_far: Iterable[LineMessage]) -> bool:
        """Whether `phone` is let in: with an unused Host pass as the Host's, with the invite as a Guest's. It is told
        what it is, then `so_far`, and any end of the session; every Phone is told it joined."""
        match arrival:
            case ArrivalWithHostPass(host_pass) if host_pass in self._unused_host_passes:
                self._unused_host_passes.remove(host_pass)
                here = _Here(hosts=True)
                phone.tell(HostsPhone(self.invite, phone.audio_path, self._group_name))
                phone.tell(HostsCredits(self._credits_low))
                if not self._voices_read:
                    phone.tell(VoicesNotRead())
            case ArrivalWithInvite(invite) if invite == self.invite:
                here = _Here(hosts=False)
                phone.tell(GuestsPhone(phone.audio_path, self._group_name))
            case _:
                return False
        for message in so_far:
            phone.tell(message)
        self._here[phone] = here
        self._tell_languages(phone, "joined", None)
        if self._session_ended:
            phone.tell(SessionEnded())
        return True

    def left(self, phone: Phone) -> None:
        """`phone` left; every other is told, and the language it read is read on in for a while."""
        spoke = self._here.pop(phone).reads_in
        self._emptied_at = self._clock.now()
        if spoke is not None:
            self._read_on_until[spoke] = self._emptied_at + READ_ON_FOR
        self._tell_languages(phone, "left", spoke)

    async def left_empty(self) -> None:
        """Returns once no Phone has been here for ENDS_LEFT_EMPTY."""
        while True:
            now = self._clock.now()
            left = (now if self._here else self._emptied_at) + ENDS_LEFT_EMPTY - now
            if left <= timedelta(0):
                return
            await self._clock.sleep(left.total_seconds())

    def is_hosts(self, phone: Phone) -> bool:
        """Whether `phone` was let in as the Host's."""
        return self._here[phone].hosts

    @property
    def source_languages(self) -> frozenset[str]:
        """The languages Phones here speak, of those the session may hear."""
        return frozenset(here.reads_in for here in self._here.values() if here.reads_in in self._speakable)

    @property
    def read_in(self) -> frozenset[str]:
        """The languages Phones here read in, and those just gone, so one whose connection dropped misses nothing."""
        now = self._clock.now()
        here = {here.reads_in for here in self._here.values() if here.reads_in is not None}
        return frozenset(here | {language for language, until in self._read_on_until.items() if now < until})

    @property
    def once_read_in(self) -> frozenset[str]:
        """Every language a Phone that left was reading, whose Bubbles so far one coming back is sent."""
        return frozenset(self._read_on_until)

    def choose(self, phone: Phone, language: str) -> str | None:
        """`phone` reads in `language` from now on. Answers with the language it read in before, None for its first,
        for `begin_reading`, which must follow."""
        here = self._here[phone]
        before, here.reads_in = here.reads_in, language
        return before

    def begin_reading(self, phone: Phone, before: str | None, bubbles: Iterable[BubbleNow]) -> None:
        """Sends `phone`, which read in `before`, the `bubbles` so far in the language it chose if it is its first, else
        only those begun from now on; and tells every Phone."""
        here = self._here[phone]
        if before is None:
            for bubble in bubbles:
                phone.tell(bubble_sent(bubble))
        elif before != here.reads_in:
            here.passed_over = frozenset(bubble.id for bubble in bubbles)
        self._tell_languages(phone, "joined" if before is None else "changed", here.reads_in)

    def tell(self, messages: Iterable[LineMessage]) -> None:
        """Tells every Phone each of `messages`."""
        for message in messages:
            for phone in self._here:
                phone.tell(message)

    def tell_bubble(self, language: str, bubble: BubbleNow | BubbleGone) -> None:
        """Tells every Phone reading in `language` how `bubble` is there now."""
        for phone, here in self._here.items():
            if here.reads_in == language and bubble.id not in here.passed_over:
                phone.tell(bubble_sent(bubble))

    def tell_corrected(self, lines: tuple[int, ...], bubbles: Mapping[str, Iterable[int]]) -> None:
        """Tells every Phone which Saved lines, and which Bubbles in its language, each just sent again, a correction
        changed, so it marks them for a moment; nothing if none."""
        if lines or bubbles:
            for phone, here in self._here.items():
                made_one = () if here.reads_in is None else bubbles.get(here.reads_in, ())
                phone.tell(Corrected(lines, tuple(dict.fromkeys(made_one))))

    async def credits_are(self, *, low: bool) -> None:
        """Holds whether the Host's Credits are `low` from now on, telling every Host's Phone when that changes."""
        if low == self._credits_low:
            return
        self._credits_low = low
        for phone, here in self._here.items():
            if here.hosts:
                phone.tell(HostsCredits(low))
        await self.told_all()

    def tell_ended(self) -> None:
        """Tells every Phone, and each let in from now on, that the session has ended."""
        self._session_ended = True
        for phone in self._here:
            phone.tell(SessionEnded())

    async def told_all(self) -> None:
        """Returns once every Phone here has been sent all it was told."""
        for phone in list(self._here):
            await phone.told_all()

    def _tell_languages(self, changed: Phone, change: SessionChange, language: str | None) -> None:
        source = self.source_languages
        in_order = tuple(code for code in languages.readable() if code in source)
        for phone in self._here:
            phone.tell(SessionLanguages(in_order, len(self._here), change, language, phone is changed))


def bubble_sent(bubble: BubbleNow | BubbleGone) -> Bubble | BubbleEnded:
    """`bubble`'s change as a Phone is sent it."""
    match bubble:
        case BubbleNow(id, voice, translated, partial, heard, speaking, not_translated):
            return Bubble(
                id, _NO_VOICE if voice is None else voice, translated, partial, heard, speaking, not_translated
            )
        case BubbleGone(id):
            return BubbleEnded(id)
