"""Bubbles: what each reader in a Reading language other than the spoken one sees of the speech heard, translated as
it is heard (ADR 121). It is one of the eleven modules (ADR 102), behind the Session app, which alone talks to it: it
is handed each voice's unfinished speech as it changes and told which Reading languages are read, and answers with
each Bubble as it changes, in each of them. It owns every rule of when speech is translated and what a Bubble shows,
and holds nothing up while a translation is out. It translates through the translator's port, inside it."""

import asyncio
import itertools
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from voicewell.bubbles.translator import MeetingLine, ToTranslate, Translation, Translator
from voicewell.clock import Clock

__all__ = ["SENTENCE_ENDS", "TODAYS_BUBBLE_DIALS", "BubbleDials", "BubbleGone", "BubbleNow", "Bubbles", "Speech"]

# How long, in seconds on the session's clock, a translation may take before it is given up: translation's 2 s share
# of the reader's First shown (spec #470). It stays at that starting value, untuned (#480).
TIME_LIMIT_SECONDS = 2.0
# How many of the last translated words of a Bubble's unfinished sentence aren't shown, in every Reading language
# (ADR 121). The owner chose 2 from two translated Quick looks on commit 31be383 (#480): holding back 5 (Google's
# published count; bench/runs/2026-12-04-053308-ticket-480), readers first saw translated words typically 4.20-4.65 s
# after they were said, with Erasure on translated words 0.03 in Typical table; holding back 2
# (bench/runs/2026-12-04-070405-ticket-480), 3.64-4.04 s, with Erasure 0.07. No value tried met the 3 s limit, and
# the owner accepted showing words sooner at the cost of a little more taken back.
HELD_BACK_WORDS = 2
# How many words someone's Bubble holds, once it grows, for them to be speaking at length, which ends every other
# person's Bubble; fewer are short words in between, which leave it whole (ADR 121). A starting value, untuned: #480
# tuned only HELD_BACK_WORDS.
AT_LENGTH_WORDS = 4


@dataclass(frozen=True)
class BubbleDials:
    """The guessed values Bubbles are made by (spec #470), each today's unless given: a session runs on today's,
    TODAYS_BUBBLE_DIALS, and only a played table may be given others, to try them. `time_limit` is how long, in
    seconds on the session's clock, a translation may take before it is given up as no answer; `held_back` is how
    many of the last translated words of a Bubble's unfinished sentence aren't shown; `at_length` is how many words
    someone's Bubble holds, once it grows, for them to be speaking at length, ending every other person's Bubble."""

    time_limit: float = TIME_LIMIT_SECONDS
    held_back: int = HELD_BACK_WORDS
    at_length: int = AT_LENGTH_WORDS


# Today's values of every Bubble dial, the ones every session runs on.
TODAYS_BUBBLE_DIALS = BubbleDials()


# How far back the meeting sent with each translation reaches, in seconds on the session's clock (ADR 121).
_MEETING_SECONDS = 120.0
# What a sentence ends with, in the spoken words and in any translation of them; the Bench times a reader by it.
SENTENCE_ENDS = (".", "?", "!", "。", "？", "！")


@dataclass(frozen=True)
class Speech:
    """One stretch of one voice's speech, as heard now: the Live line it is heard on, `line`; the Temporary voice it
    is of, `voice`, by its number, or None while that is not known, an early guess unless `saved`; said from
    `said_at`, in seconds on the session's clock; its `words`, those that are final and then those that may still
    change, in the order said, none once they were all taken back, or the Live line ended with no word final; and how
    many of them, from the first, are `final`. Once `saved`, its words are its Saved line's, all final and never
    changing, credited to `voice`."""

    line: int
    voice: int | None
    said_at: float
    words: tuple[str, ...]
    final: int
    saved: bool

    @classmethod
    def ended(cls, line: int) -> "Speech":
        """The Live line `line` ended with no word final, so none of its words shows any more."""
        return cls(line, None, 0.0, (), 0, False)


@dataclass(frozen=True)
class BubbleNow:
    """One Bubble as it shows now in one Reading language: its `id`, which no other Bubble of the session has; the
    Temporary voice it is credited with, `voice`, by its number, or None until its first Saved line; its `translated`
    words; and after them its `spoken` words, as heard, which show in grey until their translation arrives. Each word
    is followed by one space but the last."""

    id: int
    voice: int | None
    translated: str
    spoken: str


@dataclass(frozen=True)
class BubbleGone:
    """The Bubble `id` shows no more, as every word it showed was taken back."""

    id: int


@dataclass
class _Bubble:
    # One Bubble in one Reading language, said from `said_at`: each Live line it shows, by its id, in the order said,
    # as last heard; whose speech it is, as last heard, and the voice its first Saved line was credited with; whether
    # it still takes its person's next Live line; the translation of its finished sentences, which no longer changes,
    # and how many words they were spoken in; the latest translation of the rest, `unfinished`, with the words after the finished ones it was asked for with,
    # `asked`, and whether they ended naturally; and the words after the finished ones it was last asked to
    # translate, and whether that translation is out.
    id: int
    said_at: float
    lines: dict[int, Speech] = field(default_factory=dict)
    speaker: int | None = None
    voice: int | None = None
    open: bool = True
    finished: str = ""
    finished_words: int = 0
    unfinished: str = ""
    asked: tuple[str, ...] = ()
    ended: bool = False
    requested: tuple[str, ...] = ()
    asking: bool = False

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(word for line in self.lines.values() for word in line.words)

    @property
    def final(self) -> int:
        # How many of its words, from the first, are final: up to the first Live line not final to its last word.
        final = 0
        for line in self.lines.values():
            final += line.final
            if line.final < len(line.words):
                break
        return final

    @property
    def done(self) -> bool:
        # Whether none of its speech can change any more: it takes no more Live lines, and each it shows is saved.
        return not self.open and all(line.saved for line in self.lines.values())

    def now(self, held_back: int) -> BubbleNow:
        # The unfinished sentence's last `held_back` translated words are held back, and with them their spoken words,
        # which were asked for, so they show in neither (ADR 121).
        translated = " ".join(filter(None, (self.finished, _held_back(self.unfinished, held_back))))
        return BubbleNow(self.id, self.voice, translated, " ".join(self.words[self.finished_words + len(self.asked) :]))

    def finish(self) -> None:
        # Each sentence of the translation asked for whose spoken words are still those heard, all final, and
        # complete, stops changing: by sentence where the translation has as many sentences as its speech, or whole
        # where all its speech is final and naturally ends, or where none of it can change any more, as every word
        # is saved and the Bubble takes no more speech.
        rest = self.words[self.finished_words :]
        if rest[: len(self.asked)] != self.asked:
            return
        final = self.final - self.finished_words
        spoken = _sentences(self.asked)
        translated = _sentences(tuple(self.unfinished.split()))
        if final >= len(self.asked) == len(rest) and (self.ended or not spoken[-1] or self.done):
            self.finished = " ".join(filter(None, (self.finished, self.unfinished)))
            self.finished_words += len(self.asked)
            self.asked, self.unfinished = (), ""
            return
        if len(spoken) != len(translated):
            return
        done, said = 0, 0
        while done < len(spoken) - 1 and (said := said + len(spoken[done])) <= final:
            done += 1
        done_words = sum(len(sentence) for sentence in spoken[:done])
        self.finished = " ".join(filter(None, (self.finished, *(" ".join(sentence) for sentence in translated[:done]))))
        self.finished_words += done_words
        self.asked = self.asked[done_words:]
        self.unfinished = " ".join(word for sentence in translated[done:] for word in sentence)


@dataclass
class _Reading:
    # The Bubbles of one Reading language: each, by its id, in the order they began, and by each Live line it shows.
    bubbles: dict[int, _Bubble] = field(default_factory=dict)
    by_line: dict[int, _Bubble] = field(default_factory=dict)


def _sentences(words: tuple[str, ...]) -> list[tuple[str, ...]]:
    """`words` cut into sentences, each but the last ending where a word ends a sentence; the last holds the words
    after the last such word, none when the words end a sentence."""
    sentences: list[tuple[str, ...]] = [()]
    for word in words:
        sentences[-1] += (word,)
        if word.endswith(SENTENCE_ENDS):
            sentences.append(())
    return sentences


def _held_back(unfinished: str, held_back: int) -> str:
    """`unfinished`, translated words, but its last `held_back`."""
    words = unfinished.split()
    return " ".join(words[: max(0, len(words) - held_back)])


class Bubbles:
    """The Bubbles of one session, made by `dials`, translated through `translator`, each translation waited for on
    `clock`, the session's clock, each change to one told to `show` with the Reading language it is in, at once when
    its speech or voice changes and again when its translation arrives. A Bubble's finished sentences, their spoken
    words final and complete, stop changing; its unfinished sentence shows its translation but the dials' held-back
    last words, and their spoken words aren't shown either (ADR 121).

    A Bubble shows one person's speech from their first word until the translator marks a natural end, or someone
    else speaks at length: their next Live line then begins a new one. Someone's short words in between are a Bubble
    of their own and leave the other whole. Live lines are never cut to fit a Bubble (ADR 121).

    Each Bubble is translated once for each Reading language read, however many read it, with one translation out at
    a time. One that answers for words that changed since it was asked is not shown, and the latest words are asked
    for at once; one that fails, or takes longer than the dials' time limit, is given up, its spoken words staying
    shown, and the next change asks again. Nothing waits for a translation but `translated_everything`."""

    def __init__(
        self,
        translator: Translator,
        clock: Clock,
        dials: BubbleDials,
        show: Callable[[str, BubbleNow | BubbleGone], None],
    ) -> None:
        self._translator = translator
        self._clock = clock
        self._dials = dials
        self._show = show
        # Each Reading language read, other than the spoken ones, with its Bubbles.
        self._languages: dict[str, _Reading] = {}
        self._ids = itertools.count()
        # Every translation asked for and not yet answered, and every one that failed, to fail whoever waits for them.
        self._out: set[asyncio.Task[None]] = set()

    def read_in(self, languages: frozenset[str]) -> None:
        """From now on, speech is translated into each of `languages`, every Reading language read other than the
        spoken ones, and into no other, starting from each one's next change."""
        # In one order every time, so the same session asks for the same translations in the same order.
        self._languages = {language: self._languages.get(language, _Reading()) for language in sorted(languages)}

    def heard(self, speech: Iterable[Speech]) -> None:
        """Each of `speech` changed, in the order said, and is shown in each Reading language read, in its person's
        Bubble, its words with no translation yet in grey, and, if the Bubble's words changed, its words since its last
        finished sentence asked to be translated again, with about the last 2 minutes of the meeting and the
        translation shown now; a Bubble left with no words shows no more."""
        for changed in speech:
            for language, reading in self._languages.items():
                self._heard_in(language, reading, changed)

    def joined(self, was: int, voice: int) -> None:
        """The Temporary voice numbered `was` is the one numbered `voice` from now on: each Bubble of it shows the
        other voice, its words and translation as they were, asking nothing more of the translator."""
        for language, reading in self._languages.items():
            for bubble in reading.bubbles.values():
                if bubble.speaker == was:
                    bubble.speaker = voice
                if bubble.voice == was:
                    bubble.voice = voice
                    self._show(language, bubble.now(self._dials.held_back))

    def shown_in(self, language: str) -> tuple[BubbleNow, ...]:
        """Every Bubble in `language` as it shows now, in the order they began."""
        return tuple(
            bubble.now(self._dials.held_back) for bubble in self._languages.get(language, _Reading()).bubbles.values()
        )

    def heard_everything(self) -> None:
        """No more speech will be heard: every Bubble takes no more, and each whose words are all saved shows its
        whole translation, its last words no longer held back, as none of them can change any more."""
        for language, reading in self._languages.items():
            for bubble in reading.bubbles.values():
                if bubble.open:
                    self._close(language, bubble)

    async def translated_everything(self) -> None:
        """Returns once every translation asked for so far, and every one asked for again as they answered, has
        answered or been given up, its Bubble shown."""
        while self._out:
            await asyncio.gather(*self._out)

    def _heard_in(self, language: str, reading: _Reading, changed: Speech) -> None:
        bubble = reading.by_line.get(changed.line)
        if bubble is None:
            if not changed.words:
                return
            # A Live line goes on its person's open Bubble; one whose person isn't known yet begins its own.
            bubble = next(
                (
                    other
                    for other in reversed(reading.bubbles.values())
                    if other.open and changed.voice is not None and other.speaker == changed.voice
                ),
                None,
            ) or _Bubble(next(self._ids), changed.said_at)
            reading.bubbles[bubble.id] = bubble
            reading.by_line[changed.line] = bubble
        before = bubble.words
        if changed.words:
            bubble.lines[changed.line] = changed
        else:
            del bubble.lines[changed.line], reading.by_line[changed.line]
        if changed.voice is not None:
            bubble.speaker = changed.voice
        if changed.saved and bubble.voice is None:
            bubble.voice = changed.voice
        if not bubble.lines:
            del reading.bubbles[bubble.id]
            self._show(language, BubbleGone(bubble.id))
            return
        words = bubble.words
        if len(words) > len(before) and len(words) >= self._dials.at_length:
            for other in reading.bubbles.values():
                if other.speaker != bubble.speaker and other.open:
                    self._close(language, other)
        bubble.finish()
        self._show(language, bubble.now(self._dials.held_back))
        # Words already asked for aren't asked for again, even when that translation failed (spec #470).
        unfinished = words[bubble.finished_words :]
        if unfinished and unfinished != bubble.requested and not bubble.asking:
            self._ask(language, bubble)

    def _close(self, language: str, bubble: _Bubble) -> None:
        # `bubble` takes no more Live lines; once its words are all saved, its translation of them shows whole.
        bubble.open = False
        shown = bubble.now(self._dials.held_back)
        bubble.finish()
        if bubble.now(self._dials.held_back) != shown:
            self._show(language, bubble.now(self._dials.held_back))

    def _ask(self, language: str, bubble: _Bubble) -> None:
        # Asks for a translation of `bubble`'s words since its finished sentences as they are now, keeping hold of
        # the request.
        words = bubble.words
        unfinished = words[bubble.finished_words :]
        bubble.asking, bubble.requested = True, unfinished
        meeting = [
            (
                other.said_at,
                MeetingLine(other.speaker, " ".join(other.words), other.now(self._dials.held_back).translated),
            )
            for other in self._languages[language].bubbles.values()
            if other is not bubble and other.said_at >= bubble.said_at - _MEETING_SECONDS
        ]
        if bubble.finished_words:
            meeting.append(
                (bubble.said_at, MeetingLine(bubble.speaker, " ".join(words[: bubble.finished_words]), bubble.finished))
            )
        meeting.sort(key=lambda said: said[0])
        asked = ToTranslate(
            " ".join(unfinished),
            language,
            tuple(line for _, line in meeting),
            _held_back(bubble.unfinished, self._dials.held_back),
        )
        translating = asyncio.create_task(self._translated(language, bubble, asked, unfinished, bubble.finished_words))
        self._out.add(translating)
        translating.add_done_callback(self._answered)

    async def _translated(
        self,
        language: str,
        bubble: _Bubble,
        asked: ToTranslate,
        words: tuple[str, ...],
        finished_words: int,
    ) -> None:
        translation = await self._answer(asked)
        bubble.asking = False
        # A Bubble that ended, or is no longer read, shows nothing.
        reading = self._languages.get(language)
        if reading is None or reading.bubbles.get(bubble.id) is not bubble:
            return
        # An answer for words since changed is never shown, nor one asked for before more of the Bubble's sentences
        # finished, as it translates some of them again; the latest unfinished words are asked for instead (spec #470).
        if bubble.finished_words != finished_words or bubble.words[finished_words:] != words:
            if len(bubble.words) > bubble.finished_words:
                self._ask(language, bubble)
        # With no answer, the spoken words stay shown until the next change asks again.
        elif translation is not None:
            bubble.unfinished, bubble.asked, bubble.ended = translation.text, words, translation.ended
            # Where its speech naturally ends, its person's next Live line begins a new Bubble.
            if translation.ended:
                bubble.open = False
            bubble.finish()
            self._show(language, bubble.now(self._dials.held_back))

    async def _answer(self, asked: ToTranslate) -> Translation | None:
        # The translator's answer to `asked`, or None once the time limit passes on the session's clock, so the
        # Bench's clock counts the translator's real time (#477). Awaited here, not in a task of its own, so an answer
        # is shown as soon as it arrives.
        try:
            async with asyncio.timeout(None) as limit:
                ending = asyncio.create_task(self._end_at_time_limit(limit))
                try:
                    return await self._translator.translate(asked)
                finally:
                    ending.cancel()
        except TimeoutError:
            return None

    async def _end_at_time_limit(self, limit: asyncio.Timeout) -> None:
        # Ends `limit` once the time limit has passed on the session's clock, which the loop's own clock doesn't keep.
        await self._clock.sleep(self._dials.time_limit)
        limit.reschedule(asyncio.get_running_loop().time())

    def _answered(self, translating: "asyncio.Task[None]") -> None:
        # One that failed is kept, so whoever waits for every translation fails with it.
        if not translating.cancelled() and translating.exception() is None:
            self._out.discard(translating)
