"""The Bubbles one Target language shows: which Bubble each Live line is in, when a Bubble ends, which become one, and
when the rest of one is translated."""

from collections.abc import Callable, Iterable

from voicewell.session.bubbles.asking import Asking
from voicewell.session.bubbles.bubble import Bubble, BubbleGone, BubbleNow, Speech, Untranslated
from voicewell.session.bubbles.identities import Identities
from voicewell.session.bubbles.ready_clauses import ready_clauses
from voicewell.session.bubbles.translator import MeetingLine, ToTranslate, Translation
from voicewell.session.config import TranslationSection


class BubblesIn:
    """The Bubbles of the Target language `language`, each change told to `show`. While it isn't read, it shows nothing
    and asks for no translation; it isn't at first. A Bubble shows as heard in its own language, and in every one if no
    Phone speaks its own; else translated clause by clause, each clause shown once finished and never changed, so a
    reader never reads an ending later wrong."""

    def __init__(
        self,
        language: str,
        entries: TranslationSection,
        identities: Identities,
        asking: Asking,
        show: Callable[[str, BubbleNow | BubbleGone], None],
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
        # Each Live line held back from its voice's open Bubble, being in another language, by id, with that Bubble.
        self._held: dict[int, tuple[Bubble, Speech]] = {}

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

    def heard(self, speech: Speech) -> None:
        """`speech` changed, and shows in its person's Bubble."""
        if self._heard_before is None or speech.line in self._heard_before:
            return
        bubble = next((bubble for bubble in self._bubbles.values() if speech.line in bubble.lines), None)
        if bubble is None:
            self._held.pop(speech.line, None)
            bubble = self._bubble_for(speech) if speech.words else None
            if bubble is None:
                return
        bubble.hear(speech)
        if bubble.lines:
            self._changed(bubble)
        else:
            del self._bubbles[bubble.id]
            self._tell(BubbleGone(bubble.id))

    def heard_to(self, moment: float) -> None:
        """Everything said up to `moment`, in seconds on the session's clock, was heard: each Bubble whose person has
        paused long enough by then ends."""
        for bubble in self._bubbles.values():
            # A line held back for it is its person still talking.
            held = [speech.ends_at for holder, speech in self._held.values() if holder is bubble]
            if bubble.open and moment - max([bubble.ends_at, *held]) >= self._entries.bubble_pause_seconds:
                self._end(bubble)

    def given(self, was: int, voice: int, lines: frozenset[int] | None) -> list[int]:
        """The speech of Voice `was` on `lines`, or all of it if None, is `voice`'s from now on, as is each Bubble mostly
        of it. Answers with each Bubble made one's id, every clause shown kept, or with none while it isn't read."""
        moved: set[int] = set()
        for bubble in self._bubbles.values():
            shown = bubble.voice
            if bubble.give(was, voice, lines):
                moved.add(bubble.id)
            if bubble.voice != shown:
                self._tell(self._now(bubble))
        made_one = self._made_one(voice, moved)
        return [] if self._heard_before is None else made_one

    def _bubble_for(self, speech: Speech) -> Bubble | None:
        """The Bubble `speech`, on a line in none, joins or begins, or None while it is held back."""
        # A Live line whose person isn't known yet begins its own Bubble.
        known = speech.voice is not None
        begun = [
            bubble for bubble in self._bubbles.values() if known and bubble.open and bubble.speaker == speech.voice
        ]
        if begun:
            last = begun[-1]
            if (
                speech.said_at - last.ends_at >= self._entries.bubble_pause_seconds
                or speech.said_at - last.said_at > self._entries.longest_bubble_seconds
            ):
                self._end(last)
            elif not self._identities.switches(last, speech.words):
                return last
            # In another language it may yet be a few dropped-in words, or turn out in the Bubble's: it is held back
            # until saved short, when it joins, or too long for that, when it begins its own.
            elif speech.ends_at - speech.said_at > self._entries.other_language_seconds:
                self._end(last)
            elif speech.saved:
                return last
            else:
                self._held[speech.line] = (last, speech)
                return None
        bubble = Bubble(self._identities.id_of(speech.line), speech.said_at)
        self._bubbles[bubble.id] = bubble
        return bubble

    def _end(self, bubble: Bubble) -> None:
        """`bubble` takes no more Live lines."""
        shown = self._now(bubble)
        bubble.open = False
        self._maybe_ask(bubble)
        if self._now(bubble) != shown:
            self._tell(self._now(bubble))

    def _made_one(self, voice: int, moved: set[int]) -> list[int]:
        """Each Bubble of `voice` within a Bubble pause and the longest Bubble of the one before becomes one with it,
        if either is one of `moved`, the ids just given to `voice`, and the other isn't. Answers with their ids."""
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
                or max(speech.said_at for speech in bubble.lines.values()) - kept.said_at
                > self._entries.longest_bubble_seconds
            ):
                kept, kinds = bubble, {bubble.id in moved}
                continue
            kept.join(bubble)
            made[kept.id] = kept
            del self._bubbles[bubble.id]
            self._tell(BubbleGone(bubble.id))
        for bubble in made.values():
            self._changed(bubble)
        return list(made)

    def _changed(self, bubble: Bubble) -> None:
        self._maybe_ask(bubble)
        self._tell(self._now(bubble))

    def _tell(self, bubble: BubbleNow | BubbleGone) -> None:
        if self._heard_before is not None:
            self._show(self._language, bubble)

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
            (other.said_at, MeetingLine(other.speaker, other.words, " ".join(self._now(other).translated)))
            for other in self._bubbles.values()
            if other is not bubble and other.said_at >= bubble.said_at - self._entries.meeting_seconds
        ]
        now = bubble.translated()
        showing = " ".join(now.translated)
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
