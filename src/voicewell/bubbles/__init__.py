"""Bubbles: what every reader sees of the speech heard. Each Bubble is in one language: shown as heard to readers of
it, and to every reader when no Phone speaks it; translated clause by clause into every other Target language. It is
handed each voice's unfinished speech as it changes and which Target languages are read, and answers with each Bubble
as it changes, in each of them. Nothing waits on a translation that is out."""

import asyncio
import dataclasses
import itertools
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field

import regex

from voicewell.bubbles.translator import (
    Clause,
    MeetingLine,
    ToTranslate,
    Translation,
    Translator,
)
from voicewell import languages
from voicewell.clock import Clock
from voicewell.settings import TranslationSection
from voicewell.trace import BubbleLanguage, Recorder, Saying

__all__ = [
    "BubbleGone",
    "BubbleNow",
    "Bubbles",
    "Speech",
]

# The Trace's labels, in the Translation lane, of each Translation request, and of each answer that arrived but showed
# no clause, none being ready, or its Bubble changed, joined into another or emptied first.
TRANSLATION_REQUESTED = "requested"
ANSWER_UNSEEN = "answer unseen"


# What a word ending a sentence ends with, in the heard words and in any translation of them, in any script: one of
# Unicode's own sentence-ending marks, such as ".", "？" or Khmer's "។", not a hand-made list.
_SENTENCE_END = regex.compile(r"\p{Sentence_Terminal}$")
# The marks shown once where two joined Bubbles' clauses meet, if both give them.
_MARKS = ".,?!。，？！、។"


@dataclass(frozen=True, kw_only=True)
class Speech:
    """One stretch of one voice's speech as heard now, on Live line `line`. `voice` is its Voice's number:
    None while unknown, an early guess until `saved`. Its first `final` words are final, the rest may still change; it
    has none once all were taken back. Once `saved`, they never change. `said_at` and
    `ends_at` are in seconds on the session's clock, as is each final word's start and end in `final_spans`."""

    line: int
    voice: int | None
    said_at: float
    words: tuple[str, ...]
    final: int
    saved: bool
    ends_at: float
    final_spans: tuple[tuple[float, float], ...]

    @classmethod
    def ended(cls, line: int) -> "Speech":
        """The Live line `line` ended with no word final, so none of its words shows any more."""
        return cls(line=line, voice=None, said_at=0.0, words=(), final=0, saved=False, ends_at=0.0, final_spans=())


@dataclass(frozen=True)
class ClauseNow:
    """One clause a translated Bubble shows: its translation, `text`, as `BubbleNow.translated` shows it, and where each
    word it translates is, `at`, by Live line and place there, in the order said."""

    text: str
    at: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class BubbleNow:
    """One Bubble as it shows now in one Target language; only the same speech in another has its `id`. `voice` is None
    until its first Saved line. As heard, `translated` holds the Final words and `partial` the Partial words, in grey. Translated,
    it holds its shown `clauses`, `heard` the words behind them, beneath, and it is `speaking` while more may show; it
    is `not_translated` when no Phone speaks its language."""

    id: int
    voice: int | None
    translated: tuple[str, ...]
    partial: tuple[str, ...]
    heard: tuple[str, ...]
    speaking: bool
    not_translated: bool = False
    clauses: tuple[ClauseNow, ...] = field(default=(), compare=False)


@dataclass(frozen=True)
class BubbleGone:
    """The Bubble `id` shows no more, as every word it showed was taken back."""

    id: int


@dataclass
class _Shown:
    # One clause shown, never to change: its words as `said` gives them, its translation, and each word's Live line
    # and place there, which a merge keeps.
    said: tuple[str, ...]
    text: str
    at: tuple[tuple[int, int], ...]


@dataclass
class _Bubble:
    # One Bubble in one Target language. Translated, its words in none of its `shown` clauses, kept in the order said,
    # are unshown.
    id: int
    said_at: float
    lines: dict[int, Speech] = field(default_factory=dict)
    speaker: int | None = None
    voice: int | None = None
    open: bool = True
    shown: list[_Shown] = field(default_factory=list)
    # What its last Translation request was of, so nothing unchanged is asked again; where its final speech reached then,
    # in seconds on the session's clock, None for its unshown words' start; and whether a request is out.
    requested: "_Unshown | None" = None
    reached_at_last_request: float | None = None
    requesting: bool = False

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(word for line in self.lines.values() for word in line.words)

    @property
    def at(self) -> tuple[tuple[int, int], ...]:
        """Where each of its words is, in the order said: its Live line and its place in it."""
        return tuple((line, place) for line, speech in self.lines.items() for place in range(len(speech.words)))

    @property
    def ends_at(self) -> float:
        return max(line.ends_at for line in self.lines.values())

    @property
    def final(self) -> int:
        final = 0
        for line in self.lines.values():
            final += line.final
            if line.final < len(line.words):
                break
        return final

    @property
    def done(self) -> bool:
        return not self.open and all(line.saved for line in self.lines.values())

    @property
    def shown_words(self) -> int:
        return sum(len(clause.said) for clause in self.shown)

    def as_heard(self, not_translated: bool) -> BubbleNow:
        """It as heard, marked `not_translated` when no Phone speaks its language."""
        words, final = self.words, self.final
        return BubbleNow(self.id, self.voice, words[:final], words[final:], (), False, not_translated)

    def in_clauses(self) -> BubbleNow:
        # More can still show while it is open, or not all saved, or a request is out.
        heard = self.words_at(tuple(at for clause in self.shown for at in clause.at))
        filled = [tuple(clause.text.split()) for clause in self.shown]
        translated = tuple(word for words in filled for word in words)
        speaking = self.shown_words < len(self.words) and (not self.done or self.requesting)
        clauses = tuple(ClauseNow(" ".join(words), clause.at) for clause, words in zip(self.shown, filled, strict=True))
        return BubbleNow(self.id, self.voice, translated, (), heard, speaking, clauses=clauses)

    def span_of(self, at: tuple[int, int]) -> tuple[float, float] | None:
        """When its word at `at`, a Live line of it and a place in that line, was said, from its start to its end on
        the session's clock; None unless it is final."""
        line, place = at
        spans = self.lines[line].final_spans
        return spans[place] if place < len(spans) else None

    def words_at(self, at: Iterable[tuple[int, int]]) -> tuple[str, ...]:
        """Its words at `at`, each a Live line of it and a place in that line."""
        return tuple(self.lines[line].words[place] for line, place in at)

    def unshown(self) -> "_Unshown":
        # Only final words, until it is done; and never past a shown clause, so no clause spans one moved in by a merge.
        shown = {at for clause in self.shown for at in clause.at}
        run: list[tuple[int, int]] = []
        for at in self.at if self.done else self.at[: self.final]:
            if at not in shown:
                run.append(at)
            elif run:
                return _Unshown(tuple(run), self.words_at(run), True)
        return _Unshown(tuple(run), self.words_at(run), self.done)

    def in_order_said(self, clauses: Iterable["_Shown"]) -> list["_Shown"]:
        """`clauses`, each of its words, in the order said."""
        said = {where: place for place, where in enumerate(self.at)}
        return sorted(clauses, key=lambda clause: said[clause.at[0]])


@dataclass(frozen=True)
class _Unshown:
    # A Bubble's first run of words in none of its shown clauses: where each is, as `said` gives them, and whether the
    # run is `finished`, as its Bubble is done or a shown clause follows it, so no more words can join it.
    at: tuple[tuple[int, int], ...]
    said: tuple[str, ...]
    finished: bool


def _joined_clauses(kept: _Bubble, moved: list[_Shown]) -> list[_Shown]:
    """`kept`'s shown clauses and those `moved` in from a Bubble joined into it, word for word in the order said, but
    that where the two meet, a mark doubled across them shows once. A lone mark stays."""
    joined: list[tuple[_Shown, bool]] = []
    for clause in kept.in_order_said([*kept.shown, *moved]):
        mine = any(clause is shown for shown in kept.shown)
        before, words = (joined[-1][0].text.split() if joined else []), clause.text.split()
        if (
            joined
            and joined[-1][1] != mine
            and before
            and words
            and not words[0].strip(_MARKS)
            and before[-1].endswith(words[0])
        ):
            clause = dataclasses.replace(clause, text=" ".join(words[1:]))
        joined.append((clause, mine))
    return [clause for clause, _ in joined]


@dataclass(frozen=True)
class _Told:
    """A Bubble's language as told from its words so far, told again as they change: a Source language, or None for
    one no Phone speaks."""

    language: str | None


@dataclass(frozen=True)
class _Kept:
    """A Bubble's language kept whatever is said in it later, as a translation of it was asked for or the Source
    languages changed: a Source language then, or None for one no Phone spoke."""

    language: str | None


class _BubbleLanguages:
    """The one language each Bubble is in, the same for every Target language's copy of it, each copy known by its
    Live lines. A Bubble not yet told has none; once told, it is told again from its words until it is kept. Each time
    a Bubble's language is newly told, or kept, it is said to `recorder`."""

    def __init__(self, source: frozenset[str], recorder: Recorder, sure: float) -> None:
        # The session's Source languages, which later speech is told among, and how sure a tie's choice must be.
        self.source = source
        self.sure = sure
        # Each Live line's Bubble's language, by the line's id.
        self._by_line: dict[int, _Told | _Kept] = {}
        self._recorder = recorder

    def of(self, bubble: "_Bubble", last: str | None) -> str | None:
        """The language `bubble` is in, told from its words now unless it is kept; `last` is its voice's last Bubble's,
        which a tie goes to."""
        was = told = self._now(bubble)
        if not isinstance(told, _Kept):
            told = _Told(languages.language_of(" ".join(bubble.words), self.source, last, self.sure))
        for line in bubble.lines:
            self._by_line[line] = told
        if was is None or was.language != told.language:
            self._said(bubble, told)
        return told.language

    def told(self, bubble: "_Bubble") -> str | None:
        """The language `bubble` was last told to be in, without telling it again; None if it never was."""
        told = self._now(bubble)
        return None if told is None else told.language

    def keep(self, bubble: "_Bubble", last: str | None) -> None:
        """`bubble` keeps the language it is in now, as `of` tells it, whatever is said in it later."""
        was = self._now(bubble)
        kept = _Kept(self.of(bubble, last))
        for line in bubble.lines:
            self._by_line[line] = kept
        if not isinstance(was, _Kept):
            self._said(bubble, kept)

    def _said(self, bubble: "_Bubble", told: _Told | _Kept) -> None:
        # Said by its first Live line, which every Target language's copy of it shares.
        if not self._recorder.keeps or not bubble.lines:
            return
        words = " ".join(bubble.words)
        name = "a language no Phone speaks" if told.language is None else languages.english_name(told.language)
        how = "kept" if isinstance(told, _Kept) else "told"
        self._recorder.said(
            Saying(
                "Translation",
                None,
                f"language {how}",
                f'The Bubble "{words}" was {how} to be in {name}.',
                bubble_language=BubbleLanguage(
                    next(iter(bubble.lines)),
                    min(speech.said_at for speech in bubble.lines.values()),
                    bubble.ends_at,
                    told.language,
                ),
            )
        )

    def _now(self, bubble: "_Bubble") -> _Told | _Kept | None:
        # Kept by any of its lines, else told by its first told one, else not told.
        told = [self._by_line[line] for line in bubble.lines if line in self._by_line]
        return next((one for one in told if isinstance(one, _Kept)), told[0] if told else None)


@dataclass
class _Sharing:
    """What every Target language's Bubbles share: the translator, the session's clock, the Config's entries, where each
    change is shown and moments said; every translation out; and each Bubble's id and language."""

    translator: Translator
    clock: Clock
    entries: TranslationSection
    show: Callable[[str, "BubbleNow | BubbleGone"], None]
    recorder: Recorder
    out: set[asyncio.Task[None]]
    ids: "_BubbleIds"
    languages: _BubbleLanguages


class _BubbleIds:
    """The one id every Target language's copy of a Bubble has, told by the Live line it begins with."""

    def __init__(self) -> None:
        self._unused = itertools.count()
        self._by_line: dict[int, int] = {}

    def of(self, line: int) -> int:
        """The id of the Bubble beginning with the Live line `line`."""
        if line not in self._by_line:
            self._by_line[line] = next(self._unused)
        return self._by_line[line]

    def taken_back(self, line: int) -> None:
        """Every word of `line` was taken back: any said in it again begin another Bubble."""
        self._by_line.pop(line, None)


class _TimedOut:
    """No answer within the time limit."""


class _ReadIn:
    # The Bubbles one Target language shows: as heard in it or in a language no Phone speaks, else translated clause
    # by clause, each clause shown once finished and never changed, so a reader never reads an ending later wrong.

    def __init__(self, language: str, sharing: _Sharing) -> None:
        # Whether its language is read now; while not, it shows nothing more and asks for no translation.
        self.read = False
        self.bubbles: dict[int, _Bubble] = {}
        self.by_line: dict[int, _Bubble] = {}
        # Each Live line held back from its voice's open Bubble, being in another language, by id, with that Bubble.
        self.held: dict[int, tuple[_Bubble, Speech]] = {}
        # Every line heard before it was last read from, of which it shows nothing more: it shows only speech said since.
        self.before: frozenset[int] = frozenset()
        self.ids = sharing.ids
        self._show = sharing.show
        self.language = language
        self._translator = sharing.translator
        self._clock = sharing.clock
        self._entries = sharing.entries
        self._recorder = sharing.recorder
        self._out = sharing.out
        self.languages = sharing.languages

    def read_from_now(self, lines_heard: Iterable[int]) -> None:
        """Its language is read from now on, `lines_heard` being every line heard so far."""
        self.read, self.before = True, frozenset(lines_heard)

    def stop(self) -> None:
        """Its language is read no more for now: each Bubble stays as it shows, ended, its Partial words gone."""
        self.keep_languages()
        self.read = False
        self.held.clear()
        for bubble in list(self.bubbles.values()):
            bubble.open = False
            bubble.lines = {
                line: dataclasses.replace(speech, words=speech.words[: speech.final], saved=True)
                for line, speech in bubble.lines.items()
                if speech.final
            }
            if not bubble.lines:
                del self.bubbles[bubble.id]

    def tell(self, bubble: BubbleNow | BubbleGone) -> None:
        if self.read:
            self._show(self.language, bubble)

    def now(self, bubble: _Bubble) -> BubbleNow:
        """`bubble` as it shows now."""
        if self._as_heard(bubble):
            return bubble.as_heard(self.languages.told(bubble) is None)
        return bubble.in_clauses()

    def heard(self, bubble: _Bubble) -> None:
        """`bubble`'s speech changed, and it still has words: it shows them."""
        if not self._as_heard(bubble):
            self._maybe_request(bubble)
        self.tell(self.now(bubble))

    def again(self, bubble: _Bubble) -> None:
        """A merge moved speech into `bubble`, which still has words: it shows them."""
        # Its shown clauses, moved in by the merge, stay; only its words in none of them are asked about.
        if not self._as_heard(bubble):
            bubble.requested, bubble.reached_at_last_request = None, None
            self._maybe_request(bubble)
        self.tell(self.now(bubble))

    def close(self, bubble: _Bubble) -> None:
        """`bubble` takes no more Live lines."""
        shown = self.now(bubble)
        bubble.open = False
        if self._as_heard(bubble):
            return
        self._maybe_request(bubble)
        if self.now(bubble) != shown:
            self.tell(self.now(bubble))

    def _as_heard(self, bubble: _Bubble) -> bool:
        """Whether `bubble` shows as heard: it is in this Target language, or in one no Phone speaks."""
        return self.languages.of(bubble, self._last_language(bubble)) in (self.language, None)

    def _last_language(self, bubble: _Bubble) -> str | None:
        """The language its voice's last Bubble before `bubble` is in, None with none or no voice known."""
        before = [other for other in self.bubbles.values() if other.speaker == bubble.speaker and other is not bubble]
        if not before or bubble.speaker is None:
            return None
        return self.languages.told(max(before, key=lambda other: other.said_at))

    def keep_languages(self) -> None:
        """Every Bubble begun so far keeps the language it is in now, whatever is said in it later."""
        for bubble in self.bubbles.values():
            self.languages.keep(bubble, self._last_language(bubble))

    def _maybe_request(self, bubble: _Bubble) -> None:
        # Asked when its unshown words end a sentence, enough new final speech arrived, or no more can join them; never
        # while a request is out, nor again for what was last requested, even when that request failed, nor once unread.
        unshown = bubble.unshown()
        if not self.read or not unshown.at or bubble.requesting or unshown == bubble.requested:
            return
        # Its new speech runs from where its last request reached, or else from its first unshown word's start. Seconds, not
        # words, so the dial means the same in every language. Unshown words are final, and so timed, unless it is done.
        first, last = bubble.span_of(unshown.at[0]), bubble.span_of(unshown.at[-1])
        reached = last[1] if last is not None else None
        since = bubble.reached_at_last_request
        if since is None and first is not None:
            since = first[0]
        if (
            unshown.finished
            or _ends_a_sentence(unshown.said[-1])
            or (since is not None and reached is not None and reached - since >= self._entries.request_after_seconds)
        ):
            bubble.reached_at_last_request = reached
            self._request(bubble, unshown)

    def _request(self, bubble: _Bubble, unshown: _Unshown) -> None:
        bubble.requesting, bubble.requested = True, unshown
        meeting = [
            (
                other.said_at,
                MeetingLine(other.speaker, other.words, " ".join(self.now(other).translated)),
            )
            for other in self.bubbles.values()
            if other is not bubble and other.said_at >= bubble.said_at - self._entries.meeting_seconds
        ]
        shown = bubble.in_clauses()
        if bubble.shown:
            meeting.append((bubble.said_at, MeetingLine(bubble.speaker, shown.heard, " ".join(shown.translated))))
        meeting.sort(key=lambda said: said[0])
        # Its language is kept from now on, for every reader, as a translation of it never changes.
        source = self.languages.told(bubble)
        assert source is not None, "speech in a language no Phone speaks is never translated"
        self.languages.keep(bubble, self._last_language(bubble))
        request = ToTranslate(
            bubble.words_at(unshown.at),
            source,
            self.language,
            tuple(line for _, line in meeting),
            unshown.finished,
        )
        translating = asyncio.create_task(self._translated(bubble, request, unshown, " ".join(shown.translated)))
        self._out.add(translating)
        translating.add_done_callback(lambda done: _answered(self._out, done))

    async def _translated(self, bubble: _Bubble, request: ToTranslate, unshown: _Unshown, showing: str) -> None:
        translation = await self._answer(request, showing)
        bubble.requesting = False
        # A Bubble that ended shows nothing, its answer unseen.
        if self.bubbles.get(bubble.id) is not bubble:
            self._unseen(request, translation)
            return
        if translation is not None and not self._shown(bubble, translation, unshown):
            self._unseen(request, translation)
        self._maybe_request(bubble)
        self.tell(self.now(bubble))

    def _shown(self, bubble: _Bubble, translation: Translation, requested: _Unshown) -> bool:
        """Shows the leading ready clauses of `translation` of the words `requested`, neighbours repeating as one, in
        the order said, if those words are still its first unshown; whether any showed. The rest are asked again."""
        now, words, at = bubble.unshown(), requested.said, requested.at
        if now.at[: len(at)] != at or now.said[: len(words)] != words:
            return False
        clauses = _repeats_merged(_clauses_read(translation.clauses, len(words), requested.finished), self._entries)
        # Unless finished, a clause is ready once another follows it or it ends a sentence.
        ready = 0
        while ready < len(clauses) and (
            requested.finished or ready < len(clauses) - 1 or _ends_a_sentence(words[clauses[ready].last_word - 1])
        ):
            ready += 1
        for before, clause in zip([0, *(clause.last_word for clause in clauses)], clauses[:ready], strict=False):
            bubble.shown.append(_Shown(words[before : clause.last_word], clause.text, at[before : clause.last_word]))
        bubble.shown = bubble.in_order_said(bubble.shown)
        return ready > 0

    def _unseen(self, request: ToTranslate, translation: Translation | None) -> None:
        if translation is not None and self._recorder.keeps:
            self._recorder.said(
                Saying(
                    "Translation",
                    None,
                    ANSWER_UNSEEN,
                    f'Never shown: "{translation.text}", for "{" ".join(request.speech)}", as none of its clauses '
                    "was ready to show, or its Bubble's words changed or it ended first.",
                )
            )

    async def _answer(self, request: ToTranslate, showing: str) -> Translation | None:
        # Awaited here, not in a task of its own, so an answer is shown as soon as it arrives. Timed only if the
        # Recorder keeps moments, to say how long the answer took. `showing` is what its Bubble shows as it is asked.
        sent = self._clock.now() if self._recorder.keeps else None
        if sent is not None:
            after = f', its Bubble already showing "{showing}"' if showing else ""
            self._recorder.said(
                Saying(
                    "Translation",
                    None,
                    TRANSLATION_REQUESTED,
                    f'Asked the translator for {request.target_language} of "{" ".join(request.speech)}"{after}.',
                )
            )
        answer = await _within(self._clock, self._entries.time_limit_seconds, self._translator.translate(request))
        timed_out = isinstance(answer, _TimedOut)
        translation = None if isinstance(answer, _TimedOut) else answer
        if sent is not None:
            speech = " ".join(request.speech)
            took = (self._clock.now() - sent).total_seconds()
            limit_said = f"the time limit of {self._entries.time_limit_seconds} s"
            if timed_out:
                said = f'No answer for "{speech}": it timed out at {limit_said}; its words wait for the next request.'
            elif translation is None:
                said = (
                    f'No answer for "{speech}": the translator gave no translation, within {limit_said}, after '
                    f"{took:.1f} s, as when it fails or refuses; its words wait for the next request."
                )
            else:
                said = f'Answered after {took:.1f} s for "{speech}": "{translation.text}".'
            self._recorder.said(Saying("Translation", None, "no answer" if translation is None else "answered", said))
        return translation


def _clauses_read(clauses: tuple[Clause, ...], words: int, finished: bool) -> list[Clause]:
    """`clauses`, of `words` words, as far as each follows on from the last and covers words there are; once
    `finished`, the last reaches the last word."""
    read: list[Clause] = []
    for clause in clauses:
        if clause.last_word <= (read[-1].last_word if read else 0) or clause.last_word > words or not clause.text:
            break
        read.append(clause)
    if finished and read and read[-1].last_word < words:
        read[-1] = Clause(words, read[-1].text)
    return read


def _repeats_merged(clauses: list[Clause], entries: TranslationSection) -> list[Clause]:
    """`clauses`, each run of neighbours whose translations repeat each other, as `entries` measure it, made one clause
    covering their words, with the longer translation."""
    merged: list[Clause] = []
    for clause in clauses:
        if merged and _repeats(merged[-1].text, clause.text, entries):
            longer = clause.text if len(_plain(clause.text)) >= len(_plain(merged[-1].text)) else merged[-1].text
            merged[-1] = Clause(clause.last_word, longer)
        else:
            merged.append(clause)
    return merged


def _repeats(one: str, other: str, entries: TranslationSection) -> bool:
    """Whether two clauses' translations say much the same: the same, one inside the other, or mostly the same letter
    pairs, as `entries` measure it."""
    a, b = _plain(one), _plain(other)
    if not a or not b:
        return False
    if a == b or (min(len(a), len(b)) >= entries.repeat_least_letters and (a in b or b in a)):
        return True
    pairs_a = [a[i : i + 2] for i in range(len(a) - 1)]
    pairs_b = [b[i : i + 2] for i in range(len(b) - 1)]
    if not pairs_a or not pairs_b:
        return False
    left = list(pairs_b)
    shared = 0
    for pair in pairs_a:
        if pair in left:
            left.remove(pair)
            shared += 1
    return 2 * shared / (len(pairs_a) + len(pairs_b)) >= entries.repeat_likeness


def _plain(korean: str) -> str:
    return "".join(letter for letter in korean if letter.isalnum())


async def _within[T](clock: Clock, seconds: float, answer: Awaitable[T]) -> T | _TimedOut:
    """`answer`, or _TimedOut once `seconds` have passed on `clock`, the session's, so the Benchmark's clock counts the
    translator's real time."""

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


def _ends_a_sentence(word: str) -> bool:
    """Whether `word`, heard or translated, in any script, ends a sentence."""
    return _SENTENCE_END.search(word) is not None


class Bubbles:
    """The Bubbles of one session, each change told to `show` with its Target language. A Bubble holds one person's
    speech until they pause or it runs its longest, and is translated per Target language read, one finished clause
    at a time, a failed or late translation showing nothing. Every request of the translator and its answer is told to
    `recorder`."""

    def __init__(
        self,
        translator: Translator,
        clock: Clock,
        entries: TranslationSection,
        show: Callable[[str, BubbleNow | BubbleGone], None],
        recorder: Recorder,
        source_languages: frozenset[str],
    ) -> None:
        self._entries = entries
        # Each Target language read, or kept to be read again, with its own Bubbles.
        self._read_in: dict[str, _ReadIn] = {}
        # Every translation asked for and not yet answered, and every one that failed, to fail whoever waits
        # for them.
        self._out: set[asyncio.Task[None]] = set()
        self._sharing = _Sharing(
            translator,
            clock,
            entries,
            show,
            recorder,
            self._out,
            _BubbleIds(),
            _BubbleLanguages(source_languages, recorder, entries.shared_script_sureness),
        )
        # Every Live line with words heard so far, by id, which a Target language newly read never shows.
        self._lines_heard: set[int] = set()

    def read_in(self, languages: frozenset[str], kept: frozenset[str]) -> None:
        """From now on Bubbles show in each of `languages` alone, one newly read showing only speech begun from now on.
        Each of `kept`, read before, is translated into no more, but once read again shows its earlier Bubbles too."""
        # In one order every time, so the same session asks for the same translations in the same order.
        read_in = {
            language: self._read_in.get(language) or _ReadIn(language, self._sharing)
            for language in sorted(languages | kept)
        }
        for language, reading in self._read_in.items():
            if reading.read and language not in languages:
                reading.stop()
        for language in languages:
            if not read_in[language].read:
                read_in[language].read_from_now(self._lines_heard)
        self._read_in = read_in

    def speak(self, source_languages: frozenset[str]) -> None:
        """From now on the session's Source languages are `source_languages`. Only later speech follows them: every
        Bubble begun before keeps the language it was told, and shows as it did."""
        if source_languages == self._sharing.languages.source:
            return
        for reading in self._read_in.values():
            reading.keep_languages()
        self._sharing.languages.source = source_languages

    def heard(self, speech: Iterable[Speech], heard_to: float) -> None:
        """Each of `speech` changed, in the order said, and shows in its person's Bubble. The session has heard up to
        `heard_to`, in seconds on the session's clock, so each Bubble whose person has paused that long by then ends."""
        for changed in speech:
            if changed.words:
                self._lines_heard.add(changed.line)
            else:
                self._lines_heard.discard(changed.line)
                self._sharing.ids.taken_back(changed.line)
            for reading in self._read_in.values():
                if reading.read:
                    self._heard_in(reading, changed)
        for reading in self._read_in.values():
            for bubble in reading.bubbles.values():
                # A line held back for it is its person still talking.
                held = [speech.ends_at for holder, speech in reading.held.values() if holder is bubble]
                if bubble.open and heard_to - max([bubble.ends_at, *held]) >= self._entries.bubble_pause_seconds:
                    reading.close(bubble)

    def merged(self, was: int, voice: int) -> dict[str, list[int]]:
        """Every line and Bubble of Voice `was` is `voice`'s from now on, each Bubble rebuilt keeping every clause shown.
        Answers with each Bubble made one's id, by Target language."""
        return self._given(was, voice, lambda _: True, lambda _: True)

    def moved(self, was: int, voice: int, lines: frozenset[int]) -> dict[str, list[int]]:
        """The lines `lines` of Voice `was`, by Live line id, are `voice`'s from now on, as is each Bubble mostly of them,
        rebuilt keeping every clause shown. Answers with each Bubble made one's id, by Target language."""

        def mostly_moved(bubble: _Bubble) -> bool:
            moving = sum(speech.voice == was and line in lines for line, speech in bubble.lines.items())
            return 2 * moving >= len(bubble.lines) > 0

        return self._given(was, voice, lines.__contains__, mostly_moved)

    def _given(
        self, was: int, voice: int, moves: Callable[[int], bool], moves_whole: Callable[[_Bubble], bool]
    ) -> dict[str, list[int]]:
        """Each line of Voice `was` that `moves`, by Live line id, is `voice`'s from now on, as is each of its Bubbles
        that `moves_whole`. Answers with each Bubble made one's id, by Target language."""
        changed: dict[str, list[int]] = {}

        for reading in self._read_in.values():
            merging = {
                bubble.id for bubble in reading.bubbles.values() if bubble.speaker == was and moves_whole(bubble)
            }
            for bubble in reading.bubbles.values():
                bubble.lines = {
                    line: dataclasses.replace(speech, voice=voice) if speech.voice == was and moves(line) else speech
                    for line, speech in bubble.lines.items()
                }
                if bubble.id not in merging:
                    continue
                bubble.speaker = voice
                if bubble.voice == was:
                    bubble.voice = voice
                    reading.tell(reading.now(bubble))
            for bubble in self._made_one(reading, voice, merging):
                if reading.read:
                    changed.setdefault(reading.language, []).append(bubble.id)
        return changed

    def _made_one(self, reading: _ReadIn, voice: int, merging: set[int]) -> list[_Bubble]:
        """In `reading`, each Bubble of `voice` within a Bubble pause and the longest Bubble of another, one of the two
        from the voice merged in, the ids `merging`, becomes one with it, shown again, its untranslated words asked."""
        made: list[_Bubble] = []
        kept: _Bubble | None = None
        kinds: set[bool] = set()
        for bubble in sorted(
            (bubble for bubble in reading.bubbles.values() if bubble.speaker == voice and bubble.lines),
            key=lambda bubble: bubble.said_at,
        ):
            kind = bubble.id in merging
            if (
                kept is None
                or kinds | {kind} != {True, False}
                or bubble.said_at - kept.ends_at >= self._entries.bubble_pause_seconds
                or max(line.said_at for line in bubble.lines.values()) - kept.said_at
                > self._entries.longest_bubble_seconds
            ):
                kept, kinds = bubble, {kind}
                continue
            kinds.add(kind)
            kept.lines = dict(
                sorted({**kept.lines, **bubble.lines}.items(), key=lambda said: (said[1].said_at, said[0]))
            )
            kept.open = kept.open or bubble.open
            kept.shown = _joined_clauses(kept, bubble.shown)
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
        """Every Bubble in `language` as it shows now, in the order they began. `language` must already be read."""
        reading = self._read_in.get(language)
        assert reading is not None, f"{language} is shown only once read_in has read it"
        return tuple(reading.now(bubble) for bubble in reading.bubbles.values())

    def heard_everything(self) -> None:
        """No more speech will be heard: every Bubble takes no more, and each whose words are all saved has the rest of
        its words translated, as none of them can change any more."""
        for reading in self._read_in.values():
            for bubble in reading.bubbles.values():
                if bubble.open:
                    reading.close(bubble)

    async def translated_everything(self) -> None:
        """Returns once every translation asked for so far, and every one asked for again as they answered, has
        answered or been given up, its Bubble shown."""
        while self._out:
            await asyncio.gather(*self._out)
            # A gather of answers all in answers at once, before their own callbacks have taken them out of `_out`.
            await asyncio.sleep(0)

    def _switched(self, bubble: _Bubble, changed: Speech) -> bool:
        """Whether the Live line `changed`, not yet in `bubble`, its voice's open Bubble, is in another language than
        it, a tie going to the Bubble's."""
        source, sure = self._sharing.languages.source, self._entries.shared_script_sureness
        language = languages.language_of(" ".join(bubble.words), source, None, sure)
        return languages.language_of(" ".join(changed.words), source, language, sure) != language

    def _heard_in(self, reading: _ReadIn, changed: Speech) -> None:
        if changed.line in reading.before:
            return
        bubble = reading.by_line.get(changed.line)
        if bubble is None:
            reading.held.pop(changed.line, None)
            if not changed.words:
                return
            # A Live line whose person isn't known yet begins its own Bubble.
            bubble = next(
                (
                    other
                    for other in reversed(reading.bubbles.values())
                    if other.open and changed.voice is not None and other.speaker == changed.voice
                ),
                None,
            )
            if bubble is not None and (
                changed.said_at - bubble.ends_at >= self._entries.bubble_pause_seconds
                or changed.said_at - bubble.said_at > self._entries.longest_bubble_seconds
            ):
                reading.close(bubble)
                bubble = None
            if bubble is not None and self._switched(bubble, changed):
                # Held back while it may yet be a few dropped-in words: it joins once saved short, or once its words
                # turn out in the Bubble's language; past the switch dial it begins a Bubble of its own.
                if changed.ends_at - changed.said_at <= self._entries.other_language_seconds and not changed.saved:
                    reading.held[changed.line] = (bubble, changed)
                    return
                if changed.ends_at - changed.said_at > self._entries.other_language_seconds:
                    reading.close(bubble)
                    bubble = None
            bubble = bubble or _Bubble(reading.ids.of(changed.line), changed.said_at)
            reading.bubbles[bubble.id] = bubble
            reading.by_line[changed.line] = bubble
        if changed.words and changed.line not in bubble.lines:
            # In the order said, as a line held back may join after a later one.
            bubble.lines = dict(
                sorted({**bubble.lines, changed.line: changed}.items(), key=lambda said: (said[1].said_at, said[0]))
            )
        elif changed.words:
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
