"""The lines of a session: each voice's words gathered into its Live lines, and cut into Saved ones."""

import dataclasses
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from voicewell.session.config import WordsAndLines
from voicewell.session.hearing import HeardBeat
from voicewell.session.transcript.changes import Line, SpeechMoved, Word
from voicewell.session.transcript.events import Cut, CutShort, LineHeard, LineSaved, Paused, TooLong
from voicewell.session.transcript.who_said_it import Merged, Moved, WhoSaidIt
from voicewell.session.transcript.words import FinalWord, Picked
from voicewell.session.watcher import Watcher


class Lines:
    """A session's lines, and what changed of them since last given. A Saved line is one voice's final words, cut at a
    pause, the longest line length or another voice on its Phone."""

    def __init__(self, entries: WordsAndLines, who: WhoSaidIt, watcher: Watcher) -> None:
        self._entries = entries
        self._who = who
        self._watcher = watcher
        self._ended_phones: set[str] = set()
        # By voice, its line with final words, and its Live line with none yet. A voice has both while the words that
        # may still change would cut its line.
        self._open: dict[int, _Live] = {}
        self._pending: dict[int, _Live] = {}
        self._opened = 0
        # Each Live line as last given, and each Saved line in the voice it has now, by id.
        self._given: dict[int, Line] = {}
        self._kept: dict[int, Line] = {}
        # What changed since last given: the ids of the lines saved, those of the Live lines that lost every word, and the
        # moves of those saved before.
        self._saved: list[int] = []
        self._ended: list[int] = []
        self._moved: list[SpeechMoved] = []
        # For whoever watches, each line heard at this beat, by id, with its words made final and those provisional.
        self._heard: dict[int, tuple[_Live, list[Word], list[Word]]] = {}

    def take(self, heard_beat: HeardBeat, picked: Picked) -> None:
        """Takes the words `picked` at `heard_beat`, saving each line that ends there."""
        beat = heard_beat.beat
        self._add_final(picked.final)
        # A Phone heard to the end gave its last words while another was still to hear them.
        self._save_ended_phones()
        pause = self._entries.line_pause_seconds
        for voice in list(self._open):
            if beat.heard_to - self._open[voice].words[-1].end >= pause:
                self._save(voice, Paused(beat.heard_to - self._open[voice].words[-1].end, pause))
        self._show_provisional(heard_beat, picked.provisional)
        self._tell_heard()

    def heard_to_the_end(self, phone: str, picked: Picked) -> None:
        """Takes the last words `picked` as `phone` was heard to the end, saves the lines whose last word came from a
        Phone ended, and ends its Live lines with no word final."""
        self._ended_phones.add(phone)
        self._add_final(picked.final)
        self._tell_heard()
        for voice in [voice for voice, pending in self._pending.items() if pending.phone == phone]:
            self._ended.append(self._pending.pop(voice).id)
        self._save_ended_phones()

    def follow(self, change: Merged | Moved) -> None:
        """Has the lines go on as the voice's they are now, saving an open one that can't."""
        match change:
            case Merged(merged, into, was, now):
                if merged in self._open and into in self._open:
                    self._save(merged, CutShort("its voice merging into another that was talking"))
                elif merged in self._open:
                    self._open[into] = self._open.pop(merged)
                self._hand_on_pending(merged, into)
                if was is not None and now is not None:
                    self._moved = [
                        dataclasses.replace(earlier, voice=now) if earlier.voice == was else earlier
                        for earlier in self._moved
                    ]
                    self._move([line for line in self._kept.values() if line.voice == was], was, now, merged=True)
            case Moved(was, into):
                pending = self._pending.get(was)
                if pending is not None and change.took(pending.phone, pending.said_at, pending.said_at):
                    self._hand_on_pending(was, into)
                if (number := self._who.number_of(was)) is None:
                    return
                if was in self._open and _took_most(change, self._open[was].words):
                    self._save(was, CutShort("its Local speaker moving"))
                moved = [
                    line for line in self._kept.values() if line.voice == number and _took_most(change, line.words)
                ]
                if moved:
                    self._move(moved, number, self._who.number(into), merged=False)

    def changed(self) -> tuple[tuple[SpeechMoved, ...], tuple[Line, ...]]:
        """The moves of lines given before, and each line that changed, since last given, as TranscriptChange has them."""
        saved = sorted((self._kept[line] for line in self._saved), key=lambda line: line.said_at)
        given = self._given
        self._given = {
            line.id: line.as_given(self._who.number_of(voice))
            for lines in (self._open, self._pending)
            for voice, line in lines.items()
        }
        live = [line for _, line in sorted(self._given.items()) if given.get(line.id) != line]
        ended = [dataclasses.replace(given[line], voice=None, provisional=()) for line in self._ended]
        moved = tuple(self._moved)
        self._saved, self._ended, self._moved = [], [], []
        return moved, (*saved, *live, *ended)

    def _add_final(self, final: Sequence[FinalWord]) -> None:
        """Adds each word `final` now to its voice's line, in the order said, saving each line it cuts."""
        for word, voice in sorted(final, key=lambda word: word.start):
            for other in self._last_heard_on({word.phone}):
                if other != voice:
                    self._save(other, CutShort("another voice on its Phone"))
            if voice in self._open and (why := self._cut_before(self._open[voice], word)) is not None:
                self._save(voice, why)
            if voice not in self._open:
                self._who.number(voice)
                self._open[voice] = _Live(self._id_of(voice), word.start, word.phone)
                self._pending.pop(voice, None)
            line = self._open[voice]
            line.words.append(word)
            line.phone = word.phone
            self._heard_of(line)[0].append(word)

    def _cut_before(self, line: "_Live", word: Word) -> Cut | None:
        """Why `line` ends before its voice's next word, `word`, or None if it goes on."""
        least, longest = self._entries.line_pause_seconds, self._entries.longest_line_seconds
        if (pause := word.start - line.words[-1].end) >= least:
            return Paused(pause, least)
        if (length := word.end - line.words[0].start) > longest:
            return TooLong(length, longest)
        return CutShort("a word picked later but said before its last") if word.start < line.words[-1].start else None

    def _show_provisional(self, heard_beat: HeardBeat, provisional: Mapping[int, Sequence[Word]]) -> None:
        """Shows on each Live line its words that may still change, opens one with none for anyone heard talking without
        words, and ends each with no word final of whom nothing was heard."""
        beat = heard_beat.beat
        phones = [heard.phone for heard in heard_beat.heard]
        # When each voice heard talking past a Phone's own stretch is heard from, and where.
        talking: dict[int, tuple[float, str]] = {}
        for phone in phones:
            for voice, since in self._who.talking(phone, beat.middle_to, beat.at):
                talking.setdefault(voice, (since, phone))
        for live in self._open.values():
            live.provisional = ()
        first = talking | {voice: (words[0].start, words[0].phone) for voice, words in provisional.items()}
        still_heard: set[int] = set()
        for voice in sorted({*provisional, *talking}, key=lambda voice: first[voice][0]):
            words = tuple(provisional.get(voice, ()))
            line = self._open.get(voice)
            if line is not None and not (words and self._cut_before(line, words[0])):
                line.provisional = words
                self._heard_of(line)[1].extend(words)
                continue
            pending = _Live(self._id_of(voice), *first[voice], provisional=words)
            self._pending[voice] = pending
            self._heard_of(pending)[1].extend(words)
            still_heard.add(voice)
        for voice, pending in list(self._pending.items()):
            # A Phone not heard at this beat may still hear its person talk, but its words are picked at every one.
            if voice not in still_heard and (pending.phone in phones or pending.provisional):
                self._ended.append(self._pending.pop(voice).id)

    def _hand_on_pending(self, voice: int, into: int) -> None:
        """Has `voice`'s Live line with no word final go on as `into`'s, unless that has a line of its own; then it
        ends."""
        if (pending := self._pending.pop(voice, None)) is None:
            return
        if into in self._pending or into in self._open:
            self._ended.append(pending.id)
        else:
            self._pending[into] = pending

    def _id_of(self, voice: int) -> int:
        """The id of `voice`'s Live line with no word final, or a new one's."""
        if voice in self._pending:
            return self._pending[voice].id
        self._opened += 1
        return self._opened - 1

    def _last_heard_on(self, phones: Collection[str]) -> list[int]:
        """Each voice with an open line whose last word came from one of `phones`."""
        return [voice for voice, line in self._open.items() if line.phone in phones]

    def _save_ended_phones(self) -> None:
        for voice in self._last_heard_on(self._ended_phones):
            self._save(voice, CutShort("its Recording ending"))

    def _save(self, voice: int, why: Cut) -> None:
        """Saves `voice`'s open line, ended by `why`."""
        line = self._open.pop(voice)
        line.provisional = ()
        said_at, ends_at = line.words[0].start, line.words[-1].end
        saved = Line(line.id, self._who.number(voice), tuple(line.words), (), said_at, ends_at, True)
        self._kept[line.id] = saved
        self._saved.append(line.id)
        self._watcher.saw(LineSaved(saved, why))

    def _move(self, lines: Sequence[Line], was: int, number: int, *, merged: bool) -> None:
        for line in lines:
            self._kept[line.id] = dataclasses.replace(line, voice=number)
        self._moved.append(SpeechMoved(was, number, tuple(line.id for line in lines), merged))

    def _heard_of(self, line: "_Live") -> tuple[list[Word], list[Word]]:
        _, final, provisional = self._heard.setdefault(line.id, (line, [], []))
        return final, provisional

    def _tell_heard(self) -> None:
        heard, self._heard = self._heard, {}
        if self._watcher.keeps:
            for line, final, provisional in heard.values():
                if final or provisional:
                    text = tuple(word.text for word in (*line.words, *line.provisional))
                    self._watcher.saw(LineHeard(line.id, tuple(final), tuple(provisional), text))


@dataclass
class _Live:
    """The Live line `id`, said from `said_at`: its `words` so far, in the order said, all final; and the `provisional`
    ones heard after them, which may still change. With neither, its person is only heard talking. `phone` is the one its
    last final word was taken from, or with none, the one it was heard on."""

    id: int
    said_at: float
    phone: str
    words: list[Word] = field(default_factory=list)
    provisional: tuple[Word, ...] = ()

    def as_given(self, number: int | None) -> Line:
        """The line as it is now, its voice numbered `number`."""
        words = self.provisional or self.words
        return Line(
            self.id,
            number,
            tuple(self.words),
            tuple(word.text for word in self.provisional),
            self.said_at,
            words[-1].end if words else self.said_at,
            False,
        )


def _took_most(moved: Moved, words: Sequence[Word]) -> bool:
    """Whether most of `words` went with the Local speaker that moved."""
    return 2 * sum(moved.took(word.phone, word.start, word.end) for word in words) > len(words)
