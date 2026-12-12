"""Bubbles: what every reader sees of the speech heard, as heard in a Spoken language, or translated as it is heard
into any other Reading language. It is one of the eleven modules, behind the Session app,
which alone talks to it: it is handed each voice's unfinished speech as it changes and told which Reading languages
are read, and answers with each Bubble as it changes, in each of them. It owns every rule of when speech is
translated and what a Bubble shows, and holds nothing up while a translation is out. It translates through the
translator's port, inside it."""

import abc
import asyncio
import dataclasses
import itertools
import math
from collections.abc import Awaitable, Callable, Iterable, Iterator
from dataclasses import dataclass, field

from voicewell.bubbles.translator import (
    Guess,
    MeetingLine,
    Said,
    SaidWord,
    ToGuess,
    ToTranslate,
    Translation,
    Translator,
    as_translated,
)
from voicewell.clock import Clock
from voicewell.hearing import DROWNED_WORD, DrownedWord
from voicewell.intestines import Recorder, Saying

__all__ = [
    "SENTENCE_ENDS",
    "TODAYS_BUBBLE_DIALS",
    "BubbleDials",
    "BubbleGone",
    "BubbleNow",
    "Bubbles",
    "GuessedWord",
    "SaidWord",
    "Speech",
    "reads_as_heard",
]

# How long, in seconds on the session's clock, a translation may take before it is given up: translation's 2 s share
# of the reader's First shown (spec #470). It stays at that starting value, untuned (#480).
TIME_LIMIT_SECONDS = 2.0
# How many of the last translated words of a Bubble's unfinished sentence aren't shown, in every Reading language. The owner chose 2 from two translated Quick looks on commit 31be383 (#480): holding back 5 (Google's
# published count; bench/runs/2026-12-04-053308-ticket-480), readers first saw translated words typically 4.20-4.65 s
# after they were said, with Erasure on translated words 0.03 in Typical table; holding back 2
# (bench/runs/2026-12-04-070405-ticket-480), 3.64-4.04 s, with Erasure 0.07. No value tried met the 3 s limit, and
# the owner accepted showing words sooner at the cost of a little more taken back.
HELD_BACK_WORDS = 2
# How long, in seconds of speech, a Bubble's person pauses for their Bubble to end. A starting value,
# untuned (#678): about twice the 0.7 s pause a Saved line is cut at, so breaths and the gaps between sentences of one
# turn usually stay under it and a pause to think usually goes over it.
BUBBLE_PAUSE_SECONDS = 1.5
# The longest a Bubble runs, in seconds of speech from its first word to the start of its person's next Live line,
# before that Live line begins a new one. A starting value, untuned (#678): the longest Saved line length.
LONGEST_BUBBLE_SECONDS = 20.0
# How long, in seconds of speech, after a Bubble's last word its Drowned words are guessed: once it has ended and this
# much more has been heard, so the guess sees what was said just after it (spec #709). An unmeasured starting value.
GUESS_AFTER_SECONDS = 10.0
# How long, in seconds on the session's clock, a guess may take before it is given up, its "…" staying. A starting
# value, untuned: nothing waits for a guess, and Haiku answered the prototype's guesses in 3.7 s at slowest (#707).
GUESS_TIME_LIMIT_SECONDS = 10.0


@dataclass(frozen=True)
class BubbleDials:
    """The values Bubbles are made by (spec #470), each today's unless given: a session runs on today's,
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


# How far back the meeting sent with each translation reaches, in seconds on the session's clock. An unmeasured
# starting value.
_MEETING_SECONDS = 120.0
# What a sentence ends with, in the spoken words and in any translation of them; the Bench times a reader by it.
SENTENCE_ENDS = (".", "?", "!", "。", "？", "！")


@dataclass(frozen=True, kw_only=True)
class Speech:
    """One stretch of one voice's speech, as heard now: the Live line it is heard on, `line`; the Temporary voice it
    is of, `voice`, by its number, or None while that is not known, an early guess unless `saved`; said from
    `said_at`, in seconds on the session's clock; its `words`, each its spelling or a Drowned word, those that are
    final and then those that may still change, in the order said, none once they were all taken back, or the Live
    line ended with no word final; how many of them, from the first, are `final`; and when its last word ended,
    `ends_at`, in seconds on the session's clock, or its `said_at` with no words. Once `saved`, its words are its Saved
    line's, all final and never changing but for a Drowned word replaced by its guess, credited to `voice` (spec
    #709)."""

    line: int
    voice: int | None
    said_at: float
    words: tuple[SaidWord, ...]
    final: int
    saved: bool
    ends_at: float

    @classmethod
    def ended(cls, line: int) -> "Speech":
        """The Live line `line` ended with no word final, so none of its words shows any more."""
        return cls(line=line, voice=None, said_at=0.0, words=(), final=0, saved=False, ends_at=0.0)


@dataclass(frozen=True)
class GuessedWord:
    """The word at `place` in the Saved line of the Live line `line`, among its words from the first, a Drowned word, is
    guessed to be `word`, a Guessed word (spec #709)."""

    line: int
    place: int
    word: str


@dataclass(frozen=True)
class BubbleNow:
    """One Bubble as it shows now in one Reading language: its `id`, which no other Bubble of the session has; the
    Temporary voice it is credited with, `voice`, by its number, or None until its first Saved line; its `translated`
    words; and after them its `spoken` words, as heard, which show in grey until their translation arrives; and the
    words heard before those, `heard`, whose translation is asked for or shown, which show in small text beneath. In a
    Spoken language, its `translated` words are its final words as heard, its `spoken` words those that may still
    change, and nothing is `heard` beneath. Each Drowned word is in its place among them, in a translation too, where
    its Guessed word, once guessed, fills it without changing a translated word around it (spec #709)."""

    id: int
    voice: int | None
    translated: tuple[SaidWord, ...]
    spoken: tuple[SaidWord, ...]
    heard: tuple[SaidWord, ...]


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
    # translate, and whether that translation is out. The words a translation is of are its words as translated, as
    # `said` gives them, so a Drowned word's guess changes none of them.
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
    # The translation it showed before a join moved speech into it, shown in its place, with no grey
    # words, until it is translated again or its speech changes, so a reader loses only the words that change.
    shown_before: tuple[SaidWord, ...] | None = None

    @property
    def words(self) -> tuple[SaidWord, ...]:
        return tuple(word for line in self.lines.values() for word in line.words)

    @property
    def said(self) -> tuple[str, ...]:
        # Its words as translated: each Drowned word, guessed or not, DROWNED_WORD.
        return tuple(as_translated([word]) for word in self.words)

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
        # In a Spoken language: its final words, then those that may still change, nothing held back.
        words, final = self.words, self.final
        return BubbleNow(self.id, self.voice, words[:final], words[final:], ())

    def now(self, held_back: int) -> BubbleNow:
        # The unfinished sentence's last `held_back` translated words are held back, and with them their spoken words,
        # which were asked for, so they show in neither.
        words = self.words
        if self.shown_before is not None:
            return BubbleNow(self.id, self.voice, self.shown_before, (), words)
        translated = (*self.finished.split(), *_held_back(self.unfinished, held_back))
        behind = self.finished_words + len(self.asked)
        return BubbleNow(self.id, self.voice, _filled(translated, words[:behind]), words[behind:], words[:behind])

    def finish(self) -> None:
        # Each sentence of the translation asked for whose spoken words are still those heard, all final, and
        # complete, stops changing: by sentence where the translation has as many sentences as its speech, or whole
        # where all its speech is final and ends a sentence, or where none of it can change any more, as every word
        # is saved and the Bubble takes no more speech.
        rest = self.said[self.finished_words :]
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


def _held_back(unfinished: str, held_back: int) -> tuple[str, ...]:
    """`unfinished`, translated words, but its last `held_back`."""
    words = unfinished.split()
    return tuple(words[: max(0, len(words) - held_back)])


def _filled(translated: tuple[str, ...], words: tuple[SaidWord, ...]) -> tuple[SaidWord, ...]:
    """`translated`, a translation of `words`, each DROWNED_WORD in it the Drowned word of `words` it keeps, in order,
    with its Guessed word once guessed, as the translator keeps each in its place. A "…" past the last of them, as in a
    translation of words since changed, is a Drowned word of which nothing is known, until the next translation."""
    drowned = iter([word for word in words if isinstance(word, DrownedWord)])
    return tuple(next(drowned, DrownedWord((), 0.0)) if word == DROWNED_WORD else word for word in translated)


class _Reading(abc.ABC):
    # The Bubbles one kind of reading shows, in each of the Reading languages that read it, `readers`, each change told
    # to `show`, each new one's id the next of `ids`: each Bubble, by its id, in the order they began, and by each Live
    # line it shows. How a Bubble shows, and what follows when its speech changes or it ends, is each kind's own.

    def __init__(self, show: Callable[[str, BubbleNow | BubbleGone], None], ids: Iterator[int]) -> None:
        self.readers: tuple[str, ...] = ()
        self.bubbles: dict[int, _Bubble] = {}
        self.by_line: dict[int, _Bubble] = {}
        self.ids = ids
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
        """A join moved speech into `bubble`, which still has words: it shows them."""

    @abc.abstractmethod
    def close(self, bubble: _Bubble) -> None:
        """`bubble` takes no more Live lines."""


class _AsHeard(_Reading):
    # The Bubbles every Spoken language read shows: its words as heard, final then in grey, asking nothing.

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
        ids: Iterator[int],
    ) -> None:
        super().__init__(show, ids)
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
        words = bubble.said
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
        unfinished = bubble.said[bubble.finished_words :]
        bubble.asking, bubble.requested = True, unfinished
        meeting = [
            (
                other.said_at,
                MeetingLine(other.speaker, other.words, as_translated(self.now(other).translated)),
            )
            for other in self.bubbles.values()
            if other is not bubble and other.said_at >= bubble.said_at - _MEETING_SECONDS
        ]
        if bubble.finished_words:
            meeting.append(
                (bubble.said_at, MeetingLine(bubble.speaker, words[: bubble.finished_words], bubble.finished))
            )
        meeting.sort(key=lambda said: said[0])
        asked = ToTranslate(
            words[bubble.finished_words :],
            self._language,
            tuple(line for _, line in meeting),
            # A Bubble translated again after a join is asked to keep the translation it still shows.
            as_translated(
                bubble.shown_before
                if bubble.shown_before is not None
                else _held_back(bubble.unfinished, self._dials.held_back)
            ),
        )
        translating = asyncio.create_task(self._translated(bubble, asked, unfinished, bubble.finished_words))
        self._out.add(translating)
        translating.add_done_callback(lambda done: _answered(self._out, done))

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
            or bubble.said[finished_words:] != words
            or bubble.requested != words
        ):
            if len(bubble.said) > bubble.finished_words:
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
                    f'Asked the translator for {asked.reading_language} of "{as_translated(asked.speech)}".',
                )
            )
        answer = await _within(self._clock, self._dials.time_limit, self._translator.translate(asked))
        timed_out = isinstance(answer, _TimedOut)
        translation = None if isinstance(answer, _TimedOut) else answer
        if sent is not None:
            speech = as_translated(asked.speech)
            took = (self._clock.now() - sent).total_seconds()
            limit_said = f"the time limit of {self._dials.time_limit} s"
            if timed_out:
                said = f'No answer for "{speech}": it timed out at {limit_said}; its spoken words stay shown.'
            elif translation is None:
                said = (
                    f'No answer for "{speech}": the translator gave no translation, within {limit_said}, after '
                    f"{took:.1f} s, as when it fails or refuses; its spoken words stay shown."
                )
            else:
                said = f'Answered after {took:.1f} s for "{speech}": "{translation.text}".'
            self._recorder.said(Saying("Translation", None, "no answer" if translation is None else "answered", said))
        return translation


class _TimedOut:
    """No answer within the time limit."""


class _Guessing(_Reading):
    # The Bubbles as heard, shown to nobody, whose Drowned words are guessed through `translator`, each guess waited for
    # on `clock` and told to `recorder`, and kept in `out` while it is out; the words each guess gives told to
    # `guessed`. Each Live line's Drowned words are asked about in one guess at most, but for a Bubble a join made one
    # with another, which is asked again with the words it holds then.

    def __init__(
        self,
        translator: Translator,
        clock: Clock,
        recorder: Recorder,
        out: set[asyncio.Task[None]],
        guessed: Callable[[tuple[GuessedWord, ...]], None],
    ) -> None:
        super().__init__(lambda _language, _bubble: None, itertools.count())
        self._translator = translator
        self._clock = clock
        self._recorder = recorder
        self._out = out
        self._guessed = guessed
        # The Live lines, by id, whose Drowned words a guess was asked for.
        self._asked: set[int] = set()

    def now(self, bubble: _Bubble) -> BubbleNow:
        return bubble.as_heard()

    def heard(self, bubble: _Bubble) -> None:
        pass

    def again(self, bubble: _Bubble) -> None:
        pass

    def close(self, bubble: _Bubble) -> None:
        bubble.open = False

    def guess(self, heard_to: float) -> None:
        # Asks for a guess of each Bubble done with a Live line whose "…" no guess was asked for, once the session has
        # heard GUESS_AFTER_SECONDS past its last word: all of them once everything has been heard, `heard_to` being
        # then without end.
        for bubble in self.bubbles.values():
            lines = {line.line for line in bubble.lines.values() for word in line.words if _unguessed(word)}
            if lines - self._asked and bubble.done and heard_to - bubble.ends_at >= GUESS_AFTER_SECONDS:
                self._asked |= lines
                self._ask(bubble)

    def _ask(self, bubble: _Bubble) -> None:
        places = [
            (line.line, place)
            for line in bubble.lines.values()
            for place, word in enumerate(line.words)
            if _unguessed(word)
        ]
        others = sorted((other for other in self.bubbles.values() if other is not bubble), key=lambda o: o.said_at)
        asked = ToGuess(
            bubble.speaker,
            bubble.words,
            tuple(
                Said(other.speaker, other.words)
                for other in others
                if bubble.said_at - _MEETING_SECONDS <= other.said_at <= bubble.ends_at
            ),
            tuple(
                Said(other.speaker, other.words)
                for other in others
                if bubble.ends_at < other.said_at <= bubble.ends_at + GUESS_AFTER_SECONDS
            ),
        )
        guessing = asyncio.create_task(self._guessed_in(asked, tuple(places)))
        self._out.add(guessing)
        guessing.add_done_callback(lambda done: _answered(self._out, done))

    async def _guessed_in(self, asked: ToGuess, places: tuple[tuple[int, int], ...]) -> None:
        # Each word guessed, in its place; none on no answer, or one past the time limit. The guess is said only if the
        # Recorder keeps moments, as saying it costs time.
        answer = _within(self._clock, GUESS_TIME_LIMIT_SECONDS, self._translator.guess(asked))
        guess = await (self._said_guess(asked, answer) if self._recorder.keeps else answer)
        if isinstance(guess, _TimedOut) or guess is None:
            return
        if guesses := _guessing(guess, places):
            self._guessed(guesses)

    async def _said_guess(
        self, asked: ToGuess, answer: Awaitable[Guess | _TimedOut | None]
    ) -> Guess | _TimedOut | None:
        # `answer`, awaited, with what was asked said before it and what came back said after.
        shown = as_translated(asked.speech)
        self._recorder.said(Saying("Translation", None, "guess asked", f'Asked for a guess of "{shown}".'))
        guess = await answer
        if isinstance(guess, _TimedOut):
            said = (
                f'No guess for "{shown}": it timed out at the time limit of {GUESS_TIME_LIMIT_SECONDS} s; each … stays.'
            )
            self._recorder.said(Saying("Translation", None, "no guess", said))
        elif guess is None:
            said = f'No guess for "{shown}", as when the translator fails or refuses; each … stays.'
            self._recorder.said(Saying("Translation", None, "no guess", said))
        else:
            words = " ".join(word or DROWNED_WORD for word in guess.words)
            self._recorder.said(Saying("Translation", None, "guessed", f'Guessed for "{shown}": "{words}".'))
        return guess


def _guessing(answer: Guess, places: tuple[tuple[int, int], ...]) -> tuple[GuessedWord, ...]:
    """Each word `answer` guesses, in its place: a guess that nothing was said is no guess, so its "…" stays."""
    return tuple(
        GuessedWord(line, place, word)
        for (line, place), word in zip(places, answer.words, strict=True)
        if word is not None
    )


def _unguessed(word: SaidWord) -> bool:
    """Whether `word` is a Drowned word not yet guessed."""
    return isinstance(word, DrownedWord) and word.guess is None


async def _within[T](clock: Clock, seconds: float, answer: Awaitable[T]) -> T | _TimedOut:
    """`answer`, or _TimedOut once `seconds` have passed on `clock`, the session's, which the loop's own clock doesn't
    keep, so the Bench's clock counts the translator's real time (#477)."""

    async def end_at_time_limit(limit: asyncio.Timeout) -> None:
        await clock.sleep(seconds)
        limit.reschedule(asyncio.get_running_loop().time())

    try:
        async with asyncio.timeout(None) as limit:
            ending = asyncio.create_task(end_at_time_limit(limit))
            try:
                return await answer
            finally:
                ending.cancel()
    except TimeoutError:
        return _TimedOut()


def _answered(out: set[asyncio.Task[None]], done: "asyncio.Task[None]") -> None:
    # One that failed is kept, so whoever waits for every answer fails with it.
    if not done.cancelled() and done.exception() is None:
        out.discard(done)


def reads_as_heard(language: str, spoken_languages: frozenset[str]) -> bool:
    """Whether a reader of the Reading language `language`, in a session held to `spoken_languages`, sees its Bubbles
    as heard rather than translated: a reader of a Spoken language does."""
    return language in spoken_languages


class Bubbles:
    """The Bubbles of one session, made by `dials`, translated through `translator`, each translation waited for on
    `clock`, the session's clock, each change to one told to `show` with the Reading language it is in, at once when
    its speech or voice changes and again when its translation arrives. A Bubble's finished sentences, their spoken
    words final and complete, stop changing; its unfinished sentence shows its translation but the dials' held-back
    last words, and their spoken words aren't shown either.

    A Bubble shows one person's speech from their first word until the session has heard the dials' pause past their
    last word with no new word of theirs, or until their next Live line would begin past the dials' longest length
    after its first word: their next Live line then begins a new one. Both are measured in speech time, from the
    words' times, so a played table replays them the same every time. Someone else's words in between, however many,
    are a Bubble of their own and never end it. Live lines are never cut to fit a Bubble.

    Each Bubble is translated once for each Reading language read, however many read it, with one translation out at
    a time. One that answers for words that changed since it was asked is not shown, and the latest words are asked
    for at once; one that fails, or takes longer than the dials' time limit, is given up, its spoken words staying
    shown, and the next change asks again. Nothing waits for a translation but `translated_everything`.

    Every Spoken language of `spoken_languages` read shares one set of Bubbles, as heard: each shows its final words
    and then, in grey, those that may still change, nothing held back and nothing beneath, and asks the translator
    nothing.

    Once a Bubble with a Drowned word has ended, its words are all saved and GUESS_AFTER_SECONDS more have been heard,
    or once everything has been heard, its Drowned words are guessed through `translator`, once, with the meeting before
    it and what was said just after it; a Bubble a join made of it and another is guessed again, if it has a Drowned
    word no guess was asked for. Each word guessed is told to `guessed` first, then shows in its place, marked guessed,
    in that Bubble in every Reading language: in a translation, in the place of its "…" there, as heard, every
    translated word around it as it was, so a guess takes back no word a reader has read. A guess that nothing was said
    there, or no answer within GUESS_TIME_LIMIT_SECONDS, leaves its "…" (spec #709).

    It tells `recorder` each ask of the translator and each answer, for the Intestines (spec #625)."""

    def __init__(
        self,
        translator: Translator,
        clock: Clock,
        dials: BubbleDials,
        show: Callable[[str, BubbleNow | BubbleGone], None],
        recorder: Recorder,
        spoken_languages: frozenset[str],
        guessed: Callable[[tuple[GuessedWord, ...]], None],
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
        # Every translation and guess asked for and not yet answered, and every one that failed, to fail whoever waits
        # for them.
        self._out: set[asyncio.Task[None]] = set()
        self._told_guessed = guessed
        self._guessing = _Guessing(translator, clock, recorder, self._out, self._guessed)

    def read_in(self, languages: frozenset[str]) -> None:
        """From now on, Bubbles show in each of `languages`, every Reading language read, and in no other: as heard in
        each Spoken language, and translated into each other one, each starting from its next change."""
        as_heard_in = tuple(
            sorted(language for language in languages if reads_as_heard(language, self._spoken_languages))
        )
        self._as_heard = (self._as_heard or _AsHeard(self._show, self._ids)) if as_heard_in else None
        if self._as_heard is not None:
            self._as_heard.readers = as_heard_in
        # In one order every time, so the same session asks for the same translations in the same order.
        translated = {
            language: self._translated.get(language)
            or _Translated(
                language, self._translator, self._clock, self._dials, self._show, self._recorder, self._out, self._ids
            )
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
        finished sentence asked to be translated again, with the latest stretch of the meeting and the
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
        self._guessing.guess(heard_to)

    def joined(self, was: int, voice: int) -> dict[str, list[int]]:
        """The Temporary voice numbered `was` is the one numbered `voice` from now on, and its Bubbles are rebuilt as
        if the two had always been one voice (spec #709): each Bubble of `was` shows the other voice, and one of
        either voice that lies within the dials' pause of one of the other, and within the longest length of its first
        word, becomes one Bubble with it, in each Reading language read. Each such Bubble is translated again whole,
        nothing else; any other keeps its words and translation as they were. Answers with the id of each Bubble that
        became one, by its Reading language."""
        changed: dict[str, list[int]] = {}
        for reading in self._readings():
            joining = {bubble.id for bubble in reading.bubbles.values() if bubble.speaker == was}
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
            for bubble in self._made_one(reading, voice, joining):
                for reader in reading.readers:
                    changed.setdefault(reader, []).append(bubble.id)
        return changed

    def _made_one(self, reading: _Reading, voice: int, joining: set[int]) -> list[_Bubble]:
        """In `reading`, each Bubble of `voice` that lies within the dials' pause after another of it, and within the
        longest length of that one's first word, becomes one with it, where one of the two was of the voice joined
        into it, the Bubbles `joining`, by id, and the other wasn't: each, shown again whole, and translated again."""
        made: list[_Bubble] = []
        kept: _Bubble | None = None
        kinds: set[bool] = set()
        for bubble in sorted(
            (bubble for bubble in reading.bubbles.values() if bubble.speaker == voice and bubble.lines),
            key=lambda bubble: bubble.said_at,
        ):
            kind = bubble.id in joining
            if (
                kept is None
                or kinds | {kind} != {True, False}
                or bubble.said_at - kept.ends_at >= self._dials.pause
                or max(line.said_at for line in bubble.lines.values()) - kept.said_at > self._dials.longest
            ):
                kept, kinds = bubble, {kind}
                continue
            kinds.add(kind)
            kept.lines = dict(
                sorted({**kept.lines, **bubble.lines}.items(), key=lambda said: (said[1].said_at, said[0]))
            )
            kept.open = kept.open or bubble.open
            for line in bubble.lines:
                reading.by_line[line] = kept
            del reading.bubbles[bubble.id]
            reading.tell(BubbleGone(bubble.id))
            if kept not in made:
                made.append(kept)
        for bubble in made:
            bubble.voice = next((line.voice for line in bubble.lines.values() if line.saved), None)
            reading.again(bubble)
        return made

    def shown_in(self, language: str) -> tuple[BubbleNow, ...]:
        """Every Bubble in `language` as it shows now, in the order they began. `language` must already be read, through
        read_in."""
        reading = next((reading for reading in self._readings() if language in reading.readers), None)
        assert reading is not None, f"{language} is shown only once read_in has read it"
        return tuple(reading.now(bubble) for bubble in reading.bubbles.values())

    def heard_everything(self) -> None:
        """No more speech will be heard: every Bubble takes no more, and each whose words are all saved shows its
        whole translation, its last words no longer held back, as none of them can change any more."""
        for reading in self._readings():
            for bubble in reading.bubbles.values():
                if bubble.open:
                    reading.close(bubble)
        self._guessing.guess(math.inf)

    async def translated_everything(self) -> None:
        """Returns once every translation asked for so far, and every one asked for again as they answered, has
        answered or been given up, its Bubble shown."""
        while self._out:
            await asyncio.gather(*self._out)
            # A gather of answers all in answers at once, before their own callbacks have taken them out of `_out`.
            await asyncio.sleep(0)

    def _readings(self) -> list[_Reading]:
        # Every reading: as heard first, then each translated one in the order of its Reading language, then the one
        # guessed from, read by nobody.
        return [*([self._as_heard] if self._as_heard is not None else []), *self._translated.values(), self._guessing]

    def _guessed(self, words: tuple[GuessedWord, ...]) -> None:
        # Each of `words`, a "…" guessed, is told first, so its Saved line changes before its Bubble does; then shows
        # marked guessed in its place in each Bubble of it, filling its "…" in a translation, which is not asked again
        # as the words it translates are unchanged.
        self._told_guessed(words)
        for reading in self._readings():
            changed: dict[int, _Bubble] = {}
            for each in words:
                bubble = reading.by_line.get(each.line)
                if bubble is None:
                    continue
                speech = bubble.lines[each.line]
                drowned = speech.words[each.place]
                assert isinstance(drowned, DrownedWord), "only a Drowned word is guessed"
                bubble.lines[each.line] = dataclasses.replace(
                    speech,
                    words=(
                        *speech.words[: each.place],
                        dataclasses.replace(drowned, guess=each.word),
                        *speech.words[each.place + 1 :],
                    ),
                )
                changed[bubble.id] = bubble
            for bubble in changed.values():
                reading.heard(bubble)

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
            bubble = bubble or _Bubble(next(reading.ids), changed.said_at)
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
