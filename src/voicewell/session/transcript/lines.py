"""The lines of a session: each voice's words gathered into its Live lines, and cut into Saved ones."""

import dataclasses
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from voicewell.session.config import WordsAndLines
from voicewell.session.hearing import HeardBeat, MissingAudio
from voicewell.session.transcript.changes import LinesMoved, LiveLineHeard, SavedLine, VoiceChange, VoicesMerged, Word
from voicewell.session.transcript.sayings import Sayings
from voicewell.session.transcript.who_said_it import Merged, Moved, WhoSaidIt
from voicewell.session.transcript.words import FinalWord, Picked


class Lines:
    """A session's Live and Saved lines, and what changed of them since last given. A Saved line is one voice's final
    words, cut at a pause, the longest line length, Missing audio or another voice on its Phone."""

    def __init__(self, entries: WordsAndLines, who: WhoSaidIt, say: Sayings) -> None:
        self._entries = entries
        self._who = who
        self._say = say
        self._ended_phones: set[str] = set()
        # By voice, its line with final words, and its Live line with none yet. A voice has both while the words that
        # may still change would cut its line.
        self._open: dict[int, _Line] = {}
        self._pending: dict[int, _Line] = {}
        self._live_opened = 0
        # Each Live line as last given, and each Saved line in the voice it has now, by the Live line's id.
        self._given: dict[int, LiveLineHeard] = {}
        self._kept: dict[int, SavedLine] = {}
        # What changed since last given: the ids of the lines saved, those of the Live lines that ended with none, and
        # the changes of voice.
        self._saved: list[int] = []
        self._ended: list[int] = []
        self._voices_changed: list[VoiceChange] = []

    def take(self, heard_beat: HeardBeat, picked: Picked) -> None:
        """Takes the words `picked` at `heard_beat`, saving each line that ends there."""
        beat = heard_beat.beat
        # A gap past the beat's middle stretch comes again at the next beat.
        self._add_final(picked.final, [gap for gap in heard_beat.missing if gap.start < beat.middle_to])
        # A Phone heard to the end gave its last words while another was still to hear them.
        self._save_ended_phones()
        pause = self._entries.line_pause_seconds
        for voice in self._last_heard_on({heard.phone for heard in heard_beat.heard}):
            if beat.heard_to - self._open[voice].words[-1].end >= pause:
                self._save(voice, f"a pause after its last word, at least the pause of {pause} s")
        self._show_provisional(heard_beat, picked.provisional)
        self._say_heard()

    def heard_to_the_end(self, phone: str, picked: Picked) -> None:
        """Takes the last words `picked` as `phone` was heard to the end, saves the lines whose last word came from a
        Phone ended, and ends its Live lines with no word final."""
        self._ended_phones.add(phone)
        self._add_final(picked.final, [])
        self._say_heard()
        for voice in [voice for voice, pending in self._pending.items() if pending.phone == phone]:
            self._ended.append(self._pending.pop(voice).id)
        self._save_ended_phones()

    def follow(self, change: Merged | Moved) -> None:
        """Has the lines go on as the voice's they are now, saving an open one that can't."""
        match change:
            case Merged(merged, into, was, now):
                if merged in self._open and into in self._open:
                    self._save(merged, "its voice was merged into another that was talking")
                elif merged in self._open:
                    self._open[into] = self._open.pop(merged)
                self._hand_on_pending(merged, into)
                if was is not None and now is not None:
                    self._credit([line.live_line for line in self._kept.values() if line.voice == was], now)
                    self._voices_changed = [
                        dataclasses.replace(earlier, voice=now) if earlier.voice == was else earlier
                        for earlier in self._voices_changed
                    ]
                    self._voices_changed.append(VoicesMerged(was, now))
            case Moved(was, into):
                pending = self._pending.get(was)
                if pending is not None and change.took(pending.phone, pending.said_at, pending.said_at):
                    self._hand_on_pending(was, into)
                if (number := self._who.number_of(was)) is None:
                    return
                if was in self._open and _took_most(change, self._open[was].words):
                    self._save(was, "its Local speaker moved")
                moved = [
                    line.live_line
                    for line in self._kept.values()
                    if line.voice == number and _took_most(change, line.words)
                ]
                if moved:
                    now = self._who.number(into)
                    self._credit(moved, now)
                    self._voices_changed.append(LinesMoved(number, now, frozenset(moved)))

    def changed(
        self,
    ) -> tuple[tuple[SavedLine, ...], tuple[LiveLineHeard, ...], tuple[int, ...], tuple[VoiceChange, ...]]:
        """What changed since last given: each line saved, in the order said; each Live line that opened or changed, by
        id; the id of each that ended with no Saved line; and each change of the Saved lines' voices."""
        saved = sorted((self._kept[line] for line in self._saved), key=lambda line: line.words[0].start)
        given = self._given
        self._given = {
            line.id: line.heard(self._who.number_of(voice))
            for lines in (self._open, self._pending)
            for voice, line in lines.items()
        }
        live = [line for _, line in sorted(self._given.items()) if given.get(line.id) != line]
        ended, voices_changed = tuple(self._ended), tuple(self._voices_changed)
        self._saved, self._ended, self._voices_changed = [], [], []
        return tuple(saved), tuple(live), ended, voices_changed

    def _add_final(self, final: Sequence[FinalWord], missing: Sequence[MissingAudio]) -> None:
        """Adds each word `final` now to its voice's line, in the order said, saving each line it or `missing` cuts."""
        in_order: list[FinalWord | MissingAudio] = [*final, *missing]
        for word_or_gap in sorted(in_order, key=lambda word_or_gap: word_or_gap.start):
            match word_or_gap:
                case MissingAudio(phone):
                    for voice in self._last_heard_on({phone}):
                        self._save(voice, "Missing audio")
                case FinalWord(word, voice):
                    for other in self._last_heard_on({word.phone}):
                        if other != voice:
                            self._save(other, "a change of speaker")
                    if voice in self._open and (why := self._cut_before(self._open[voice], word)) is not None:
                        self._save(voice, why)
                    if voice not in self._open:
                        self._who.number(voice)
                        self._open[voice] = _Line(self._live_line_of(voice), word.start, word.phone)
                        self._pending.pop(voice, None)
                    line = self._open[voice]
                    line.words.append(word)
                    line.phone = word.phone
                    self._say.line_fed(line.id, [word], final=True)

    def _cut_before(self, line: "_Line", word: Word) -> str | None:
        """Why `line` ends before its voice's next word, `word`, in plain words, or None if it goes on."""
        least, longest = self._entries.line_pause_seconds, self._entries.longest_line_seconds
        if (pause := word.start - line.words[-1].end) >= least:
            return f"a pause of {pause:.1f} s before the next word, at least the pause of {least} s"
        if (length := word.end - line.words[0].start) > longest:
            return f"the next word would make it {length:.1f} s long, past the longest line length {longest} s"
        return "a word picked later was said before its last" if word.start < line.words[-1].start else None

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
        for voice in self._last_heard_on(phones):
            self._open[voice].provisional = ()
        first = talking | {voice: (words[0].start, words[0].phone) for voice, words in provisional.items()}
        still_heard: set[int] = set()
        for voice in sorted({*provisional, *talking}, key=lambda voice: first[voice][0]):
            words = tuple(provisional.get(voice, ()))
            line = self._open.get(voice)
            if line is not None and not (words and self._cut_before(line, words[0])):
                line.provisional = words
                self._say.line_fed(line.id, words, final=False)
                continue
            pending = _Line(self._live_line_of(voice), *first[voice], provisional=words)
            self._pending[voice] = pending
            self._say.line_fed(pending.id, words, final=False)
            still_heard.add(voice)
        for voice, pending in list(self._pending.items()):
            if pending.phone in phones and voice not in still_heard:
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

    def _live_line_of(self, voice: int) -> int:
        """The id of `voice`'s Live line with no word final, or a new one's."""
        if voice in self._pending:
            return self._pending[voice].id
        self._live_opened += 1
        return self._live_opened - 1

    def _last_heard_on(self, phones: Collection[str]) -> list[int]:
        """Each voice with an open line whose last word came from one of `phones`."""
        return [voice for voice, line in self._open.items() if line.phone in phones]

    def _save_ended_phones(self) -> None:
        for voice in self._last_heard_on(self._ended_phones):
            self._save(voice, "the Recording's end")

    def _save(self, voice: int, why: str) -> None:
        """Saves `voice`'s open line; `why` says why, for the Trace."""
        line = self._open.pop(voice)
        self._kept[line.id] = SavedLine(self._who.number(voice), tuple(line.words), line.id)
        self._saved.append(line.id)
        self._say.line_saved(self._kept[line.id], why)

    def _credit(self, lines: Sequence[int], number: int) -> None:
        for line in lines:
            self._kept[line] = dataclasses.replace(self._kept[line], voice=number)

    def _say_heard(self) -> None:
        if self._say.keeps:
            self._say.lines_heard(
                {line: saved.words for line, saved in self._kept.items()}
                | {
                    line.id: (*line.words, *line.provisional)
                    for line in (*self._open.values(), *self._pending.values())
                }
            )


@dataclass
class _Line:
    """The Live line `id`, said from `said_at`: its `words` so far, in the order said, all final; and the `provisional`
    ones heard after them, which may still change. With neither, its person is only heard talking. `phone` is the one its
    last final word was taken from, or with none, the one it was heard on."""

    id: int
    said_at: float
    phone: str
    words: list[Word] = field(default_factory=list)
    provisional: tuple[Word, ...] = ()

    def heard(self, number: int | None) -> LiveLineHeard:
        """The line as it is now, its voice numbered `number`."""
        words = self.provisional or self.words
        return LiveLineHeard(
            self.id,
            tuple(self.words),
            tuple(word.text for word in self.provisional),
            self.said_at,
            number,
            words[-1].end if words else self.said_at,
        )


def _took_most(moved: Moved, words: Sequence[Word]) -> bool:
    """Whether most of `words` went with the Local speaker that moved."""
    return 2 * sum(moved.took(word.phone, word.start, word.end) for word in words) > len(words)
