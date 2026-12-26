import bisect
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from voicewell.session.bubbles.asking import Asking
from voicewell.session.bubbles.bubble import Bubble, BubbleGone, BubbleNow, BubblesChanged, Untranslated
from voicewell.session.bubbles.identities import Identities
from voicewell.session.bubbles.ready_clauses import ready_clauses
from voicewell.session.bubbles.translator import MeetingLine, ToTranslate, Translation
from voicewell.session.bubbles.writing import Writing
from voicewell.session.config import TranslationSection
from voicewell.session.transcript import Line, SpeechMoved


@dataclass(frozen=True)
class SharedByLanguages:
    entries: TranslationSection
    identities: Identities
    asking: Asking
    writing: Writing


class BubblesIn:
    def __init__(self, language: str, shared: SharedByLanguages, show: Callable[[BubblesChanged], None]) -> None:
        self._language = language
        self._entries = shared.entries
        self._identities = shared.identities
        self._asking = shared.asking
        self._writing = shared.writing
        self._show = show
        self._heard_before: frozenset[int] | None = None
        self._bubbles: dict[int, Bubble] = {}
        self._held: dict[int, tuple[Bubble, Line]] = {}
        self._untold: dict[int, Bubble] = {}

    def read(self, lines_heard: Iterable[int]) -> None:
        if self._heard_before is None:
            self._heard_before = frozenset(lines_heard)

    def show_as_ended(self) -> None:
        ended = [(bubble, self._written(bubble, still_open=False)) for bubble in self._bubbles.values() if bubble.open]
        if changed := tuple(now for bubble, now in ended if now != self._now(bubble)):
            self._show(BubblesChanged(self._language, changed, ()))

    def stop(self) -> None:
        if self._heard_before is None:
            return
        self.keep_languages()
        self._heard_before = None
        self._held.clear()
        for bubble in self._bubbles.values():
            bubble.end_as_final()
        self._bubbles = {bubble.id: bubble for bubble in self._bubbles.values() if bubble.lines}

    def now(self) -> tuple[BubbleNow, ...]:
        return tuple(self._now(bubble) for bubble in self._bubbles.values())

    def keep_languages(self) -> None:
        for bubble in self._bubbles.values():
            self._identities.keep_language(bubble, self._last_language(bubble))

    def heard(self, line: Line, *, late: bool) -> None:
        if self._heard_before is None or line.id in self._heard_before:
            return
        bubble = next((bubble for bubble in self._bubbles.values() if line.id in bubble.lines), None)
        if bubble is None:
            self._held.pop(line.id, None)
            bubble = self._bubble_for(line, late=late) if line.texts else None
            if bubble is None:
                return
        bubble.hear(line)
        self._untold[bubble.id] = bubble
        if bubble.lines:
            self._maybe_ask(bubble)
        else:
            del self._bubbles[bubble.id]

    def heard_to(self, moment: float) -> None:
        for bubble in self._bubbles.values():
            held = [line.ends_at for holder, line in self._held.values() if holder is bubble]
            if bubble.open and moment - max([bubble.ends_at, *held]) >= self._entries.bubble_pause_seconds:
                self._end(bubble)
        untold, self._untold = self._untold, {}
        for bubble in untold.values():
            if bubble.lines:
                self._tell(bubble)
            else:
                self._show(BubblesChanged(self._language, (), (bubble.id,)))

    def given(self, moved: SpeechMoved) -> Mapping[int, BubbleNow | BubbleGone]:
        changed: dict[int, BubbleNow | BubbleGone] = {}
        given: set[int] = set()
        for bubble in self._bubbles.values():
            shown = bubble.voice
            if bubble.give(moved):
                given.add(bubble.id)
            if bubble.voice != shown:
                changed[bubble.id] = self._now(bubble)
        changed |= self._make_one(moved.voice, given)
        return {} if self._heard_before is None else changed

    def _bubble_for(self, line: Line, *, late: bool) -> Bubble | None:
        known = line.voice is not None
        theirs = [bubble for bubble in self._bubbles.values() if known and bubble.latest_voice == line.voice]
        if late and (ended := self._part_of_ended(line, theirs)) is not None:
            return ended
        goes_on_from: tuple[str, ...] = ()
        if begun := [bubble for bubble in theirs if bubble.open]:
            last = begun[-1]
            switches = self._identities.switches(last, line.texts)
            if line.said_at - last.ends_at >= self._entries.bubble_pause_seconds:
                self._end(last)
            elif line.said_at - last.said_at > self._entries.longest_bubble_seconds:
                self._end(last)
                goes_on_from = () if switches else last.words
            elif not switches:
                return last
            elif line.ends_at - line.said_at > self._entries.other_language_seconds:
                self._end(last)
            elif line.saved:
                return last
            else:
                self._held[line.id] = (last, line)
                return None
        bubble = Bubble(self._identities.id_of(line.id), line.said_at, goes_on_from)
        self._bubbles[bubble.id] = bubble
        return bubble

    def _part_of_ended(self, line: Line, theirs: Sequence[Bubble]) -> Bubble | None:
        in_order = sorted(theirs, key=lambda bubble: bubble.said_at)
        place = bisect.bisect_right(in_order, line.said_at, key=lambda bubble: bubble.said_at)
        near = in_order[max(place - 1, 0) : place + 1]
        return next((bubble for bubble in near if not bubble.open and self._has_room_for(line, bubble)), None)

    def _has_room_for(self, line: Line, bubble: Bubble) -> bool:
        apart = max(line.said_at - bubble.ends_at, bubble.said_at - line.ends_at)
        begins = [line.said_at, *(other.said_at for other in bubble.lines.values())]
        return (
            apart < self._entries.bubble_pause_seconds
            and max(begins) - min(begins) <= self._entries.longest_bubble_seconds
            and not self._identities.switches(bubble, line.texts)
        )

    def _end(self, bubble: Bubble) -> None:
        shown = self._now(bubble)
        bubble.open = False
        self._maybe_ask(bubble)
        if self._now(bubble) != shown:
            self._untold[bubble.id] = bubble

    def _make_one(self, voice: int, moved: AbstractSet[int]) -> Mapping[int, BubbleNow | BubbleGone]:
        changed: dict[int, BubbleNow | BubbleGone] = {}
        made: dict[int, Bubble] = {}
        kept: Bubble | None = None
        kinds: set[bool] = set()
        for bubble in sorted(
            (bubble for bubble in self._bubbles.values() if bubble.latest_voice == voice),
            key=lambda bubble: bubble.said_at,
        ):
            kinds.add(bubble.id in moved)
            if kept is None or len(kinds) == 1 or not self._goes_on_soon(kept, then=bubble):
                kept, kinds = bubble, {bubble.id in moved}
                continue
            kept.join(bubble)
            made[kept.id] = kept
            del self._bubbles[bubble.id]
            changed[bubble.id] = BubbleGone(bubble.id, kept.id)
        for bubble in made.values():
            self._maybe_ask(bubble)
            changed[bubble.id] = self._now(bubble)
        return changed

    def _goes_on_soon(self, bubble: Bubble, *, then: Bubble) -> bool:
        last_begins = max(line.said_at for line in then.lines.values())
        return (
            then.said_at - bubble.ends_at < self._entries.bubble_pause_seconds
            and last_begins - bubble.said_at <= self._entries.longest_bubble_seconds
        )

    def _tell(self, bubble: Bubble) -> None:
        now = self._now(bubble)
        if self._heard_before is not None:
            self._show(BubblesChanged(self._language, (now,), ()))

    def _now(self, bubble: Bubble) -> BubbleNow:
        return self._written(bubble, still_open=bubble.open)

    def _written(self, bubble: Bubble, *, still_open: bool) -> BubbleNow:
        source = self._source_language(bubble)
        words = self._writing.for_a_reader(
            bubble.words, goes_on_from=bubble.goes_on_from, language=source, still_open=still_open
        )
        return self._in_words(bubble, source, words)

    def _as_said(self, bubble: Bubble) -> BubbleNow:
        return self._in_words(bubble, self._source_language(bubble), bubble.words)

    def _in_words(self, bubble: Bubble, source: str | None, words: tuple[str, ...]) -> BubbleNow:
        if source is None or source == self._language:
            return bubble.as_heard(words, not_translated=source is None)
        return bubble.translated(words)

    def _source_language(self, bubble: Bubble) -> str | None:
        return self._identities.language_of(bubble, self._last_language(bubble))

    def _last_language(self, bubble: Bubble) -> str | None:
        before = [
            other
            for other in self._bubbles.values()
            if other.latest_voice == bubble.latest_voice and other is not bubble
        ]
        if not before or bubble.latest_voice is None:
            return None
        return self._identities.last_language_of(max(before, key=lambda other: other.said_at))

    def _maybe_ask(self, bubble: Bubble) -> None:
        source = self._source_language(bubble)
        if self._heard_before is None or source is None or source == self._language:
            return
        asked = bubble.ask(self._entries.request_after_seconds)
        if asked is None:
            return
        meeting = [
            (other.said_at, MeetingLine(other.latest_voice, other.words, " ".join(self._as_said(other).final)))
            for other in self._bubbles.values()
            if other is not bubble and other.said_at >= bubble.said_at - self._entries.meeting_seconds
        ]
        now = bubble.translated(bubble.words)
        showing = " ".join(now.final)
        if now.clauses:
            meeting.append((bubble.said_at, MeetingLine(bubble.latest_voice, now.heard, showing)))
        meeting.sort(key=lambda said: said[0])
        self._identities.keep_language(bubble, self._last_language(bubble))
        request = ToTranslate(asked.said, source, self._language, tuple(line for _, line in meeting), asked.finished)
        self._asking.ask(
            request, showing, lambda translation: self._answered(bubble, request, translation, asked=asked)
        )

    def _answered(
        self, bubble: Bubble, request: ToTranslate, translation: Translation | None, *, asked: Untranslated
    ) -> None:
        clauses = () if translation is None else translation.clauses
        showed = bubble.answered(asked, ready_clauses(clauses, asked.said, self._entries, finished=asked.finished))
        gone = self._bubbles.get(bubble.id) is not bubble
        if translation is not None and (gone or not showed):
            self._asking.unseen(request, translation)
        if not gone:
            self._maybe_ask(bubble)
            self._tell(bubble)
