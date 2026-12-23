"""What the Transcript gives out: its Live and Saved lines, and what changed of them and of their Voices."""

from dataclasses import dataclass

from voicewell.session.group_voices import EnrolledVoice


@dataclass(frozen=True)
class Word:
    """One word of a Saved line, its `text` as heard, with when it was said, from `start` to `end`, and when it became
    `final`, all on the session's clock, the audio's own, in seconds from the session's start; and the name of the Phone
    it was taken from: the one surest of it."""

    text: str
    start: float
    end: float
    final: float
    phone: str


@dataclass(frozen=True)
class SavedLine:
    """One stretch of one person's speech: its words in the order said, which never change once saved; its Voice,
    numbered from 1 in the order voices first had a word kept, changed only when its voice is merged into another; and
    `live_line`, the Live line it replaces, whose final words are its words."""

    voice: int
    words: tuple[Word, ...]
    live_line: int


@dataclass(frozen=True)
class LiveLineHeard:
    """One Live line as it is now. `id` counts from 0 in the order Live lines open; its `final` words are its Saved
    line's, and its `provisional` ones may still change. It runs from `said_at`, its first word or first talking heard,
    to `ends_at`, on the session's clock. With no words, someone is heard talking whose words aren't heard yet. `voice`
    is its Voice's number, or None while it has none: never shown, but Bubbles follow one person by it."""

    id: int
    final: tuple[Word, ...]
    provisional: tuple[str, ...]
    said_at: float
    voice: int | None
    ends_at: float


@dataclass(frozen=True)
class VoicesMerged:
    """Every Saved line saved before credited to the Voice numbered `was` is credited to the one numbered `voice` from
    now on, the two merged, `was` shown no more. Their words and edges are unchanged."""

    was: int
    voice: int


@dataclass(frozen=True)
class LinesMoved:
    """The Saved lines saved before of `lines`, by their Live lines' ids, credited to the Voice numbered `was`, are
    credited to the one numbered `voice` from now on, as a Local speaker moved with them. Their words and edges are
    unchanged."""

    was: int
    voice: int
    lines: frozenset[int]


type VoiceChange = VoicesMerged | LinesMoved


@dataclass(frozen=True)
class VoiceName:
    """The Voice numbered `voice` has the Voice name `name` from now on."""

    voice: int
    name: str


@dataclass(frozen=True)
class TranscriptChange:
    """What the Transcript changed at one beat, when a Phone was heard to the end, or when a voice was named. Each Saved
    line is saved once, replacing its Live line, and never changes after but for its voice. `live` holds each Live line
    that opened or changed, by id; `ended`, each that ended with no Saved line. `enrolled` holds each of the Group's
    Enrolled voices to keep that is new or changed; `forgotten`, the id of each to forget."""

    saved: tuple[SavedLine, ...]
    live: tuple[LiveLineHeard, ...]
    ended: tuple[int, ...]
    voices_changed: tuple[VoiceChange, ...]
    names: tuple[VoiceName, ...]
    enrolled: tuple[EnrolledVoice, ...]
    forgotten: tuple[str, ...]
