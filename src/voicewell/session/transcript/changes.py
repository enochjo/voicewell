"""What the Transcript gives out: its lines, and what changed of them and of their Voices."""

from dataclasses import dataclass

from voicewell.shared.desk_link import EnrolledVoice


@dataclass(frozen=True)
class Word:
    """One word heard, its `text` as heard, with when it was said, from `start` to `end`, and when it was picked, `final`, all
    in seconds on the session's clock; and the name of the Phone it was taken from: the one surest of it."""

    text: str
    start: float
    end: float
    final: float
    phone: str


@dataclass(frozen=True)
class Line:
    """One stretch of one person's speech, `id` counting from 0 in the order lines open: its final `words`, in the order said,
    then the `provisional` ones, which may still change until it is `saved`. With none, it shows nothing: its person is only
    heard talking, or every word was taken back. It runs from `said_at` to `ends_at`, on the session's clock."""

    id: int
    # Its Voice's number, from 1 in the order voices first had a word kept; None before, though Bubbles follow one person
    # by it. Of a Saved line, it alone may still change.
    voice: int | None
    words: tuple[Word, ...]
    provisional: tuple[str, ...]
    said_at: float
    ends_at: float
    saved: bool

    @property
    def texts(self) -> tuple[str, ...]:
        """Every word of it, the final ones first."""
        return (*(word.text for word in self.words), *self.provisional)


@dataclass(frozen=True)
class SpeechMoved:
    """Speech of the Voice numbered `was` is the one numbered `voice`'s from now on: the Saved lines `lines`, by id, any saved
    by the same change among them; and when the two are `merged`, all the rest of it too, as `was` is no more."""

    was: int
    voice: int
    lines: tuple[int, ...]
    merged: bool


@dataclass(frozen=True)
class VoiceName:
    """The Voice numbered `voice` has the Voice name `name` from now on."""

    voice: int
    name: str


@dataclass(frozen=True)
class TranscriptChange:
    """What the Transcript changed at once, as a beat was heard, a Phone was heard to the end or a voice was named. To be
    followed in the order of its fields."""

    names: tuple[VoiceName, ...]
    # Of the lines given before.
    moved: tuple[SpeechMoved, ...]
    # Each line that opened, changed or lost every word: those saved now first, in the order said, never to change again
    # but by a move; then the rest.
    lines: tuple[Line, ...]
    # How far the session has heard, in seconds on its clock: every Phone that keeps up was heard to there. Infinity with none
    # left to hear.
    heard_to: float
    # Up to where every word was final before this change, so a line said before it is of a Phone heard late.
    final_to: float
    # The Group's Enrolled voices to keep, new or changed, and the id of each to forget.
    keep: tuple[EnrolledVoice, ...]
    forget: tuple[str, ...]
