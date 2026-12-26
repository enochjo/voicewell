import dataclasses
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from voicewell.session.config import WordsAndLines
from voicewell.session.hearing import HeardBeat
from voicewell.session.transcript.changes import Line, SpeechMoved, Word
from voicewell.session.transcript.events import Cut, CutShort, LineHeard, LineSaved, Paused, TooLong, TranscriptEvent
from voicewell.session.transcript.who_said_it import Merged, Moved, WhoSaidIt
from voicewell.session.transcript.words import FinalWord, Picked
from voicewell.session.watcher import Watcher


@dataclass(frozen=True)
class LinesChanged:
    moved: tuple[SpeechMoved, ...]
    lines: tuple[Line, ...]


class Lines:
    def __init__(self, entries: WordsAndLines, who: WhoSaidIt, watcher: Watcher[TranscriptEvent]) -> None:
        self._entries = entries
        self._who = who
        self._watcher = watcher
        self._ended_phones: set[str] = set()
        self._open: dict[int, _Live] = {}
        self._pending: dict[int, _Live] = {}
        self._opened = 0
        self._given: dict[int, Line] = {}
        self._kept: dict[int, Line] = {}
        self._saved: list[int] = []
        self._ended: list[int] = []
        self._moved: list[SpeechMoved] = []
        self._heard: dict[int, _NewlyHeard] = {}

    def take(self, heard_beat: HeardBeat, picked: Picked) -> None:
        beat = heard_beat.beat
        self._add_final(picked.final)
        self._save_ended_phones()
        pause = self._entries.line_pause_seconds
        for voice in list(self._open):
            if beat.heard_to - self._open[voice].words[-1].end >= pause:
                self._save(voice, Paused(beat.heard_to - self._open[voice].words[-1].end, pause))
        self._show_partial(heard_beat, picked.partial)
        self._tell_heard()

    def heard_to_the_end(self, phone: str, picked: Picked) -> None:
        self._ended_phones.add(phone)
        self._add_final(picked.final)
        self._tell_heard()
        for voice in [voice for voice, pending in self._pending.items() if pending.phone == phone]:
            self._ended.append(self._pending.pop(voice).id)
        self._save_ended_phones()

    def follow(self, change: Merged | Moved) -> None:
        match change:
            case Merged():
                self._follow_merge(change)
            case Moved():
                self._follow_move(change)

    def _follow_merge(self, change: Merged) -> None:
        merged, into, was, now = change.merged, change.into, change.was, change.now
        if merged in self._open and into in self._open:
            self._save(merged, CutShort("its voice merging into another that was talking"))
        elif merged in self._open:
            self._open[into] = self._open.pop(merged)
        self._hand_on_pending(merged, into=into)
        if was is not None and now is not None:
            self._moved = [
                dataclasses.replace(earlier, voice=now) if earlier.voice == was else earlier for earlier in self._moved
            ]
            self._move([line for line in self._kept.values() if line.voice == was], was, number=now, merged=True)

    def _follow_move(self, change: Moved) -> None:
        was, into = change.was, change.into
        pending = self._pending.get(was)
        if pending is not None and change.took(pending.phone, pending.said_at, end=pending.said_at):
            self._hand_on_pending(was, into=into)
        if (number := self._who.number_of(was)) is None:
            return
        if was in self._open and _took_most(change, self._open[was].words):
            self._save(was, CutShort("its Local speaker moving"))
        moved = [line for line in self._kept.values() if line.voice == number and _took_most(change, line.words)]
        if moved:
            self._move(moved, number, number=self._who.number(into), merged=False)

    def changed(self) -> LinesChanged:
        saved = sorted((self._kept[line] for line in self._saved), key=lambda line: line.said_at)
        given = self._given
        self._given = {
            line.id: line.as_given(self._who.number_of(voice))
            for lines in (self._open, self._pending)
            for voice, line in lines.items()
        }
        live = [line for _, line in sorted(self._given.items()) if given.get(line.id) != line]
        ended = [dataclasses.replace(given[line], voice=None, partial=()) for line in self._ended]
        moved = tuple(self._moved)
        self._saved, self._ended, self._moved = [], [], []
        return LinesChanged(moved, (*saved, *live, *ended))

    def _add_final(self, final: Sequence[FinalWord]) -> None:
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
            line.add_final(word)
            self._heard_of(line).final.append(word)

    def _cut_before(self, line: "_Live", word: Word) -> Cut | None:
        least, longest = self._entries.line_pause_seconds, self._entries.longest_line_seconds
        if (pause := word.start - line.words[-1].end) >= least:
            return Paused(pause, least)
        if (length := word.end - line.words[0].start) > longest:
            return TooLong(length, longest)
        return CutShort("a word picked later but said before its last") if word.start < line.words[-1].start else None

    def _show_partial(self, heard_beat: HeardBeat, partial: Mapping[int, Sequence[Word]]) -> None:
        beat = heard_beat.beat
        phones = [heard.phone for heard in heard_beat.heard]
        talking: dict[int, tuple[float, str]] = {}
        for phone in phones:
            for voice, since in self._who.talking(phone, beat.middle_to, end=beat.at):
                talking.setdefault(voice, (since, phone))
        for live in self._open.values():
            live.show_partial(())
        first = talking | {voice: (words[0].start, words[0].phone) for voice, words in partial.items()}
        still_heard: set[int] = set()
        for voice in sorted({*partial, *talking}, key=lambda voice: first[voice][0]):
            words = tuple(partial.get(voice, ()))
            line = self._open.get(voice)
            if line is not None and not (words and self._cut_before(line, words[0])):
                line.show_partial(words)
                self._heard_of(line).partial.extend(words)
                continue
            pending = _Live(self._id_of(voice), *first[voice])
            pending.show_partial(words)
            self._pending[voice] = pending
            self._heard_of(pending).partial.extend(words)
            still_heard.add(voice)
        for voice, pending in list(self._pending.items()):
            if voice not in still_heard and (pending.phone in phones or pending.partial):
                self._ended.append(self._pending.pop(voice).id)

    def _hand_on_pending(self, voice: int, *, into: int) -> None:
        if (pending := self._pending.pop(voice, None)) is None:
            return
        if into in self._pending or into in self._open:
            self._ended.append(pending.id)
        else:
            self._pending[into] = pending

    def _id_of(self, voice: int) -> int:
        if voice in self._pending:
            return self._pending[voice].id
        self._opened += 1
        return self._opened - 1

    def _last_heard_on(self, phones: Collection[str]) -> list[int]:
        return [voice for voice, line in self._open.items() if line.phone in phones]

    def _save_ended_phones(self) -> None:
        for voice in self._last_heard_on(self._ended_phones):
            self._save(voice, CutShort("its Recording ending"))

    def _save(self, voice: int, why: Cut) -> None:
        line = self._open.pop(voice)
        line.show_partial(())
        said_at, ends_at = line.words[0].start, line.words[-1].end
        saved = Line(line.id, self._who.number(voice), tuple(line.words), (), said_at, ends_at, saved=True)
        self._kept[line.id] = saved
        self._saved.append(line.id)
        self._watcher.saw(LineSaved(saved, why))

    def _move(self, lines: Sequence[Line], was: int, *, number: int, merged: bool) -> None:
        for line in lines:
            self._kept[line.id] = dataclasses.replace(line, voice=number)
        self._moved.append(SpeechMoved(was, number, tuple(line.id for line in lines), merged))

    def _heard_of(self, line: "_Live") -> "_NewlyHeard":
        return self._heard.setdefault(line.id, _NewlyHeard(line))

    def _tell_heard(self) -> None:
        heard, self._heard = self._heard, {}
        if self._watcher.keeps:
            for each in heard.values():
                if each.final or each.partial:
                    text = tuple(word.text for word in (*each.line.words, *each.line.partial))
                    self._watcher.saw(LineHeard(each.line.id, tuple(each.final), tuple(each.partial), text))


class _Live:
    def __init__(self, line_id: int, said_at: float, phone: str) -> None:
        self.id = line_id
        self.said_at = said_at
        self.phone = phone
        self.partial: tuple[Word, ...] = ()
        self._words: list[Word] = []

    @property
    def words(self) -> Sequence[Word]:
        return self._words

    def add_final(self, word: Word) -> None:
        self._words.append(word)
        self.phone = word.phone

    def show_partial(self, words: tuple[Word, ...]) -> None:
        self.partial = words

    def as_given(self, number: int | None) -> Line:
        words = self.partial or self.words
        return Line(
            self.id,
            number,
            tuple(self.words),
            tuple(word.text for word in self.partial),
            self.said_at,
            words[-1].end if words else self.said_at,
            saved=False,
        )


class _NewlyHeard:
    def __init__(self, line: _Live) -> None:
        self.line = line
        self.final: list[Word] = []
        self.partial: list[Word] = []


def _took_most(moved: Moved, words: Sequence[Word]) -> bool:
    return 2 * sum(moved.took(word.phone, word.start, end=word.end) for word in words) > len(words)
