"""The Bubbles one Target language shows: which Bubble each line is in, when a Bubble ends, which become one, and
when the rest of one is translated."""

import bisect
from collections.abc import Callable, Iterable, Mapping

from voicewell.session.bubbles.asking import Asking
from voicewell.session.bubbles.bubble import Bubble, BubbleGone, BubbleNow, BubblesChanged, Untranslated
from voicewell.session.bubbles.identities import Identities
from voicewell.session.bubbles.ready_clauses import ready_clauses
from voicewell.session.bubbles.translator import MeetingLine, ToTranslate, Translation
from voicewell.session.config import TranslationSection
from voicewell.session.transcript import Line, SpeechMoved


class BubblesIn:
    """The Bubbles of the Target language `language`, each change but a correction told to `show`. While it isn't read, it
    shows nothing and asks for no translation; it isn't at first. A Bubble shows as heard in its own language, and in every one if no
    Phone speaks its own; else translated clause by clause, each clause shown once finished and never changed, so a
    reader never reads an ending later wrong."""

    def __init__(
        self,
        language: str,
        entries: TranslationSection,
        identities: Identities,
        asking: Asking,
        show: Callable[[BubblesChanged], None],
    ) -> None:
        self._language = language
        self._entries = entries
        self._identities = identities
        self._asking = asking
        self._show = show
        # Every line heard before it was last read from, which it never shows; None while it isn't read.
        self._heard_before: frozenset[int] | None = None
        # Its Bubbles by id, in the order they began.
        self._bubbles: dict[int, Bubble] = {}
        # Each line held back from its voice's open Bubble, being in another language, by id, with that Bubble.
        self._held: dict[int, tuple[Bubble, Line]] = {}

    def read(self, lines_heard: Iterable[int]) -> None:
        """It is read from now on, if it wasn't already, showing only speech begun since: on none of `lines_heard`, every
        line heard so far."""
        if self._heard_before is None:
            self._heard_before = frozenset(lines_heard)

    def stop(self) -> None:
        """It is read no more for now: each Bubble stays as it shows, ended, its Partial words gone."""
        if self._heard_before is None:
            return
        self.keep_languages()
        self._heard_before = None
        self._held.clear()
        for bubble in self._bubbles.values():
            bubble.end_as_final()
        self._bubbles = {id: bubble for id, bubble in self._bubbles.items() if bubble.lines}

    def now(self) -> tuple[BubbleNow, ...]:
        """Every Bubble as it shows now, in the order they began."""
        return tuple(self._now(bubble) for bubble in self._bubbles.values())

    def keep_languages(self) -> None:
        """Every Bubble begun so far keeps the language it is in now, whatever is said in it later."""
        for bubble in self._bubbles.values():
            self._identities.keep_language(bubble, self._last_language(bubble))

    def heard(self, line: Line, *, late: bool) -> None:
        """`line` changed, and shows in its person's Bubble: one heard `late`, of a Phone that didn't keep up, in the one it was
        said beside, though that has ended."""
        if self._heard_before is None or line.id in self._heard_before:
            return
        bubble = next((bubble for bubble in self._bubbles.values() if line.id in bubble.lines), None)
        if bubble is None:
            self._held.pop(line.id, None)
            bubble = self._bubble_for(line, late=late) if line.texts else None
            if bubble is None:
                return
        bubble.hear(line)
        if bubble.lines:
            self._changed(bubble)
        else:
            del self._bubbles[bubble.id]
            self._show(BubblesChanged(self._language, (), (BubbleGone(bubble.id, None),), correction=False))

    def heard_to(self, moment: float) -> None:
        """Everything said up to `moment`, in seconds on the session's clock, was heard: each Bubble whose person has
        paused long enough by then ends."""
        for bubble in self._bubbles.values():
            # A line held back for it is its person still talking.
            held = [line.ends_at for holder, line in self._held.values() if holder is bubble]
            if bubble.open and moment - max([bubble.ends_at, *held]) >= self._entries.bubble_pause_seconds:
                self._end(bubble)

    def given(self, moved: SpeechMoved) -> Mapping[int, BubbleNow | BubbleGone]:
        """What was `moved` is the other Voice's from now on, as is each Bubble mostly of it, every clause shown kept. Answers
        with each Bubble that changed, by id, for a correction to show; none while it isn't read."""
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
        """The Bubble `line`, in none, joins or begins, or None while it is held back."""
        # A line whose person isn't known yet begins its own Bubble.
        known = line.voice is not None
        theirs = [bubble for bubble in self._bubbles.values() if known and bubble.speaker == line.voice]
        if late and (ended := self._part_of_ended(line, theirs)) is not None:
            return ended
        if begun := [bubble for bubble in theirs if bubble.open]:
            last = begun[-1]
            if (
                line.said_at - last.ends_at >= self._entries.bubble_pause_seconds
                or line.said_at - last.said_at > self._entries.longest_bubble_seconds
            ):
                self._end(last)
            elif not self._identities.switches(last, line.texts):
                return last
            # In another language it may yet be a few dropped-in words, or turn out in the Bubble's: it is held back
            # until saved short, when it joins, or too long for that, when it begins its own.
            elif line.ends_at - line.said_at > self._entries.other_language_seconds:
                self._end(last)
            elif line.saved:
                return last
            else:
                self._held[line.id] = (last, line)
                return None
        bubble = Bubble(self._identities.id_of(line.id), line.said_at)
        self._bubbles[bubble.id] = bubble
        return bubble

    def _part_of_ended(self, line: Line, theirs: list[Bubble]) -> Bubble | None:
        """The ended one of its voice's Bubbles, `theirs`, that `line` was said in or beside, or None. In a Bubble of its own, it
        would be a fragment far below."""
        in_order = sorted(theirs, key=lambda bubble: bubble.said_at)
        place = bisect.bisect_right(in_order, line.said_at, key=lambda bubble: bubble.said_at)
        for bubble in in_order[max(place - 1, 0) : place + 1]:
            apart = max(line.said_at - bubble.ends_at, bubble.said_at - line.ends_at)
            begins = [line.said_at, *(other.said_at for other in bubble.lines.values())]
            if (
                not bubble.open
                and apart < self._entries.bubble_pause_seconds
                and max(begins) - min(begins) <= self._entries.longest_bubble_seconds
                and not self._identities.switches(bubble, line.texts)
            ):
                return bubble
        return None

    def _end(self, bubble: Bubble) -> None:
        """`bubble` takes no more lines."""
        shown = self._now(bubble)
        bubble.open = False
        self._maybe_ask(bubble)
        if self._now(bubble) != shown:
            self._tell(bubble)

    def _make_one(self, voice: int, moved: set[int]) -> Mapping[int, BubbleNow | BubbleGone]:
        """Each Bubble of `voice` within a Bubble pause and the longest Bubble of the one before becomes one with it, if either
        is one of `moved`, the ids just given to `voice`, and the other isn't. Answers with each that changed, by id."""
        changed: dict[int, BubbleNow | BubbleGone] = {}
        made: dict[int, Bubble] = {}
        kept: Bubble | None = None
        # Whether each of those made one so far was moved.
        kinds: set[bool] = set()
        for bubble in sorted(
            (bubble for bubble in self._bubbles.values() if bubble.speaker == voice), key=lambda bubble: bubble.said_at
        ):
            kinds.add(bubble.id in moved)
            if (
                kept is None
                or len(kinds) == 1
                or bubble.said_at - kept.ends_at >= self._entries.bubble_pause_seconds
                or max(line.said_at for line in bubble.lines.values()) - kept.said_at
                > self._entries.longest_bubble_seconds
            ):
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

    def _changed(self, bubble: Bubble) -> None:
        self._maybe_ask(bubble)
        self._tell(bubble)

    def _tell(self, bubble: Bubble) -> None:
        now = self._now(bubble)
        if self._heard_before is not None:
            self._show(BubblesChanged(self._language, (now,), (), correction=False))

    def _now(self, bubble: Bubble) -> BubbleNow:
        source = self._source_language(bubble)
        if source is None or source == self._language:
            return bubble.as_heard(not_translated=source is None)
        return bubble.translated()

    def _source_language(self, bubble: Bubble) -> str | None:
        """The language `bubble` is in, None for one no Phone speaks."""
        return self._identities.language_of(bubble, self._last_language(bubble))

    def _last_language(self, bubble: Bubble) -> str | None:
        """The language its voice's last Bubble before `bubble` is in, None with none or no voice known."""
        before = [other for other in self._bubbles.values() if other.speaker == bubble.speaker and other is not bubble]
        if not before or bubble.speaker is None:
            return None
        return self._identities.last_language_of(max(before, key=lambda other: other.said_at))

    def _maybe_ask(self, bubble: Bubble) -> None:
        """Asks for a translation of the rest of `bubble`, if it shows translated and is ready to be asked about."""
        source = self._source_language(bubble)
        if self._heard_before is None or source is None or source == self._language:
            return
        asked = bubble.ask(self._entries.request_after_seconds)
        if asked is None:
            return
        meeting = [
            (other.said_at, MeetingLine(other.speaker, other.words, " ".join(self._now(other).final)))
            for other in self._bubbles.values()
            if other is not bubble and other.said_at >= bubble.said_at - self._entries.meeting_seconds
        ]
        now = bubble.translated()
        showing = " ".join(now.final)
        if now.clauses:
            meeting.append((bubble.said_at, MeetingLine(bubble.speaker, now.heard, showing)))
        meeting.sort(key=lambda said: said[0])
        # Its language is kept from now on, for every reader, as a translation of it never changes.
        self._identities.keep_language(bubble, self._last_language(bubble))
        request = ToTranslate(asked.said, source, self._language, tuple(line for _, line in meeting), asked.finished)
        self._asking.ask(request, showing, lambda translation: self._answered(bubble, asked, request, translation))

    def _answered(
        self, bubble: Bubble, asked: Untranslated, request: ToTranslate, translation: Translation | None
    ) -> None:
        clauses = () if translation is None else translation.clauses
        showed = bubble.answered(asked, ready_clauses(clauses, asked.said, self._entries, finished=asked.finished))
        # One emptied, or joined into another, shows nothing more.
        gone = self._bubbles.get(bubble.id) is not bubble
        if translation is not None and (gone or not showed):
            self._asking.unseen(request, translation)
        if not gone:
            self._changed(bubble)
