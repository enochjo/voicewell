"""The Transcript's lines as a session gives them on: each change as messages to its Phones, with every line and Voice
name so far for a Phone let in later; and as speech to its Bubbles."""

import dataclasses
from collections.abc import Iterable

from voicewell.session.bubbles import Speech
from voicewell.session.transcript import LiveLineHeard, SavedLine, TranscriptChange, VoicesMerged, Word
from voicewell.shared.phone_link import LineSaved, LiveLine, LiveLineEnded, VoiceChanged, VoiceNamed

# A message about the Transcript, the same to every Phone.
type LineMessage = LineSaved | LiveLine | LiveLineEnded | VoiceChanged | VoiceNamed


class Lines:
    """Every Saved line, Live line and Voice name of one session so far, by the changes it has followed."""

    def __init__(self) -> None:
        # In the order saved, each line's id for Phones its place here.
        self._saved: list[SavedLine] = []
        self._live: dict[int, LiveLineHeard] = {}
        self._names: dict[int, str] = {}

    @property
    def saved(self) -> tuple[SavedLine, ...]:
        """Every Saved line, in the order saved, in the voice it has now: each line's place is its id for Phones."""
        return tuple(self._saved)

    def so_far(self) -> list[LineMessage]:
        """What a Phone let in now is told, so it shows what those here before it do."""
        return [
            *(_saved_sent(number, line) for number, line in enumerate(self._saved)),
            *(_live_sent(line) for line in self._live.values()),
            *(VoiceNamed(voice, name) for voice, name in self._names.items()),
        ]

    def follow(self, change: TranscriptChange) -> tuple[list[LineMessage], tuple[int, ...]]:
        """Follows `change`, and answers with what every Phone here is told of it, in order, and the id of each Saved
        line it moved to another voice."""
        told: list[LineMessage] = []
        renamed: list[int] = []
        # Before the lines saved now are added, as the Transcript gives those in the voice they have now.
        for moved in change.voices_changed:
            numbers = tuple(
                number
                for number, line in enumerate(self._saved)
                if line.voice == moved.was and (isinstance(moved, VoicesMerged) or line.live_line in moved.lines)
            )
            for number in numbers:
                self._saved[number] = dataclasses.replace(self._saved[number], voice=moved.voice)
            if isinstance(moved, VoicesMerged):
                self._names.pop(moved.was, None)
            renamed += numbers
            told.append(VoiceChanged(moved.was, moved.voice, numbers))
        for named in change.names:
            self._names[named.voice] = named.name
            told.append(VoiceNamed(named.voice, named.name))
        for live in change.live:
            self._live[live.id] = live
            told.append(_live_sent(live))
        for ended in change.ended:
            del self._live[ended]
            told.append(LiveLineEnded(ended))
        for line in change.saved:
            self._live.pop(line.live_line, None)
            told.append(_saved_sent(len(self._saved), line))
            self._saved.append(line)
        return told, tuple(renamed)


def speech_of(change: TranscriptChange) -> list[Speech]:
    """The speech `change` changed, as Bubbles are handed it: a line saved now is said before any Live line."""
    return [
        *(
            Speech(
                line=line.live_line,
                voice=line.voice,
                said_at=line.words[0].start,
                words=_texts(line.words),
                final=len(line.words),
                saved=True,
                ends_at=line.words[-1].end,
                final_spans=_spans(line.words),
            )
            for line in change.saved
        ),
        *(
            Speech(
                line=live.id,
                voice=live.voice,
                said_at=live.said_at,
                words=(*_texts(live.final), *live.provisional),
                final=len(live.final),
                saved=False,
                ends_at=live.ends_at,
                final_spans=_spans(live.final),
            )
            for live in change.live
        ),
        *(Speech.ended(ended) for ended in change.ended),
    ]


def _saved_sent(number: int, line: SavedLine) -> LineSaved:
    return LineSaved(number, line.voice, _texts(line.words), line.words[0].start, line.live_line)


def _live_sent(live: LiveLineHeard) -> LiveLine:
    return LiveLine(live.id, _texts(live.final), live.provisional, live.said_at)


def _texts(words: Iterable[Word]) -> tuple[str, ...]:
    return tuple(word.text for word in words)


def _spans(words: Iterable[Word]) -> tuple[tuple[float, float], ...]:
    return tuple((word.start, word.end) for word in words)
