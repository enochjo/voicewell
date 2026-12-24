"""All that a Phone and a session say to each other, on the Phone's two connections, each opened under the Session address.
The first message on each lets the Phone in; any other first message closes it, and one not listed here is dropped after.
The Phone page's types and reader are generated from these."""

from array import array
from dataclasses import dataclass
from typing import Literal

from voicewell.shared.languages import READABLE
from voicewell.shared.wire import read_exactly

# Where a Phone opens its text connection, which it holds while it is in the session, and its audio connection, which it
# opens for each Recording and closes to end it. No key is ever in an address, as addresses are logged.
TEXT_PATH = "/phone"
AUDIO_PATH = "/phone/audio"

# The code a connection the session doesn't let in is closed with.
NOT_LET_IN = 4003

# Every rate a Phone may record at, in samples a second: the least and most any phone's mic records at, so a Phone
# stating another can't break its Recording's hearing.
RATES = range(8_000, 96_001)


# What a Phone says on its text connection.


@dataclass(frozen=True)
class Arrived:
    """A Phone's first message: the `key` it was given, the session's Host key or its Guests' key. Either works for as long as
    the session runs, so a Phone whose connection dropped arrives with it again."""

    key: str


@dataclass(frozen=True)
class LanguageChosen:
    """The Phone's reader chose `language`, by its code, as My language: from now on it reads in it, and the session hears it
    spoken if it may. Until its first choice a Phone is told no Bubbles and counts as speaking nothing."""

    language: str


@dataclass(frozen=True)
class NameVoice:
    """Someone at the Phone named the Voice numbered `voice`. Every Phone is then told so."""

    voice: int
    name: str


@dataclass(frozen=True)
class EndSession:
    """The Host confirmed that the session ends for everyone. From a Guest's Phone it does nothing."""


type FromPhoneLetIn = LanguageChosen | NameVoice | EndSession
type FromPhone = Arrived | FromPhoneLetIn


def read_arrival(text: str) -> Arrived | None:
    """A Phone's first message, said as `text` on its text connection, or None."""
    return read_exactly(text, Arrived)


def read_from_phone(text: str) -> FromPhoneLetIn | None:
    """What a Phone let in said as `text` on its text connection, or None. A language no Phone is offered is nothing said, as
    the session would pay to translate into it."""
    said = read_exactly(text, FromPhoneLetIn)
    return None if isinstance(said, LanguageChosen) and said.language not in READABLE else said


# What a Phone is told on its text connection.


@dataclass(frozen=True)
class LetIn:
    """The first message to a Phone let in, whose `audio_key` starts each of its Recordings."""

    audio_key: str


@dataclass(frozen=True)
class Bubble:
    """The Bubble `id` as it shows from now on, in the Phone's language; only the same speech in another has its `id`. Its
    words are `final`, then `partial`, which may still change, and `heard` those a translation is of. It has no `voice` until
    its first Saved line. More may come while `speaking`, and it is `not_translated` when no Phone speaks its language."""

    id: int
    voice: int | None
    final: tuple[str, ...]
    partial: tuple[str, ...]
    heard: tuple[str, ...]
    speaking: bool
    not_translated: bool


@dataclass(frozen=True)
class BubbleGone:
    """The Bubble `id` shows no more, as every word it showed was taken back."""

    id: int


@dataclass(frozen=True)
class Corrected:
    """Words were found to be another Voice's. Each Bubble that changed is in `bubbles` as it shows from now on, and those now
    part of another are `gone`, by id. For a moment the Phone marks what changed."""

    bubbles: tuple[Bubble, ...]
    gone: tuple[int, ...]


@dataclass(frozen=True)
class VoiceNamed:
    """The Voice numbered `voice` has the Voice name `name` from now on, in Bubbles shown already too."""

    voice: int
    name: str


# How a Phone changed the session's languages: "joined", let in or choosing its language for the first time; "left"; or
# "changed" its language.
type SessionChange = Literal["joined", "left", "changed"]


@dataclass(frozen=True)
class SessionLanguages:
    """The session's Source languages are `spoken`, in the order Phones offer them, and `here` Phones are in it, as one made
    the `change`. `language` is that Phone's, None until it chooses; `yours` says it is this Phone, which by its first
    choice has been told every Bubble so far."""

    spoken: tuple[str, ...]
    here: int
    change: SessionChange
    language: str | None
    yours: bool


@dataclass(frozen=True)
class VoicesNotRead:
    """Tells a Host's Phone that its Group's Enrolled voices couldn't be read, so no one will be recognised or remembered."""


@dataclass(frozen=True)
class HostsCredits:
    """Tells a Host's Phone, as it is let in and at each change, whether its Credits are `low`, so the session soon ends."""

    low: bool


@dataclass(frozen=True)
class SessionEnded:
    """The session has ended for everyone, and nothing more is told of it."""


type ToPhone = (
    LetIn
    | Bubble
    | BubbleGone
    | Corrected
    | VoiceNamed
    | SessionLanguages
    | VoicesNotRead
    | HostsCredits
    | SessionEnded
)


# What a Phone says on its audio connection, beside its sound, and is told there.


@dataclass(frozen=True)
class TappedToRecord:
    """The first message of a Recording, with the `audio_key` the Phone was told. The Phone records at `rate` samples a second,
    and its own clock read `at`, in seconds, at the first sample. A Phone makes one Recording at a time, so this ends its
    last. Only a Phone played by code gives it a `name`, one no other Recording has had."""

    audio_key: str
    rate: int
    at: float
    name: str | None


@dataclass(frozen=True)
class TimingCheckAnswered:
    """Answers the TimingCheck numbered `number`, at once, with what the Phone's own clock read then."""

    number: int
    at: float


type FromRecorder = TappedToRecord | TimingCheckAnswered


@dataclass(frozen=True)
class TimingCheck:
    """Asks a Phone what its own clock reads, to be answered at once with the same `number`."""

    number: int


type ToRecorder = TimingCheck


def read_tap(text: str) -> TappedToRecord | None:
    """A Recording's first message, said as `text`, or None. A tap at none of RATES is nothing said."""
    tapped = read_exactly(text, TappedToRecord)
    return tapped if tapped is not None and tapped.rate in RATES else None


def read_timing_answer(text: str) -> TimingCheckAnswered | None:
    """What a Phone said as `text` beside its sound, or None."""
    return read_exactly(text, TimingCheckAnswered)


# Sound goes as binary messages after TappedToRecord, in the order heard and with no gap: once a mic pauses, its
# Recording ends. Each sample is a signed 16-bit whole number, least byte first, as every machine here holds it.


def sound_sent(samples: array[int]) -> bytes:
    """`samples`, one stretch of a Recording, as a Phone sends it."""
    return samples.tobytes()


def sound_heard(sent: bytes) -> array[int]:
    """The stretch of a Recording a Phone `sent`. Raises ValueError when it is no whole number of samples."""
    return array("h", sent)
