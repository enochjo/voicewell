"""Bubbles: what every reader sees of the speech heard. Each Bubble is in one language: shown as heard to readers of
it, and to every reader when no Phone speaks it; translated clause by clause into every other Target language. It is
handed each voice's unfinished speech as it changes and which Target languages are read, and answers with each Bubble
as it changes, in each of them. Nothing waits on a translation that is out."""

import abc
import asyncio
import dataclasses
import itertools
import math
import re
from collections.abc import Awaitable, Callable, Iterable, Iterator
from dataclasses import dataclass, field

import regex

from voicewell.bubbles.translator import (
    Clause,
    Guess,
    GuessToTranslate,
    MeetingLine,
    Said,
    SaidWord,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
    as_translated,
)
from voicewell import languages
from voicewell.clock import Clock
from voicewell.hearing import DROWNED_WORD, DrownedWord
from voicewell.trace import BubbleLanguage, Recorder, Saying

__all__ = [
    "TODAYS_BUBBLE_DIALS",
    "BubbleDials",
    "BubbleGone",
    "BubbleNow",
    "Bubbles",
    "GuessedWord",
    "SaidWord",
    "Speech",
]

# How long a Translation request may take before it is given up, in seconds on the session's clock. The prototypes'
# limit for an answer in clauses; none of their requests timed out (branch prototype/771-asking).
TIME_LIMIT_SECONDS = 4.0
# Seconds of a Bubble's new final speech since its last Translation request that request again mid-sentence: the 6 English words
# measured best (prototype/771-asking), as languages share meaning per second (research/scoring-across-languages).
REQUEST_AFTER_SECONDS = 2.5
# How long a Bubble's person pauses, in seconds of speech, for their Bubble to end. Guessed: about twice the pause a
# Saved line is cut at, so breaths usually stay under it and a pause to think goes over it.
BUBBLE_PAUSE_SECONDS = 1.5
# The longest a Bubble runs, in seconds of speech from its first word, before its person's next Live line begins a new
# one. Guessed: the longest Saved line.
LONGEST_BUBBLE_SECONDS = 20.0
# Seconds of speech on a Live line in another language than its voice's open Bubble that begin a new Bubble, so nothing
# shown is taken back; a shorter line joins, a few dropped-in words. Guessed, untested on the Benchmark.
SWITCH_SECONDS = 2.0
# How much more speech, in seconds, is heard after a Bubble ends before its Drowned words are guessed, so the guess
# sees what was said just after it. Guessed.
GUESS_AFTER_SECONDS = 10.0
# How long a guess may take, in seconds on the session's clock, before it is given up, its "…" staying. Guessed:
# nothing waits for a guess, and the prototype's slowest guess took 3.7 s.
GUESS_TIME_LIMIT_SECONDS = 10.0
# The Trace's labels, in the Translation lane, of each Translation request, and of each answer that arrived but showed
# no clause, none being ready, or its Bubble changed, joined into another or emptied first.
TRANSLATION_REQUESTED = "requested"
ANSWER_UNSEEN = "answer unseen"
# The Trace's label, in the Translation lane, of each request to put a Guessed word into a Target language: no
# Translation request.
GUESS_TRANSLATION_REQUESTED = "guess translation requested"


@dataclass(frozen=True)
class BubbleDials:
    """The values Bubbles are made by. A session runs on today's; only a played table may give others, to try them.
    `time_limit`: seconds a Translation request may take; `request_after`: seconds of new final speech that request mid-sentence;
    `pause`: seconds of speech a person pauses for their Bubble to end; `longest`: seconds of speech it runs; `switch`:
    seconds of speech in another language that begin a new Bubble."""

    time_limit: float = TIME_LIMIT_SECONDS
    request_after: float = REQUEST_AFTER_SECONDS
    pause: float = BUBBLE_PAUSE_SECONDS
    longest: float = LONGEST_BUBBLE_SECONDS
    switch: float = SWITCH_SECONDS


# Today's values of every Bubble dial, the ones every session runs on.
TODAYS_BUBBLE_DIALS = BubbleDials()


# How far back the meeting sent with each translation reaches, in seconds on the session's clock. Guessed.
_MEETING_SECONDS = 120.0
# What a word ending a sentence ends with, in the heard words and in any translation of them, in any script: one of
# Unicode's own sentence-ending marks, such as ".", "？" or Khmer's "។", not a hand-made list.
_SENTENCE_END = regex.compile(r"\p{Sentence_Terminal}$")
# The marks shown once where two joined Bubbles' clauses meet, if both give them; never "…", a Drowned word each.
_MARKS = ".,?!。，？！、"


@dataclass(frozen=True, kw_only=True)
class Speech:
    """One stretch of one voice's speech as heard now, on Live line `line`. `voice` is its Voice's number:
    None while unknown, an early guess until `saved`. Its first `final` words are final, the rest may still change; it
    has none once all were taken back. Once `saved`, they never change but for a Drowned word's guess. `said_at` and
    `ends_at` are in seconds on the session's clock, as is each final word's start and end in `final_spans`."""

    line: int
    voice: int | None
    said_at: float
    words: tuple[SaidWord, ...]
    final: int
    saved: bool
    ends_at: float
    final_spans: tuple[tuple[float, float], ...]

    @classmethod
    def ended(cls, line: int) -> "Speech":
        """The Live line `line` ended with no word final, so none of its words shows any more."""
        return cls(line=line, voice=None, said_at=0.0, words=(), final=0, saved=False, ends_at=0.0, final_spans=())


@dataclass(frozen=True)
class GuessedWord:
    """The Drowned word at `place` in the Saved line of Live line `line` is guessed to be `word`."""

    line: int
    place: int
    word: str


@dataclass(frozen=True)
class ClauseNow:
    """One clause a translated Bubble shows: its translation, `text`, as `BubbleNow.translated` shows it, and where each
    word it translates is, `at`, by Live line and place there, in the order said."""

    text: str
    at: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class BubbleNow:
    """One Bubble as it shows now in one Target language; no other Bubble of the session has its `id`. `voice` is None
    until its first Saved line. As heard, `translated` holds the Final words and `partial` the Partial words, in grey. Translated,
    it holds its shown `clauses`, `heard` the words behind them, beneath, and it is `speaking` while more may show; it
    is `not_translated` when no Phone speaks its language. A Drowned word's guess fills its place, changing no word."""

    id: int
    voice: int | None
    translated: tuple[SaidWord, ...]
    partial: tuple[SaidWord, ...]
    heard: tuple[SaidWord, ...]
    speaking: bool
    not_translated: bool = False
    clauses: tuple[ClauseNow, ...] = field(default=(), compare=False)


@dataclass(frozen=True)
class BubbleGone:
    """The Bubble `id` shows no more, as every word it showed was taken back."""

    id: int


@dataclass
class _Shown:
    # One clause shown, never to change but for a Guessed word filling its "…": its words as `said` gives them, its
    # translation, each word's Live line and place there, which a merge keeps, and each guess translated, by place.
    said: tuple[str, ...]
    text: str
    at: tuple[tuple[int, int], ...]
    guessed: dict[int, str] = field(default_factory=dict)


@dataclass
class _Bubble:
    # One Bubble in one Target language. A translation is of its words as `said` gives them, so a Drowned word's guess
    # changes none of them. Translated, its words in none of its `shown` clauses, kept in the order said, are unshown.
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
    def words(self) -> tuple[SaidWord, ...]:
        return tuple(word for line in self.lines.values() for word in line.words)

    @property
    def said(self) -> tuple[str, ...]:
        return tuple(as_translated([word]) for word in self.words)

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
        filled = [_filled(clause, self.words_at(clause.at)) for clause in self.shown]
        translated = tuple(word for words in filled for word in words)
        speaking = self.shown_words < len(self.words) and (not self.done or self.requesting)
        clauses = tuple(
            ClauseNow(as_translated(words), clause.at) for clause, words in zip(self.shown, filled, strict=True)
        )
        return BubbleNow(self.id, self.voice, translated, (), heard, speaking, clauses=clauses)

    def span_of(self, at: tuple[int, int]) -> tuple[float, float] | None:
        """When its word at `at`, a Live line of it and a place in that line, was said, from its start to its end on
        the session's clock; None unless it is final."""
        line, place = at
        spans = self.lines[line].final_spans
        return spans[place] if place < len(spans) else None

    def words_at(self, at: Iterable[tuple[int, int]]) -> tuple[SaidWord, ...]:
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
                return _Unshown(tuple(run), self._said_at(run), True)
        return _Unshown(tuple(run), self._said_at(run), self.done)

    def in_order_said(self, clauses: Iterable["_Shown"]) -> list["_Shown"]:
        """`clauses`, each of its words, in the order said."""
        said = {where: place for place, where in enumerate(self.at)}
        return sorted(clauses, key=lambda clause: said[clause.at[0]])

    def _said_at(self, at: Iterable[tuple[int, int]]) -> tuple[str, ...]:
        return tuple(as_translated([word]) for word in self.words_at(at))


@dataclass(frozen=True)
class _Unshown:
    # A Bubble's first run of words in none of its shown clauses: where each is, as `said` gives them, and whether the
    # run is `finished`, as its Bubble is done or a shown clause follows it, so no more words can join it.
    at: tuple[tuple[int, int], ...]
    said: tuple[str, ...]
    finished: bool


def _joined_clauses(kept: _Bubble, moved: list[_Shown]) -> list[_Shown]:
    """`kept`'s shown clauses and those `moved` in from a Bubble joined into it, word for word in the order said, but
    that where the two meet, a mark doubled across them shows once. A lone mark, and each "…", stays."""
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


def _filled(clause: _Shown, words: tuple[SaidWord, ...]) -> tuple[SaidWord, ...]:
    """`clause`'s translation of `words`, each "…" in it a Drowned word, filled by its Guessed word in the Target
    language once there is one, if the translation keeps exactly one "…" for each Drowned word of `words`."""
    # Otherwise which "…" a guess belongs to is uncertain, so none is filled.
    drowned = [place for place, word in enumerate(words) if isinstance(word, DrownedWord)]
    filling = iter(
        [DrownedWord((), 0.0, clause.guessed.get(place)) for place in drowned] if _drowned_kept(clause, words) else []
    )
    return tuple(
        next(filling, DrownedWord((), 0.0)) if word == DROWNED_WORD else word for word in _translated_words(clause)
    )


def _translated_words(clause: _Shown) -> list[str]:
    """`clause`'s translation, word by word as a reader is shown it, each "…" a word of its own however it is spaced,
    as a language written without spaces sets it against the words beside it."""
    return re.sub(DROWNED_WORD, f" {DROWNED_WORD} ", clause.text).split()


def _drowned_kept(clause: _Shown, words: tuple[SaidWord, ...]) -> bool:
    """Whether `clause`'s translation of `words` keeps exactly one "…" for each of their Drowned words, each one of the
    speech model's timed words."""
    return clause.text.count(DROWNED_WORD) == sum(isinstance(word, DrownedWord) for word in words)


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

    def __init__(self, source: frozenset[str], recorder: Recorder) -> None:
        # The session's Source languages, which later speech is told among.
        self.source = source
        # Each Live line's Bubble's language, by the line's id.
        self._by_line: dict[int, _Told | _Kept] = {}
        self._recorder = recorder

    def of(self, bubble: "_Bubble", last: str | None) -> str | None:
        """The language `bubble` is in, told from its words now unless it is kept; `last` is its voice's last Bubble's,
        which a tie goes to."""
        was = told = self._now(bubble)
        if not isinstance(told, _Kept):
            told = _Told(languages.language_of(as_translated(bubble.words), self.source, last))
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
        words = as_translated(bubble.words)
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
    """What every Target language's Bubbles share: the translator, the session's clock, the dials, where each change is
    shown and where moments are said; every translation out; the ids Bubbles are given; and each Bubble's language."""

    translator: Translator
    clock: Clock
    dials: BubbleDials
    show: Callable[[str, "BubbleNow | BubbleGone"], None]
    recorder: Recorder
    out: set[asyncio.Task[None]]
    ids: Iterator[int]
    languages: _BubbleLanguages


class _Reading(abc.ABC):
    # The Bubbles one kind of reading shows to each Target language in `readers`. How a Bubble shows, and what follows
    # when its speech changes or it ends, is each kind's own.

    def __init__(self, show: Callable[[str, BubbleNow | BubbleGone], None], ids: Iterator[int]) -> None:
        self.readers: tuple[str, ...] = ()
        self.bubbles: dict[int, _Bubble] = {}
        self.by_line: dict[int, _Bubble] = {}
        # Each Live line held back from its voice's open Bubble, being in another language, by id, with that Bubble.
        self.held: dict[int, tuple[_Bubble, Speech]] = {}
        # Every line heard before it began, which it never shows: it shows only speech said from then on.
        self.before: frozenset[int] = frozenset()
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
        """A merge moved speech into `bubble`, which still has words: it shows them."""

    @abc.abstractmethod
    def close(self, bubble: _Bubble) -> None:
        """`bubble` takes no more Live lines."""

    def guessed(self, bubble: _Bubble, places: Iterable[int]) -> None:
        """The Drowned words at `places` among `bubble`'s words were guessed: it shows them."""
        self.heard(bubble)


class _TimedOut:
    """No answer within the time limit."""


class _ReadIn(_Reading):
    # The Bubbles one Target language shows: as heard in it or in a language no Phone speaks, else translated clause
    # by clause, each clause shown once finished and never changed, so a reader never reads an ending later wrong.

    def __init__(self, language: str, sharing: _Sharing) -> None:
        super().__init__(sharing.show, sharing.ids)
        self.readers = (language,)
        self._language = language
        self._translator = sharing.translator
        self._clock = sharing.clock
        self._dials = sharing.dials
        self._recorder = sharing.recorder
        self._out = sharing.out
        self._languages = sharing.languages

    def now(self, bubble: _Bubble) -> BubbleNow:
        if self._as_heard(bubble):
            return bubble.as_heard(self._languages.told(bubble) is None)
        return bubble.in_clauses()

    def heard(self, bubble: _Bubble) -> None:
        if not self._as_heard(bubble):
            self._maybe_request(bubble)
        self.tell(self.now(bubble))

    def again(self, bubble: _Bubble) -> None:
        # Its shown clauses, moved in by the merge, stay; only its words in none of them are asked about.
        if not self._as_heard(bubble):
            bubble.requested, bubble.reached_at_last_request = None, None
            self._maybe_request(bubble)
        self.tell(self.now(bubble))

    def close(self, bubble: _Bubble) -> None:
        shown = self.now(bubble)
        bubble.open = False
        if self._as_heard(bubble):
            return
        self._maybe_request(bubble)
        if self.now(bubble) != shown:
            self.tell(self.now(bubble))

    def _as_heard(self, bubble: _Bubble) -> bool:
        """Whether `bubble` shows as heard: it is in this Target language, or in one no Phone speaks."""
        return self._languages.of(bubble, self._last_language(bubble)) in (self._language, None)

    def _last_language(self, bubble: _Bubble) -> str | None:
        """The language its voice's last Bubble before `bubble` is in, None with none or no voice known."""
        before = [other for other in self.bubbles.values() if other.speaker == bubble.speaker and other is not bubble]
        if not before or bubble.speaker is None:
            return None
        return self._languages.told(max(before, key=lambda other: other.said_at))

    def keep_languages(self) -> None:
        """Every Bubble begun so far keeps the language it is in now, whatever is said in it later."""
        for bubble in self.bubbles.values():
            self._languages.keep(bubble, self._last_language(bubble))

    def guessed(self, bubble: _Bubble, places: Iterable[int]) -> None:
        if self._as_heard(bubble):
            self.tell(self.now(bubble))
            return
        # A guess is put into the Target language only where it is certain which "…" of a shown clause is its own.
        guessed = {bubble.at[place] for place in places}
        for clause in bubble.shown:
            words = bubble.words_at(clause.at)
            if _drowned_kept(clause, words):
                for place, at in enumerate(clause.at):
                    if at in guessed:
                        self._request_guess_translation(
                            clause, GuessToTranslate(words, place, clause.text, self._language)
                        )

    def _request_guess_translation(self, clause: _Shown, request: GuessToTranslate) -> None:
        translating = asyncio.create_task(self._guess_translated(clause, request))
        self._out.add(translating)
        translating.add_done_callback(lambda done: _answered(self._out, done))

    async def _guess_translated(self, clause: _Shown, request: GuessToTranslate) -> None:
        answer = _within(self._clock, GUESS_TIME_LIMIT_SECONDS, self._translator.translate_guess(request))
        translated = await (self._said_guess_translation(request, answer) if self._recorder.keeps else answer)
        if isinstance(translated, _TimedOut) or translated is None:
            return
        clause.guessed[request.place] = translated.word
        # A merge may have moved the clause into another Bubble since it was asked about.
        line, _ = clause.at[request.place]
        if (holding := self.by_line.get(line)) is not None and self.bubbles.get(holding.id) is holding:
            self.tell(self.now(holding))

    async def _said_guess_translation(
        self, request: GuessToTranslate, answer: Awaitable[TranslatedGuess | _TimedOut | None]
    ) -> TranslatedGuess | _TimedOut | None:
        # `answer`, awaited, with what was asked said before it and what came back said after.
        guessed = request.speech[request.place]
        assert isinstance(guessed, DrownedWord), "only a Guessed word is put into a Target language"
        shown = f'"[{guessed.guess}]" of "{as_translated(request.speech)}"'
        self._recorder.said(
            Saying(
                "Translation",
                None,
                GUESS_TRANSLATION_REQUESTED,
                f"Asked the translator for {request.target_language} of the guess {shown}, its clause shown as "
                f'"{request.translated}".',
            )
        )
        translated = await answer
        if isinstance(translated, _TimedOut):
            label = "no guess translation"
            said = f"No {request.target_language} for the guess {shown}: it timed out at {GUESS_TIME_LIMIT_SECONDS} s; "
            said += "its … stays."
        elif translated is None:
            label = "no guess translation"
            said = f"No {request.target_language} for the guess {shown}, as when the translator fails or refuses; "
            said += "its … stays."
        else:
            label = "guess translated"
            said = f'Put the guess {shown} into {request.target_language}: "{translated.word}".'
        self._recorder.said(Saying("Translation", None, label, said))
        return translated

    def _maybe_request(self, bubble: _Bubble) -> None:
        # Asked when its unshown words end a sentence, enough new final speech arrived, or no more can join them; never
        # while a request is out, nor again for what was last requested, even when that request failed.
        unshown = bubble.unshown()
        if not unshown.at or bubble.requesting or unshown == bubble.requested:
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
            or (since is not None and reached is not None and reached - since >= self._dials.request_after)
        ):
            bubble.reached_at_last_request = reached
            self._request(bubble, unshown)

    def _request(self, bubble: _Bubble, unshown: _Unshown) -> None:
        bubble.requesting, bubble.requested = True, unshown
        meeting = [
            (
                other.said_at,
                MeetingLine(other.speaker, other.words, as_translated(self.now(other).translated)),
            )
            for other in self.bubbles.values()
            if other is not bubble and other.said_at >= bubble.said_at - _MEETING_SECONDS
        ]
        shown = bubble.in_clauses()
        if bubble.shown:
            meeting.append((bubble.said_at, MeetingLine(bubble.speaker, shown.heard, as_translated(shown.translated))))
        meeting.sort(key=lambda said: said[0])
        # Its language is kept from now on, for every reader, as a translation of it never changes.
        source = self._languages.told(bubble)
        assert source is not None, "speech in a language no Phone speaks is never translated"
        self._languages.keep(bubble, self._last_language(bubble))
        request = ToTranslate(
            bubble.words_at(unshown.at),
            source,
            self._language,
            tuple(line for _, line in meeting),
            unshown.finished,
        )
        translating = asyncio.create_task(self._translated(bubble, request, unshown, as_translated(shown.translated)))
        self._out.add(translating)
        translating.add_done_callback(lambda done: _answered(self._out, done))

    async def _translated(self, bubble: _Bubble, request: ToTranslate, unshown: _Unshown, showing: str) -> None:
        translation = await self._answer(request, showing)
        bubble.requesting = False
        # A Bubble no longer read shows nothing; nor does one that ended, its answer unseen.
        if not self.readers:
            return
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
        clauses = _repeats_merged(_clauses_read(translation.clauses, len(words), requested.finished))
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
                    f'Never shown: "{translation.text}", for "{as_translated(request.speech)}", as none of its clauses '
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
                    f'Asked the translator for {request.target_language} of "{as_translated(request.speech)}"{after}.',
                )
            )
        answer = await _within(self._clock, self._dials.time_limit, self._translator.translate(request))
        timed_out = isinstance(answer, _TimedOut)
        translation = None if isinstance(answer, _TimedOut) else answer
        if sent is not None:
            speech = as_translated(request.speech)
            took = (self._clock.now() - sent).total_seconds()
            limit_said = f"the time limit of {self._dials.time_limit} s"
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


def _repeats_merged(clauses: list[Clause]) -> list[Clause]:
    """`clauses`, each run of neighbours whose translations repeat each other made one clause covering their words, with
    the longer translation."""
    merged: list[Clause] = []
    for clause in clauses:
        if merged and _repeats(merged[-1].text, clause.text):
            longer = clause.text if len(_plain(clause.text)) >= len(_plain(merged[-1].text)) else merged[-1].text
            merged[-1] = Clause(clause.last_word, longer)
        else:
            merged.append(clause)
    return merged


def _repeats(one: str, other: str) -> bool:
    """Whether two clauses' translations say much the same: the same, one inside the other, or mostly the same letter
    pairs."""
    a, b = _plain(one), _plain(other)
    if not a or not b:
        return False
    # The measure, and its 3 letters and 0.6, are those that cut shown repeats from 18.6 to 1.1 per 100 clauses in the
    # prototype's runs.
    if a == b or (min(len(a), len(b)) >= 3 and (a in b or b in a)):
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
    return 2 * shared / (len(pairs_a) + len(pairs_b)) >= 0.6


def _plain(korean: str) -> str:
    return "".join(letter for letter in korean if letter.isalnum())


class _Guessing(_Reading):
    # The Bubbles as heard, shown to nobody, whose Drowned words are guessed. Each Live line is asked about once at
    # most, but a Bubble a merge made is asked again with the words it holds then.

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
        self._guess_requested: set[int] = set()

    def now(self, bubble: _Bubble) -> BubbleNow:
        return bubble.as_heard(False)

    def heard(self, bubble: _Bubble) -> None:
        pass

    def again(self, bubble: _Bubble) -> None:
        pass

    def close(self, bubble: _Bubble) -> None:
        bubble.open = False

    def guess(self, heard_to: float) -> None:
        # Each done Bubble with a "…" not yet asked about is guessed once GUESS_AFTER_SECONDS more have been heard;
        # `heard_to` is without end once everything has been heard.
        for bubble in self.bubbles.values():
            lines = {line.line for line in bubble.lines.values() for word in line.words if _unguessed(word)}
            if lines - self._guess_requested and bubble.done and heard_to - bubble.ends_at >= GUESS_AFTER_SECONDS:
                self._guess_requested |= lines
                self._request_guess(bubble)

    def _request_guess(self, bubble: _Bubble) -> None:
        places = [
            (line.line, place)
            for line in bubble.lines.values()
            for place, word in enumerate(line.words)
            if _unguessed(word)
        ]
        others = sorted((other for other in self.bubbles.values() if other is not bubble), key=lambda o: o.said_at)
        request = ToGuess(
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
        guessing = asyncio.create_task(self._guessed_in(request, tuple(places)))
        self._out.add(guessing)
        guessing.add_done_callback(lambda done: _answered(self._out, done))

    async def _guessed_in(self, request: ToGuess, places: tuple[tuple[int, int], ...]) -> None:
        # The guess is said only if the Recorder keeps moments, as saying it costs time.
        answer = _within(self._clock, GUESS_TIME_LIMIT_SECONDS, self._translator.guess(request))
        guess = await (self._said_guess(request, answer) if self._recorder.keeps else answer)
        if isinstance(guess, _TimedOut) or guess is None:
            return
        if guesses := _guessing(guess, places):
            self._guessed(guesses)

    async def _said_guess(
        self, request: ToGuess, answer: Awaitable[Guess | _TimedOut | None]
    ) -> Guess | _TimedOut | None:
        # `answer`, awaited, with what was asked said before it and what came back said after.
        shown = as_translated(request.speech)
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
    at a time, a failed or late translation showing nothing. Its Drowned words are guessed once it ends; each guess is
    told to `guessed` before it shows. Every request of the translator and its answer is told to `recorder`."""

    def __init__(
        self,
        translator: Translator,
        clock: Clock,
        dials: BubbleDials,
        show: Callable[[str, BubbleNow | BubbleGone], None],
        recorder: Recorder,
        source_languages: frozenset[str],
        guessed: Callable[[tuple[GuessedWord, ...]], None],
    ) -> None:
        self._dials = dials
        # Each Target language read, with its own Bubbles.
        self._read_in: dict[str, _ReadIn] = {}
        # Every translation and guess asked for and not yet answered, and every one that failed, to fail whoever waits
        # for them.
        self._out: set[asyncio.Task[None]] = set()
        self._sharing = _Sharing(
            translator,
            clock,
            dials,
            show,
            recorder,
            self._out,
            itertools.count(),
            _BubbleLanguages(source_languages, recorder),
        )
        self._told_guessed = guessed
        self._guessing = _Guessing(translator, clock, recorder, self._out, self._guessed)

    def read_in(self, languages: frozenset[str]) -> None:
        """From now on, Bubbles show in each of `languages`, every Target language read, and in no other, one newly read
        showing only speech begun from now on: as heard in it, and translated into it from each other Source language."""
        # In one order every time, so the same session asks for the same translations in the same order.
        read_in = {
            language: self._read_in.get(language) or self._newly_read(language) for language in sorted(languages)
        }
        # One no longer read shows nothing more, even once a translation out for it answers.
        for language, reading in self._read_in.items():
            if language not in read_in:
                reading.readers = ()
        self._read_in = read_in

    def _newly_read(self, language: str) -> "_ReadIn":
        reading = _ReadIn(language, self._sharing)
        reading.before = frozenset(self._guessing.by_line)
        return reading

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
            for reading in self._readings():
                self._heard_in(reading, changed)
        for reading in self._readings():
            for bubble in reading.bubbles.values():
                # A line held back for it is its person still talking.
                held = [speech.ends_at for holder, speech in reading.held.values() if holder is bubble]
                if bubble.open and heard_to - max([bubble.ends_at, *held]) >= self._dials.pause:
                    reading.close(bubble)
        self._guessing.guess(heard_to)

    def merged(self, was: int, voice: int) -> dict[str, list[int]]:
        """The Voice `was` is `voice` from now on, and its Bubbles are rebuilt as if the two had always been one, but
        that every clause already shown stays. Answers with the id of each Bubble made one, by Target language."""
        changed: dict[str, list[int]] = {}
        for reading in self._readings():
            merging = {bubble.id for bubble in reading.bubbles.values() if bubble.speaker == was}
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
            for bubble in self._made_one(reading, voice, merging):
                for reader in reading.readers:
                    changed.setdefault(reader, []).append(bubble.id)
        return changed

    def _made_one(self, reading: _Reading, voice: int, merging: set[int]) -> list[_Bubble]:
        """In `reading`, each Bubble of `voice` within the dials' pause and longest length of another, one of the two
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
        reading = next((reading for reading in self._readings() if language in reading.readers), None)
        assert reading is not None, f"{language} is shown only once read_in has read it"
        return tuple(reading.now(bubble) for bubble in reading.bubbles.values())

    def heard_everything(self) -> None:
        """No more speech will be heard: every Bubble takes no more, and each whose words are all saved has the rest of
        its words translated, as none of them can change any more."""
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
        return [*self._read_in.values(), self._guessing]

    def _guessed(self, words: tuple[GuessedWord, ...]) -> None:
        # Told first, so its Saved line changes before its Bubble does. A translation isn't asked again, as the words it
        # translates are unchanged.
        self._told_guessed(words)
        for reading in self._readings():
            changed: dict[int, tuple[_Bubble, list[int]]] = {}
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
                lines = list(bubble.lines.values())
                before = sum(len(line.words) for line in lines[: lines.index(bubble.lines[each.line])])
                changed.setdefault(bubble.id, (bubble, []))[1].append(before + each.place)
            for bubble, places in changed.values():
                reading.guessed(bubble, places)

    def _switched(self, bubble: _Bubble, changed: Speech) -> bool:
        """Whether the Live line `changed`, not yet in `bubble`, its voice's open Bubble, is in another language than
        it, a tie going to the Bubble's."""
        source = self._sharing.languages.source
        language = languages.language_of(as_translated(bubble.words), source, None)
        return languages.language_of(as_translated(changed.words), source, language) != language

    def _heard_in(self, reading: _Reading, changed: Speech) -> None:
        bubble = reading.by_line.get(changed.line)
        if bubble is None:
            reading.held.pop(changed.line, None)
            if not changed.words or changed.line in reading.before:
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
                changed.said_at - bubble.ends_at >= self._dials.pause
                or changed.said_at - bubble.said_at > self._dials.longest
            ):
                reading.close(bubble)
                bubble = None
            if bubble is not None and self._switched(bubble, changed):
                # Held back while it may yet be a few dropped-in words: it joins once saved short, or once its words
                # turn out in the Bubble's language; past the switch dial it begins a Bubble of its own.
                if changed.ends_at - changed.said_at <= self._dials.switch and not changed.saved:
                    reading.held[changed.line] = (bubble, changed)
                    return
                if changed.ends_at - changed.said_at > self._dials.switch:
                    reading.close(bubble)
                    bubble = None
            bubble = bubble or _Bubble(next(reading.ids), changed.said_at)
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
