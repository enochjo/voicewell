"""Every Measure the Bench scores a Test clip on, and a clip's, a Scenario's and a run's results. A Measure's one entry
here, figured from a clip's raw counts and timings, adds it to every result and the summary."""

import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from voicewell.bench.scoring.scoring import ClipScore
from voicewell.bench.hearings import AsHeard, Translating
from voicewell.bench.scoring.translation_closeness import Scored, Translated, Unanswered
from voicewell.bench.scoring.understanding import BestCase, Understanding, Unscored
from voicewell.hearing import HeardWith


@dataclass(frozen=True)
class ClipResult:
    """One Test clip played and scored: the record every Measure is read from. Its reader is scored within its
    translation, when that is Translated."""

    name: str
    score: ClipScore
    largest_place_gap_samples: int
    place_gap_warning: bool
    card: str
    translation: AsHeard | Translated | Unanswered

    @property
    def measures(self) -> dict["Measure", float | None]:
        """Each Measure of the clip, by its translation, and its figure, None when the clip has none."""
        measures: tuple[Measure, ...]
        match self.translation:
            case AsHeard():
                measures = MEASURES
            case Translated() | Unanswered():
                measures = TRANSLATED_MEASURES
        return {measure: measure.read(self) for measure in measures}

    @property
    def counts(self) -> dict[str, int | None]:
        """Every word and line count its Measures are figured from, by its field in the results, None when the clip
        has none."""
        return {count: read(self) for measure in self.measures for count, read in measure.counts.items()}

    def __getitem__(self, measure: "Measure") -> float | None:
        return measure.read(self)


@dataclass(frozen=True)
class Unmarked:
    """Shown beside the headline, with no limit, `phrase` after the figure."""

    phrase: str


@dataclass(frozen=True)
class InASentence:
    """Said in a sentence of its own, the figure in place of the `sentence`'s {}."""

    sentence: str


@dataclass(frozen=True)
class Limit:
    """A limit on a Measure, passed or broken Scenario by Scenario, with no verdict across them:
    passed by a figure at most `most`, or only under it."""

    most: float
    passed: Literal["at most", "under"]

    def passed_by(self, value: float) -> bool:
        """Whether `value` keeps within the limit."""
        match self.passed:
            case "at most":
                return value <= self.most
            case "under":
                return value < self.most

    def allows(self, figure: str) -> str:
        """What the limit allows, `figure` being the limit as its Measure writes it."""
        match self.passed:
            case "at most":
                return f"the limit allows {figure}"
            case "under":
                return f"the limit allows under {figure}"


def figured(figure: str, value: float | None) -> str:
    """`value` written as `figure` says, or a dash for a figure no clip has."""
    return "—" if value is None else figure.format(value)


@dataclass(frozen=True, eq=False)
class Measure:
    """One thing the Bench scores a Test clip on; `name` is its field in a clip's and a Scenario's results."""

    name: str
    figure: str
    shown: InASentence | Unmarked
    read: Callable[[ClipResult], float | None]
    counts: Mapping[str, Callable[[ClipResult], int | None]] = field(default_factory=dict)

    def said(self, value: float | None) -> str:
        """`value` as the summary says it, a dash for a figure no clip has."""
        match self.shown:
            case InASentence(sentence):
                return sentence.format(figured(self.figure, value))
            case Unmarked(phrase):
                return f"{figured(self.figure, value)} {phrase}"

    def said_with_its_limit(self, value: float | None) -> str:
        """`value` said, and, for a Measure held to a limit, what the limit allows and whether `value` passed it."""
        return self.said(value)


@dataclass(frozen=True, eq=False, kw_only=True)
class HeldMeasure(Measure):
    """A Measure held to its `limit`."""

    limit: Limit

    def said_with_its_limit(self, value: float | None) -> str:
        allows = self.limit.allows(figured(self.figure, self.limit.most))
        if value is None:
            return f"{self.said(value)}; {allows}"
        return f"{self.said(value)}; {allows}: {self.limit_mark(value)}"

    def limit_mark(self, value: float) -> str:
        """ "passed" or "broken", as `value` keeps within the limit or not."""
        return "passed" if self.limit.passed_by(value) else "broken"


def _of_words_said(words: Callable[[ClipScore], int]) -> Callable[[ClipResult], float]:
    return lambda clip: words(clip.score) / clip.score.words_said


def _share(count: int, out_of: int) -> float | None:
    return count / out_of if out_of else None


def _per_100(count: int, out_of: int) -> float | None:
    return 100 * count / out_of if out_of else None


def _typical(seconds: Sequence[float]) -> float | None:
    return float(np.median(seconds)) if seconds else None


# The slowest one word in ten, as the summary says it.
_SLOWEST_PERCENTILE = 90


def _slowest(seconds: Sequence[float]) -> float | None:
    return float(np.percentile(seconds, _SLOWEST_PERCENTILE)) if seconds else None


def _erasure(shown: ClipScore) -> float | None:
    return _share(shown.erased_words, shown.final_words)


def _guessed_wrong_words(score: ClipScore) -> int:
    return score.guessed_words - score.guessed_right_words


_SHARE = "{:.1%}"
_SECONDS = "{:.2f} s"
HEADLINE = Measure(
    "tcpwer",
    _SHARE,
    InASentence("{} of words wrong"),
    _of_words_said(lambda score: score.wrong_words),
    counts={"wrong_words": lambda clip: clip.score.wrong_words},
)
# The limits, in seconds after a word is said, in hearing's own language.
FIRST_SHOWN_SECONDS_ALLOWED = 1
FIRST_SHOWN_TYPICAL = HeldMeasure(
    "first_shown_typical_s",
    _SECONDS,
    InASentence("Phones first showed words typically {} after they were said"),
    lambda clip: _typical(clip.score.firsts),
    limit=Limit(FIRST_SHOWN_SECONDS_ALLOWED, "at most"),
)
FIRST_SHOWN_SLOWEST = HeldMeasure(
    "first_shown_slowest_s",
    _SECONDS,
    InASentence("Phones first showed the slowest one word in ten {} after it was said"),
    lambda clip: _slowest(clip.score.firsts),
    limit=Limit(FIRST_SHOWN_SECONDS_ALLOWED, "at most"),
)
FINAL_SECONDS_ALLOWED = 3
FINAL_TYPICAL = HeldMeasure(
    "final_typical_s",
    _SECONDS,
    InASentence("Phones showed words final typically {} after they were said"),
    lambda clip: _typical(clip.score.finals),
    limit=Limit(FINAL_SECONDS_ALLOWED, "at most"),
)
FINAL_SLOWEST = HeldMeasure(
    "final_slowest_s",
    _SECONDS,
    InASentence("Phones showed the slowest one word in ten final {} after it was said"),
    lambda clip: _slowest(clip.score.finals),
    limit=Limit(FINAL_SECONDS_ALLOWED, "at most"),
)
# The limit, in shown words taken back for each final word.
ERASURE_ALLOWED = 0.2
ERASURE = HeldMeasure(
    "erasure",
    "{:.2f}",
    InASentence("Phones took back {} shown words for each final word"),
    lambda clip: _erasure(clip.score),
    counts={"erased_words": lambda clip: clip.score.erased_words, "saved_words": lambda clip: clip.score.final_words},
    limit=Limit(ERASURE_ALLOWED, "under"),
)
# In the order results hold them and the summary says them: what was heard, shown to every reader alike.
_HEARD_MEASURES = (
    HEADLINE,
    # Can come out a little above the exact tcORC-WER, never below.
    Measure(
        "greedy_tcorc_wer",
        _SHARE,
        Unmarked("wrong whoever said them (greedy tcORC-WER)"),
        _of_words_said(lambda score: score.wrong_words_whoever_said_them),
    ),
    Measure(
        "wrong_person",
        _SHARE,
        Unmarked("credited to the wrong person"),
        lambda clip: (
            clip.score.wrong_words / clip.score.words_said
            - clip.score.wrong_words_whoever_said_them / clip.score.words_said
        ),
    ),
    Measure(
        "missed",
        _SHARE,
        Unmarked("missed"),
        _of_words_said(lambda score: score.missed_words),
        counts={"missed_words": lambda clip: clip.score.missed_words},
    ),
    # Overheard copies are counted within the extra words.
    Measure(
        "extra",
        _SHARE,
        Unmarked("extra"),
        _of_words_said(lambda score: score.extra_words),
        counts={"extra_words": lambda clip: clip.score.extra_words},
    ),
    Measure(
        "misheard",
        _SHARE,
        Unmarked("misheard"),
        _of_words_said(lambda score: score.misheard_words),
        counts={"misheard_words": lambda clip: clip.score.misheard_words},
    ),
    # Of the misheard words, those shown as heard, not guessed: a wrong word that looks sure.
    Measure(
        "misheard_as_heard",
        _SHARE,
        Unmarked("misheard and shown as heard, not guessed"),
        _of_words_said(lambda score: score.misheard_as_heard_words),
        counts={"misheard_as_heard_words": lambda clip: clip.score.misheard_as_heard_words},
    ),
    Measure(
        "overheard_copies",
        _SHARE,
        Unmarked("Overheard copies"),
        _of_words_said(lambda score: score.overheard_copy_words),
        counts={"overheard_copy_words": lambda clip: clip.score.overheard_copy_words},
    ),
    Measure(
        "short_reply_credit",
        _SHARE,
        Unmarked("of short replies credited to their speaker's voice"),
        lambda clip: _share(clip.score.short_replies_credited, clip.score.short_replies),
        counts={
            "short_replies": lambda clip: clip.score.short_replies,
            "short_replies_credited": lambda clip: clip.score.short_replies_credited,
        },
    ),
    Measure(
        "voice_changes_per_100_lines",
        "{:.1f}",
        Unmarked("shown lines' voice changes per 100 Saved lines"),
        lambda clip: _per_100(clip.score.voice_changes, clip.score.saved_lines),
        counts={
            "voice_changes": lambda clip: clip.score.voice_changes,
            "saved_lines": lambda clip: clip.score.saved_lines,
        },
    ),
    Measure(
        "last_voice_change_s",
        _SECONDS,
        Unmarked("from a line first shown to its last voice change"),
        lambda clip: clip.score.last_voice_change_s,
    ),
    Measure(
        "corrected_lines_per_100_lines",
        "{:.1f}",
        Unmarked("Saved lines renamed by a join of two voices per 100 Saved lines"),
        lambda clip: _per_100(clip.score.corrected_lines, clip.score.saved_lines),
        counts={"corrected_lines": lambda clip: clip.score.corrected_lines},
    ),
    Measure(
        "corrected_words_per_100_words",
        "{:.1f}",
        Unmarked("words renamed by a join of two voices per 100 saved words"),
        lambda clip: _per_100(clip.score.corrected_words, clip.score.final_words),
        counts={"corrected_words": lambda clip: clip.score.corrected_words},
    ),
    Measure(
        "correction_typical_s",
        _SECONDS,
        Unmarked("from a line said to its renaming by a join, typically"),
        lambda clip: _typical(clip.score.correction_waits),
    ),
    Measure(
        "correction_slowest_s",
        _SECONDS,
        Unmarked("from a line said to its renaming by a join, at the slowest"),
        lambda clip: max(clip.score.correction_waits, default=None),
    ),
    # Right: the word said there, by the person whose voice it shows in.
    Measure(
        "guessed_right",
        _SHARE,
        Unmarked("of Guessed words right"),
        lambda clip: _share(clip.score.guessed_right_words, clip.score.guessed_words),
        counts={
            "guessed_words": lambda clip: clip.score.guessed_words,
            "guessed_right_words": lambda clip: clip.score.guessed_right_words,
        },
    ),
    # A wrong guess is a misheard or an extra word, shown marked as a guess.
    Measure(
        "guessed_wrong",
        _SHARE,
        Unmarked("Guessed words wrong, of words said"),
        _of_words_said(_guessed_wrong_words),
        counts={"guessed_wrong_words": lambda clip: _guessed_wrong_words(clip.score)},
    ),
)
# A reader of the spoken language is also held to how soon and how steadily words showed.
MEASURES = (
    *_HEARD_MEASURES,
    FIRST_SHOWN_TYPICAL,
    FIRST_SHOWN_SLOWEST,
    FINAL_TYPICAL,
    FINAL_SLOWEST,
    ERASURE,
)
# How close the whole system's live translation came to the reference translation.
TRANSLATION_CLOSENESS = Measure(
    "translation_closeness",
    "{:.1f}",
    Unmarked("Translation closeness (chrF, out of 100) to Opus's Korean of the Answer key"),
    lambda clip: _score(clip, lambda translated: translated.closeness),
)
# The best live translation can expect.
TRANSLATION_CEILING = Measure(
    "translation_ceiling",
    "{:.1f}",
    Unmarked("all-at-once ceiling (chrF, out of 100): Haiku's Korean of the Answer key translated all at once"),
    lambda clip: _score(clip, lambda translated: translated.ceiling),
)
# The whole system's closeness below it is what hearing loses; it below the ceiling, what translating live loses.
TRANSLATION_TRUE_WORDS = Measure(
    "translation_true_words",
    "{:.1f}",
    Unmarked("live translation of the true words (chrF, out of 100): Haiku's Korean of the Answer key played live"),
    lambda clip: _score(clip, lambda translated: translated.true_words),
)


def _score(clip: ClipResult, read: Callable[[Translated], Scored | Unscored]) -> float | None:
    match clip.translation:
        case Translated():
            match read(clip.translation):
                case Scored(points):
                    return points
                case Unscored():
                    return None
        case AsHeard() | Unanswered():
            return None


def _of_translated[T: float | None](read: Callable[[Translated], T]) -> Callable[[ClipResult], T | None]:
    """A clip's figure read from its translation, None unless it is Translated."""

    def figure(clip: ClipResult) -> T | None:
        match clip.translation:
            case Translated():
                return read(clip.translation)
            case AsHeard() | Unanswered():
                return None

    return figure


# Reported, not limited: the "before" each way of asking Haiku is compared with.
TRANSLATION_ASKS = (
    Measure(
        "translation_asks_per_minute",
        "{:.1f}",
        Unmarked("Translation asks per minute of speech"),
        _of_translated(lambda translated: _per_minute(translated.asks, translated.speech_seconds)),
        counts={"translation_asks": _of_translated(lambda translated: translated.asks)},
    ),
    Measure(
        "unseen_answers",
        _SHARE,
        Unmarked("of Translation asks answered but never shown, as their words changed first"),
        _of_translated(lambda translated: _share(translated.unseen, translated.asks)),
        counts={"unseen_answers": _of_translated(lambda translated: translated.unseen)},
    ),
    Measure(
        "haiku_cents_per_hour",
        "{:.1f}",
        Unmarked("US cents an hour of speech paid to Haiku, translating and guessing"),
        _of_translated(lambda translated: 3600 * translated.cents / translated.speech_seconds),
    ),
)


def _understanding[T: float | None](
    of: Callable[[Translated], Understanding | Unscored], read: Callable[[Understanding], T]
) -> Callable[[ClipResult], T | None]:
    """A clip's figure read from how a reader understood it, None unless it is Translated and judged."""

    def figure(translated: Translated) -> T | None:
        match of(translated):
            case Understanding() as understood:
                return read(understood)
            case Unscored():
                return None

    return _of_translated(figure)


def _clauses_per_100(count: Callable[[Understanding], int]) -> Callable[[Understanding], float | None]:
    return lambda understood: _per_100(count(understood), understood.clauses)


# The limits on Understood at, in seconds after a clause is said, and on Misleading shown, in clauses per 100: the
# owner's choice, decided 12 Dec 2026.
UNDERSTOOD_TYPICAL_SECONDS_ALLOWED = 3
UNDERSTOOD_SLOWEST_SECONDS_ALLOWED = 6
MISLEADING_ALLOWED = 5


def _meaning_measures(
    of: Callable[[Translated], Understanding | Unscored], prefix: str, whose: str, limits: Mapping[str, Limit]
) -> tuple[Measure, ...]:
    """The meaning Measures of a reader, `whose`, read by `of`, each named after `prefix`; one named in `limits` is
    said in a sentence and held to its limit, the rest shown beside the headline."""
    # Each: its name, its figure, the sentence it is said in when held, and the phrase it is shown with when not.
    entries: tuple[tuple[str, str, str, str, Callable[[Understanding], float | None]], ...] = (
        (
            "understood_typical_s",
            _SECONDS,
            "{whose} understood clauses typically {{}} after they were said (Understood at)",
            "from a clause said to {whose} understanding it, typically (Understood at)",
            lambda understood: _typical(understood.understood_after),
        ),
        (
            "understood_slowest_s",
            _SECONDS,
            "{whose} understood the slowest one clause in ten {{}} after it was said (Understood at)",
            "from a clause said to {whose} understanding it, the slowest one in ten (Understood at)",
            lambda understood: _slowest(understood.understood_after),
        ),
        (
            "lost_per_100_clauses",
            "{:.1f}",
            "",
            "clauses lost per 100: never understood by {whose}, as the final translation doesn't say them",
            _clauses_per_100(lambda understood: understood.lost),
        ),
        (
            "wrong_per_100_clauses",
            "{:.1f}",
            "",
            "clauses wrong per 100: never understood by {whose}, as the final translation says them wrong",
            _clauses_per_100(lambda understood: understood.wrong),
        ),
        (
            "misleading_per_100_clauses",
            "{:.1f}",
            "{whose} were at some moment misled by {{}} clauses in 100 (Misleading shown)",
            "clauses per 100 that at some moment misled {whose} (Misleading shown)",
            _clauses_per_100(lambda understood: understood.misled),
        ),
        (
            "misleading_put_right_per_100_clauses",
            "{:.1f}",
            "",
            "clauses per 100 that misled {whose} and were later put right (of Misleading shown)",
            _clauses_per_100(lambda understood: len(understood.misled_for)),
        ),
        (
            "misled_for_typical_s",
            _SECONDS,
            "",
            "from a clause first misleading {whose} to its being put right, typically (Misled for)",
            lambda understood: _typical(understood.misled_for),
        ),
        (
            "reworded_per_100_clauses",
            "{:.1f}",
            "",
            "changes per 100 clauses to Korean {whose} saw, once they had understood it, changing no answer (Rewording)",
            _clauses_per_100(lambda understood: understood.reworded),
        ),
        (
            "invented_per_100_clauses",
            "{:.1f}",
            "",
            "things invented per 100 clauses: told {whose} by the final translation, but never said",
            _clauses_per_100(lambda understood: understood.invented),
        ),
    )
    measures: list[Measure] = []
    for name, figure, sentence, phrase, read in entries:
        if name in limits:
            shown = InASentence(sentence.format(whose=whose))
            measures.append(HeldMeasure(prefix + name, figure, shown, _understanding(of, read), limit=limits[name]))
        else:
            measures.append(
                Measure(prefix + name, figure, Unmarked(phrase.format(whose=whose)), _understanding(of, read))
            )
    return tuple(measures)


# Judged as the whole system played; limited, as for the reader the limits are on meaning, clause by clause.
UNDERSTANDING_MEASURES = _meaning_measures(
    lambda translated: translated.understood,
    "",
    "readers",
    {
        "understood_typical_s": Limit(UNDERSTOOD_TYPICAL_SECONDS_ALLOWED, "at most"),
        "understood_slowest_s": Limit(UNDERSTOOD_SLOWEST_SECONDS_ALLOWED, "at most"),
        "misleading_per_100_clauses": Limit(MISLEADING_ALLOWED, "under"),
    },
)
# The same of the true words translated live, reported, so hearing's loss is kept apart from translating's.
TRUE_WORDS_UNDERSTANDING_MEASURES = _meaning_measures(
    lambda translated: translated.true_words_understood, "true_words_", "readers of the true words translated live", {}
)


def _per_minute(count: int, seconds: float) -> float | None:
    return 60 * count / seconds if seconds else None


def _best_case(count: Callable[[BestCase], int]) -> Callable[[ClipResult], float | None]:
    """A clip's best-case figure per 100 clauses, None unless it is Translated and its best case judged."""

    def figure(translated: Translated) -> float | None:
        match translated.best_case:
            case BestCase() as best:
                return _per_100(count(best), best.clauses)
            case Unscored():
                return None

    return _of_translated(figure)


# Reported, not limited, each beside the readers' own, so it is read against what's achievable.
_BEST_CASE = "in the best case: Opus's Korean of the Answer key all at once, judged the same way"
BEST_CASE_MEASURES = (
    Measure(
        "best_case_lost_per_100_clauses",
        "{:.1f}",
        Unmarked(f"clauses lost per 100 {_BEST_CASE}"),
        _best_case(lambda best: best.lost),
    ),
    Measure(
        "best_case_wrong_per_100_clauses",
        "{:.1f}",
        Unmarked(f"clauses wrong per 100 {_BEST_CASE}"),
        _best_case(lambda best: best.wrong),
    ),
    Measure(
        "best_case_invented_per_100_clauses",
        "{:.1f}",
        Unmarked(f"things invented per 100 clauses {_BEST_CASE}"),
        _best_case(lambda best: best.invented),
    ),
)


def _beside_their_best_cases(measures: Sequence[Measure]) -> tuple[Measure, ...]:
    """`measures`, each with a best case followed by it."""
    best_cases = {measure.name.removeprefix("best_case_"): measure for measure in BEST_CASE_MEASURES}
    return tuple(
        shown
        for measure in measures
        for shown in (measure, *((best_cases[measure.name],) if measure.name in best_cases else ()))
    )


# A reader in translation is held to meaning alone, never to how soon or how steadily words showed.
TRANSLATED_MEASURES = (
    *_HEARD_MEASURES,
    TRANSLATION_CLOSENESS,
    TRANSLATION_TRUE_WORDS,
    TRANSLATION_CEILING,
    *TRANSLATION_ASKS,
    *_beside_their_best_cases(UNDERSTANDING_MEASURES),
    *TRUE_WORDS_UNDERSTANDING_MEASURES,
)


def measures_of(reading: AsHeard | Translating) -> tuple[Measure, ...]:
    """Every Measure of a run read as `reading` says."""
    match reading:
        case AsHeard():
            return MEASURES
        case Translating():
            return TRANSLATED_MEASURES


def unmarked(measures: Sequence[Measure]) -> tuple[Measure, ...]:
    """Those of `measures` shown beside the headline, in their order."""
    return tuple(measure for measure in measures if isinstance(measure.shown, Unmarked))


def held_to_a_limit(measures: Sequence[Measure]) -> tuple[HeldMeasure, ...]:
    """Those of `measures` held to a limit, in their order."""
    return tuple(measure for measure in measures if isinstance(measure, HeldMeasure))


@dataclass(frozen=True)
class NamesFound:
    """How a run's voices were named, its Test clips being one Group's sessions in the order played: Named right over
    the words of people from an earlier clip, shown under their own name at Final; Named wrong over every word, ever
    shown under a name not their speaker's."""

    returning_words: int
    named_right_words: int
    words: int
    named_wrong_words: int

    @property
    def named_right(self) -> float | None:
        return self.named_right_words / self.returning_words if self.returning_words else None

    @property
    def named_wrong(self) -> float | None:
        return self.named_wrong_words / self.words if self.words else None

    @classmethod
    def of(cls, played: Sequence[ClipResult]) -> "NamesFound":
        """How the voices of `played`, in the order played, were named; a person counts as returning from the clip
        after the one they were first in."""
        met: set[str] = set()
        returning = right = words = wrong = 0
        for clip in played:
            for person, named in clip.score.names.items():
                if person in met:
                    returning += named.words
                    right += named.named_right
                words += named.words
                wrong += named.named_wrong
            met |= set(clip.score.names)
        return cls(returning, right, words, wrong)


@dataclass(frozen=True)
class ScenarioResult:
    """One Scenario's results over its scored clips; a figure is None when no clip has it."""

    scenario: str
    figures: Mapping[Measure, float | None]
    overheard_copy_words: int
    test_clips: Sequence[ClipResult]

    def __getitem__(self, measure: Measure) -> float | None:
        return self.figures[measure]

    @classmethod
    def of(cls, scenario: str, clips: Sequence[ClipResult], measures: Sequence[Measure]) -> "ScenarioResult":
        """The headline is pooled over all the clips' words, so a longer clip weighs more; every other measure is the
        mean of the clips that have it."""
        figures = {measure: _mean(measure, clips) for measure in measures}
        said = sum(clip.score.words_said for clip in clips)
        figures[HEADLINE] = sum(clip.score.wrong_words for clip in clips) / said
        overheard = sum(clip.score.overheard_copy_words for clip in clips)
        return cls(scenario, figures, overheard, clips)


def _mean(measure: Measure, clips: Sequence[ClipResult]) -> float | None:
    there = [value for clip in clips if (value := clip[measure]) is not None]
    return statistics.mean(there) if there else None


@dataclass(frozen=True)
class NotScored:
    """A scored clip's translation, or part of it, unscored because its translator gave no answer, never a broken
    limit."""

    name: str
    scenario: str
    why: str


@dataclass(frozen=True)
class Found:
    """What a Bench run found, for the results file and the summary to lay out; `judge_dollars` is what judging a
    translated run's readers used of the Claude subscription, in US dollars, never billed, None read as heard."""

    played_with: HeardWith
    scenarios: Sequence[ScenarioResult]
    reading: AsHeard | Translating
    translations_unscored: Sequence[NotScored]
    named: NamesFound
    judge_dollars: float | None

    @property
    def measures(self) -> tuple[Measure, ...]:
        return measures_of(self.reading)

    @classmethod
    def of(
        cls,
        by_scenario: Mapping[str, Sequence[str]],
        played_with: HeardWith,
        played: Mapping[str, ClipResult],
        reading: AsHeard | Translating,
        judge_dollars: float | None,
    ) -> "Found":
        """What a run read as `reading` found, its clips `played`, by name, and each Scenario's clips named in
        `by_scenario`, in its order."""
        scenarios = [
            ScenarioResult.of(scenario, [played[name] for name in names], measures_of(reading))
            for scenario, names in by_scenario.items()
        ]
        translations_unscored = [
            NotScored(clip.name, result.scenario, why)
            for result in scenarios
            for clip in result.test_clips
            for why in _unscored(clip.translation)
        ]
        named = NamesFound.of([clip for result in scenarios for clip in result.test_clips])
        return cls(played_with, scenarios, reading, translations_unscored, named, judge_dollars)


def _unscored(translation: AsHeard | Translated | Unanswered) -> tuple[str, ...]:
    match translation:
        case AsHeard():
            return ()
        case Translated() | Unanswered():
            return translation.unscored


__all__ = [
    "HEADLINE",
    "ClipResult",
    "Found",
    "Measure",
    "NamesFound",
    "NotScored",
    "ScenarioResult",
    "figured",
    "held_to_a_limit",
    "unmarked",
]
