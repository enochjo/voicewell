"""Bubbles: what every reader sees of the speech heard, as heard in a Spoken language, or translated as it is heard
into any other Reading language (ADRs 121 and 162). It is one of the eleven modules (ADR 102), behind the Session app,
which alone talks to it: it is handed each voice's unfinished speech as it changes and told which Reading languages
are read, and answers with each Bubble as it changes, in each of them. It owns every rule of when speech is
translated and what a Bubble shows, and holds nothing up while a translation is out. It translates through the
translator's port, inside it."""

import abc
import asyncio
import dataclasses
import itertools
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from voicewell.bubbles.translator import MeetingLine, ToTranslate, Translation, Translator
from voicewell.clock import Clock
from voicewell.intestines import Recorder, Saying

__all__ = [
    "SENTENCE_ENDS",
    "TODAYS_BUBBLE_DIALS",
    "BubbleDials",
    "BubbleGone",
    "BubbleNow",
    "Bubbles",
    "Speech",
    "reads_as_heard",
]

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
# How long, in seconds of speech, a Bubble's person pauses for their Bubble to end (ADR 162). A starting value,
# untuned (#678): about twice the 0.7 s pause a Saved line is cut at, so breaths and the gaps between sentences of one
# turn usually stay under it and a pause to think usually goes over it.
BUBBLE_PAUSE_SECONDS = 1.5
# The longest a Bubble runs, in seconds of speech from its first word to the start of its person's next Live line,
# before that Live line begins a new one (ADR 162). A starting value, untuned (#678): the longest Saved line length.
LONGEST_BUBBLE_SECONDS = 20.0


@dataclass(frozen=True)
class BubbleDials:
    """The guessed values Bubbles are made by (spec #470), each today's unless given: a session runs on today's,
    TODAYS_BUBBLE_DIALS, and only a played table may be given others, to try them. `time_limit` is how long, in
    seconds on the session's clock, a translation may take before it is given up as no answer; `held_back` is how
    many of the last translated words of a Bubble's unfinished sentence aren't shown; `pause` is how long, in seconds
    of speech, a Bubble's person pauses for it to end; `longest` is the longest, in seconds of speech from its first
    word, its person's next Live line may begin after for it to take that line."""

    time_limit: float = TIME_LIMIT_SECONDS
    held_back: int = HELD_BACK_WORDS
    pause: float = BUBBLE_PAUSE_SECONDS
    longest: float = LONGEST_BUBBLE_SECONDS


# Today's values of every Bubble dial, the ones every session runs on.
TODAYS_BUBBLE_DIALS = BubbleDials()


# How far back the meeting sent with each translation reaches, in seconds on the session's clock (ADR 121).
_MEETING_SECONDS = 120.0
# What a sentence ends with, in the spoken words and in any translation of them; the Bench times a reader by it.
SENTENCE_ENDS = (".", "?", "!", "。", "？", "！")


@dataclass(frozen=True, kw_only=True)
class Speech:
    """One stretch of one voice's speech, as heard now: the Live line it is heard on, `line`; the Temporary voice it
    is of, `voice`, by its number, or None while that is not known, an early guess unless `saved`; said from
    `said_at`, in seconds on the session's clock; its `words`, those that are final and then those that may still
    change, in the order said, none once they were all taken back, or the Live line ended with no word final; how
    many of them, from the first, are `final`; and when its last word ended, `ends_at`, in seconds on the session's
    clock, or its `said_at` with no words. Once `saved`, its words are its Saved line's, all final and never changing,
    credited to `voice`."""

    line: int
    voice: int | None
    said_at: float
    words: tuple[str, ...]
    final: int
    saved: bool
    ends_at: float

    @classmethod
    def ended(cls, line: int) -> "Speech":
        """The Live line `line` ended with no word final, so none of its words shows any more."""
        return cls(line=line, voice=None, said_at=0.0, words=(), final=0, saved=False, ends_at=0.0)


@dataclass(frozen=True)
class BubbleNow:
    """One Bubble as it shows now in one Reading language: its `id`, which no other Bubble of the session has; the
    Temporary voice it is credited with, `voice`, by its number, or None until its first Saved line; its `translated`
    words; and after them its `spoken` words, as heard, which show in grey until their translation arrives; and the
    words heard before those, `heard`, whose translation is asked for or shown, which show in small text beneath. In a
    Spoken language, its `translated` words are its final words as heard, its `spoken` words those that may still
    change, and nothing is `heard` beneath. Each word is followed by one space but the last."""

    id: int
    voice: int | None
    translated: str
    spoken: str
    heard: str


@dataclass(frozen=True)
class BubbleGone:
    """The Bubble `id` shows no more, as every word it showed was taken back."""

    id: int


@dataclass
class _Bubble:
    # One Bubble in one Reading language, said from `said_at`: each Live line it shows, by its id, in the order said,
    # as last heard; whose speech it is, as last heard, and the voice its first Saved line was credited with; whether
    # it still takes its person's next Live line; the translation of its finished sentences, which no longer changes,
    # and how many words they were spoken in; the latest translation of the rest, `unfinished`, with the words after
    # the finished ones it was asked for with, `asked`; and the words after the finished ones it was last asked to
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
    requested: tuple[str, ...] = ()
    asking: bool = False
    # The translation it showed before a correction moved speech in or out of it, shown in its place, with no grey
    # words, until it is translated again or its speech changes, so a reader loses only the words that change.
    shown_before: str | None = None

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(word for line in self.lines.values() for word in line.words)

    @property
    def ends_at(self) -> float:
        # When its last word ended, in seconds on the session's clock.
        return max(line.ends_at for line in self.lines.values())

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

    def as_heard(self) -> BubbleNow:
        # In a Spoken language: its final words, then those that may still change, nothing held back (ADR 162).
        words, final = self.words, self.final
        return BubbleNow(self.id, self.voice, " ".join(words[:final]), " ".join(words[final:]), "")

    def now(self, held_back: int) -> BubbleNow:
        # The unfinished sentence's last `held_back` translated words are held back, and with them their spoken words,
        # which were asked for, so they show in neither (ADR 121).
        words = self.words
        if self.shown_before is not None:
            return BubbleNow(self.id, self.voice, self.shown_before, "", " ".join(words))
        translated = " ".join(filter(None, (self.finished, _held_back(self.unfinished, held_back))))
        behind = self.finished_words + len(self.asked)
        return BubbleNow(self.id, self.voice, translated, " ".join(words[behind:]), " ".join(words[:behind]))

    def finish(self) -> None:
        # Each sentence of the translation asked for whose spoken words are still those heard, all final, and
        # complete, stops changing: by sentence where the translation has as many sentences as its speech, or whole
        # where all its speech is final and ends a sentence, or where none of it can change any more, as every word
        # is saved and the Bubble takes no more speech.
        rest = self.words[self.finished_words :]
        if rest[: len(self.asked)] != self.asked:
            return
        final = self.final - self.finished_words
        spoken = _sentences(self.asked)
        translated = _sentences(tuple(self.unfinished.split()))
        if final >= len(self.asked) == len(rest) and (not spoken[-1] or self.done):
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


class _Reading(abc.ABC):
    # The Bubbles one kind of reading shows, in each of the Reading languages that read it, `readers`, each change told
    # to `show`: each Bubble, by its id, in the order they began, and by each Live line it shows. How a Bubble shows,
    # and what follows when its speech changes or it ends, is each kind's own.

    def __init__(self, show: Callable[[str, BubbleNow | BubbleGone], None]) -> None:
        self.readers: tuple[str, ...] = ()
        self.bubbles: dict[int, _Bubble] = {}
        self.by_line: dict[int, _Bubble] = {}
        self._show = show

    def tell(self, bubble: BubbleNow | BubbleGone) -> None:
        for reader in self.readers:
            self._show(reader, bubble)

    @abc.abstractmethod
    def now(self, bubble: _Bubble) -> BubbleNow:
        """`bubble` as it shows now."""

    @abc.abstractmethod
    def heard(self, bubble: _Bubble) -> None:
        """`bubble`'s speech changed, and it still has words: it shows them."""

    @abc.abstractmethod
    def again(self, bubble: _Bubble) -> None:
        """A correction moved speech in or out of `bubble`, which still has words: it shows them."""

    @abc.abstractmethod
    def close(self, bubble: _Bubble) -> None:
        """`bubble` takes no more Live lines."""


class _AsHeard(_Reading):
    # The Bubbles every Spoken language read shows: its words as heard, final then in grey, asking nothing (ADR 162).

    def now(self, bubble: _Bubble) -> BubbleNow:
        return bubble.as_heard()

    def heard(self, bubble: _Bubble) -> None:
        self.tell(bubble.as_heard())

    def again(self, bubble: _Bubble) -> None:
        self.tell(bubble.as_heard())

    def close(self, bubble: _Bubble) -> None:
        # Nothing it shows changes as it ends.
        bubble.open = False


class _Translated(_Reading):
    # The Bubbles one Reading language other than the spoken ones shows, `language`, translated through `translator`
    # by `dials`, each translation waited for on `clock` and told to `recorder`, and kept in `out` while it is out.

    def __init__(
        self,
        language: str,
        translator: Translator,
        clock: Clock,
        dials: BubbleDials,
        show: Callable[[str, BubbleNow | BubbleGone], None],
        recorder: Recorder,
        out: set[asyncio.Task[None]],
    ) -> None:
        super().__init__(show)
        self.readers = (language,)
        self._language = language
        self._translator = translator
        self._clock = clock
        self._dials = dials
        self._recorder = recorder
        self._out = out

    def now(self, bubble: _Bubble) -> BubbleNow:
        return bubble.now(self._dials.held_back)

    def heard(self, bubble: _Bubble) -> None:
        words = bubble.words
        bubble.finish()
        self.tell(self.now(bubble))
        # Words already asked for aren't asked for again, even when that translation failed (spec #470).
        unfinished = words[bubble.finished_words :]
        if unfinished and unfinished != bubble.requested and not bubble.asking:
            self._ask(bubble)

    def again(self, bubble: _Bubble) -> None:
        # It is translated again whole, showing its translation as it was until then; a translation out for it is no
        # longer shown, as it no longer matches what was last asked.
        shown = self.now(bubble).translated
        bubble.finished, bubble.finished_words, bubble.unfinished, bubble.asked = "", 0, "", ()
        bubble.requested = ()
        bubble.finish()
        bubble.shown_before = shown or None
        self.tell(self.now(bubble))
        if not bubble.asking:
            self._ask(bubble)

    def close(self, bubble: _Bubble) -> None:
        # Once its words are all saved, its translation of them shows whole.
        bubble.open = False
        shown = self.now(bubble)
        bubble.finish()
        if self.now(bubble) != shown:
            self.tell(self.now(bubble))

    def _ask(self, bubble: _Bubble) -> None:
        # Asks for a translation of `bubble`'s words since its finished sentences as they are now, keeping hold of
        # the request.
        words = bubble.words
        unfinished = words[bubble.finished_words :]
        bubble.asking, bubble.requested = True, unfinished
        meeting = [
            (
                other.said_at,
                MeetingLine(other.speaker, " ".join(other.words), self.now(other).translated),
            )
            for other in self.bubbles.values()
            if other is not bubble and other.said_at >= bubble.said_at - _MEETING_SECONDS
        ]
        if bubble.finished_words:
            meeting.append(
                (bubble.said_at, MeetingLine(bubble.speaker, " ".join(words[: bubble.finished_words]), bubble.finished))
            )
        meeting.sort(key=lambda said: said[0])
        asked = ToTranslate(
            " ".join(unfinished),
            self._language,
            tuple(line for _, line in meeting),
            # A Bubble translated again after a correction is asked to keep the translation it still shows.
            bubble.shown_before
            if bubble.shown_before is not None
            else _held_back(bubble.unfinished, self._dials.held_back),
        )
        translating = asyncio.create_task(self._translated(bubble, asked, unfinished, bubble.finished_words))
        self._out.add(translating)
        translating.add_done_callback(self._answered)

    async def _translated(
        self,
        bubble: _Bubble,
        asked: ToTranslate,
        words: tuple[str, ...],
        finished_words: int,
    ) -> None:
        translation = await self._answer(asked)
        bubble.asking = False
        # A Bubble that ended, or is no longer read, shows nothing.
        if not self.readers or self.bubbles.get(bubble.id) is not bubble:
            return
        # An answer for words since changed is never shown, nor one asked for before more of the Bubble's sentences
        # finished, as it translates some of them again; the latest unfinished words are asked for instead (spec #470).
        if (
            bubble.finished_words != finished_words
            or bubble.words[finished_words:] != words
            or bubble.requested != words
        ):
            if len(bubble.words) > bubble.finished_words:
                self._ask(bubble)
        # With no answer, the spoken words stay shown until the next change asks again.
        elif translation is None:
            if bubble.shown_before is not None:
                bubble.shown_before = None
                self.tell(self.now(bubble))
        else:
            bubble.shown_before = None
            bubble.unfinished, bubble.asked = translation.text, words
            bubble.finish()
            self.tell(self.now(bubble))

    async def _answer(self, asked: ToTranslate) -> Translation | None:
        # The translator's answer to `asked`, or None once the time limit passes on the session's clock, so the
        # Bench's clock counts the translator's real time (#477). Awaited here, not in a task of its own, so an answer
        # is shown as soon as it arrives.
        # When it was asked, only if the Recorder keeps moments, to say how long the answer took.
        sent = self._clock.now() if self._recorder.keeps else None
        if sent is not None:
            self._recorder.said(
                Saying(
                    "Translation",
                    None,
                    "asked",
                    f'Asked the translator for {asked.reading_language} of "{asked.speech}".',
                )
            )
        try:
            async with asyncio.timeout(None) as limit:
                ending = asyncio.create_task(self._end_at_time_limit(limit))
                try:
                    translation = await self._translator.translate(asked)
                finally:
                    ending.cancel()
        except TimeoutError:
            translation = None
            timed_out = True
        else:
            timed_out = False
        if sent is not None:
            took = (self._clock.now() - sent).total_seconds()
            limit_said = f"the time limit of {self._dials.time_limit} s"
            if timed_out:
                said = f'No answer for "{asked.speech}": it timed out at {limit_said}; its spoken words stay shown.'
            elif translation is None:
                said = (
                    f'No answer for "{asked.speech}": the translator gave no translation, within {limit_said}, after '
                    f"{took:.1f} s, as when it fails or refuses; its spoken words stay shown."
                )
            else:
                said = f'Answered after {took:.1f} s for "{asked.speech}": "{translation.text}".'
            self._recorder.said(Saying("Translation", None, "no answer" if translation is None else "answered", said))
        return translation

    async def _end_at_time_limit(self, limit: asyncio.Timeout) -> None:
        # Ends `limit` once the time limit has passed on the session's clock, which the loop's own clock doesn't keep.
        await self._clock.sleep(self._dials.time_limit)
        limit.reschedule(asyncio.get_running_loop().time())

    def _answered(self, translating: "asyncio.Task[None]") -> None:
        # One that failed is kept, so whoever waits for every translation fails with it.
        if not translating.cancelled() and translating.exception() is None:
            self._out.discard(translating)


def reads_as_heard(language: str, spoken_languages: frozenset[str]) -> bool:
    """Whether a reader of the Reading language `language`, in a session held to `spoken_languages`, sees its Bubbles
    as heard rather than translated: a reader of a Spoken language does (ADR 162)."""
    return language in spoken_languages


class Bubbles:
    """The Bubbles of one session, made by `dials`, translated through `translator`, each translation waited for on
    `clock`, the session's clock, each change to one told to `show` with the Reading language it is in, at once when
    its speech or voice changes and again when its translation arrives. A Bubble's finished sentences, their spoken
    words final and complete, stop changing; its unfinished sentence shows its translation but the dials' held-back
    last words, and their spoken words aren't shown either (ADR 121).

    A Bubble shows one person's speech from their first word until the session has heard the dials' pause past their
    last word with no new word of theirs, or until their next Live line would begin past the dials' longest length
    after its first word: their next Live line then begins a new one. Both are measured in speech time, from the
    words' times, so a played table replays them the same every time. Someone else's words in between, however many,
    are a Bubble of their own and never end it. Live lines are never cut to fit a Bubble (ADR 162).

    Each Bubble is translated once for each Reading language read, however many read it, with one translation out at
    a time. One that answers for words that changed since it was asked is not shown, and the latest words are asked
    for at once; one that fails, or takes longer than the dials' time limit, is given up, its spoken words staying
    shown, and the next change asks again. Nothing waits for a translation but `translated_everything`.

    Every Spoken language of `spoken_languages` read shares one set of Bubbles, as heard: each shows its final words
    and then, in grey, those that may still change, nothing held back and nothing beneath, and asks the translator
    nothing (ADR 162).

    It tells `recorder` each ask of the translator and each answer, for the Intestines (spec #625)."""

    def __init__(
        self,
        translator: Translator,
        clock: Clock,
        dials: BubbleDials,
        show: Callable[[str, BubbleNow | BubbleGone], None],
        recorder: Recorder,
        spoken_languages: frozenset[str],
    ) -> None:
        self._translator = translator
        self._recorder = recorder
        self._clock = clock
        self._dials = dials
        self._show = show
        self._spoken_languages = spoken_languages
        # The Bubbles as heard, while any Spoken language is read; and each other Reading language read, with its own.
        self._as_heard: _AsHeard | None = None
        self._translated: dict[str, _Translated] = {}
        self._ids = itertools.count()
        # Every translation asked for and not yet answered, and every one that failed, to fail whoever waits for them.
        self._out: set[asyncio.Task[None]] = set()

    def read_in(self, languages: frozenset[str]) -> None:
        """From now on, Bubbles show in each of `languages`, every Reading language read, and in no other: as heard in
        each Spoken language, and translated into each other one, each starting from its next change."""
        as_heard_in = tuple(
            sorted(language for language in languages if reads_as_heard(language, self._spoken_languages))
        )
        self._as_heard = (self._as_heard or _AsHeard(self._show)) if as_heard_in else None
        if self._as_heard is not None:
            self._as_heard.readers = as_heard_in
        # In one order every time, so the same session asks for the same translations in the same order.
        translated = {
            language: self._translated.get(language)
            or _Translated(language, self._translator, self._clock, self._dials, self._show, self._recorder, self._out)
            for language in sorted(languages.difference(as_heard_in))
        }
        # One no longer read shows nothing more, even once a translation out for it answers.
        for language, reading in self._translated.items():
            if language not in translated:
                reading.readers = ()
        self._translated = translated

    def heard(self, speech: Iterable[Speech], heard_to: float) -> None:
        """Each of `speech` changed, in the order said, and is shown in each Reading language read, in its person's
        Bubble, its words with no translation yet in grey, and, if the Bubble's words changed, its words since its last
        finished sentence asked to be translated again, with about the last 2 minutes of the meeting and the
        translation shown now; a Bubble left with no words shows no more. The session has heard up to `heard_to`, in
        seconds on the session's clock, so each Bubble whose person has paused the dials' pause by then ends and,
        once its words are all saved, shows its whole translation, its last words no longer held back."""
        for changed in speech:
            for reading in self._readings():
                self._heard_in(reading, changed)
        for reading in self._readings():
            for bubble in reading.bubbles.values():
                if bubble.open and heard_to - bubble.ends_at >= self._dials.pause:
                    reading.close(bubble)

    def joined(self, was: int, voice: int) -> None:
        """The Temporary voice numbered `was` is the one numbered `voice` from now on: each Bubble of it shows the
        other voice, its words and translation as they were, asking nothing more of the translator."""
        for reading in self._readings():
            for bubble in reading.bubbles.values():
                bubble.lines = {
                    line: dataclasses.replace(speech, voice=voice) if speech.voice == was else speech
                    for line, speech in bubble.lines.items()
                }
                if bubble.speaker == was:
                    bubble.speaker = voice
                if bubble.voice == was:
                    bubble.voice = voice
                    reading.tell(reading.now(bubble))

    def corrected(self, lines: Iterable[Speech]) -> dict[str, list[int]]:
        """Each of `lines`, a Saved line heard before, was re-credited to another voice, or split, by the Correction
        pass, or is a piece split off one: in each Reading language read, a line still in its voice stays in its
        Bubble; any other leaves its Bubble, if it has one, for its new person's Bubble whose first and last lines it
        was said between, or one of its own. The Bubble it left and the one it joined are each translated again whole,
        nothing else (ADR 121). Answers with the id of each Bubble that changed and still shows, by its Reading
        language."""
        changed: dict[str, dict[int, None]] = {}
        for line in lines:
            for reading in self._readings():
                left = reading.by_line.get(line.line)
                was = left.lines.pop(line.line).voice if left is not None else None
                joined = (
                    left
                    if left is not None and was == line.voice
                    else next(
                        (
                            other
                            for other in reading.bubbles.values()
                            if other.speaker == line.voice
                            and other.lines
                            and min(said.said_at for said in other.lines.values())
                            <= line.said_at
                            <= max(said.said_at for said in other.lines.values())
                        ),
                        None,
                    )
                )
                if joined is None:
                    joined = left if left is not None and not left.lines else _Bubble(next(self._ids), line.said_at)
                    joined.open = False
                joined.lines = dict(sorted({**joined.lines, line.line: line}.items(), key=lambda kept: kept[1].said_at))
                reading.by_line[line.line] = joined
                reading.bubbles[joined.id] = joined
                reading.bubbles = dict(sorted(reading.bubbles.items(), key=lambda kept: kept[1].said_at))
                for bubble in (joined,) if left is None or left is joined else (left, joined):
                    if not bubble.lines:
                        del reading.bubbles[bubble.id]
                        reading.tell(BubbleGone(bubble.id))
                        continue
                    # Its lines changed, so it shows from when, and whose, its lines now say.
                    said = list(bubble.lines.values())
                    bubble.said_at = said[0].said_at
                    bubble.voice = next((line.voice for line in said if line.saved), None)
                    bubble.speaker = next(
                        (line.voice for line in reversed(said) if line.voice is not None), bubble.speaker
                    )
                    reading.again(bubble)
                    for reader in reading.readers:
                        changed.setdefault(reader, {})[bubble.id] = None
        return {language: list(ids) for language, ids in changed.items()}

    def shown_in(self, language: str) -> tuple[BubbleNow, ...]:
        """Every Bubble in `language` as it shows now, in the order they began."""
        for reading in self._readings():
            if language in reading.readers:
                return tuple(reading.now(bubble) for bubble in reading.bubbles.values())
        return ()

    def heard_everything(self) -> None:
        """No more speech will be heard: every Bubble takes no more, and each whose words are all saved shows its
        whole translation, its last words no longer held back, as none of them can change any more."""
        for reading in self._readings():
            for bubble in reading.bubbles.values():
                if bubble.open:
                    reading.close(bubble)

    async def translated_everything(self) -> None:
        """Returns once every translation asked for so far, and every one asked for again as they answered, has
        answered or been given up, its Bubble shown."""
        while self._out:
            await asyncio.gather(*self._out)

    def _readings(self) -> list[_Reading]:
        # Every reading read: as heard first, then each translated one in the order of its Reading language.
        return [*([self._as_heard] if self._as_heard is not None else []), *self._translated.values()]

    def _heard_in(self, reading: _Reading, changed: Speech) -> None:
        bubble = reading.by_line.get(changed.line)
        if bubble is None:
            if not changed.words:
                return
            # A Live line goes on its person's open Bubble, unless it begins the pause or more after the Bubble's last
            # word, or past the longest length after its first, which ends that Bubble; one whose person isn't known
            # yet begins its own.
            bubble = next(
                (
                    other
                    for other in reversed(reading.bubbles.values())
                    if other.open and changed.voice is not None and other.speaker == changed.voice
                ),
                None,
            )
            if bubble is not None and (
                changed.said_at - bubble.ends_at >= self._dials.pause
                or changed.said_at - bubble.said_at > self._dials.longest
            ):
                reading.close(bubble)
                bubble = None
            bubble = bubble or _Bubble(next(self._ids), changed.said_at)
            reading.bubbles[bubble.id] = bubble
            reading.by_line[changed.line] = bubble
        bubble.shown_before = None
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
            reading.tell(BubbleGone(bubble.id))
            return
        reading.heard(bubble)
