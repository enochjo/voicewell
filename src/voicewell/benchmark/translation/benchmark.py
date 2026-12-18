"""The Translation benchmark: the 2×2 played in one Translation direction, read by a reader Phone, scored by Latency,
Normalized erasure and the Quality estimate, its Clauses estimated once every Clip has played; and how its kept results
are said, marked and judged."""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, ClassVar, Final, Self

from voicewell import languages
from voicewell.benchmark.clips import Clip
from voicewell.benchmark.comparison import beside, counted, figure_said, number_said
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.part import Benchmark, ClauseRule, Identity, MarkedFigure, Metrics, Playing
from voicewell.benchmark.remembered import kept_replies
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.stored_outputs.hand_offs import HAND_OFFS
from voicewell.benchmark.stored_outputs.on_shelf import PlayedBack
from voicewell.benchmark.translation.clause_errors import rules_for
from voicewell.benchmark.translation.figures import (
    LATENCY,
    NORMALIZED_ERASURE,
    QUALITY_ESTIMATE,
    SAID,
    TranslationFigures,
    median_and_worst,
)
from voicewell.benchmark.translation.haiku_requests import (
    GUESS_SECONDS,
    GUESSES,
    TRANSLATION_REQUESTS,
    HaikuRequests,
    requests_made,
    requests_results,
)
from voicewell.benchmark.translation.quality_estimator import QualityEstimator
from voicewell.benchmark.translation.remembered_estimates import RememberedEstimates
from voicewell.benchmark.translation.translating import READER, latencies, normalized_erasure, shown_clauses
from voicewell.benchmark.viewer.file import BenchmarkPart, ErrorKind
from voicewell.bubbles.translator import Translator, TranslatorRequest

# How many of the Clauses' forms shown a run estimated fresh and took from those the Mac remembers, as its results.json
# keeps them: counts, not figures.
QUALITY_ESTIMATES = "Quality estimates"
# Its name, as scripts/bench is asked for it and a run's results keep it.
TRANSLATION: Final = "translation"
# The arrow between a direction's two codes, as written "→", and as typed "→" or "->".
_ARROW = "→"
_TYPED_ARROW = re.compile(r"\s*(?:→|->)\s*")
# Each figure of a Condition the Whole run panel marks, each better lower; a Condition is judged by its medians.
_MARKED = tuple(
    MarkedFigure(metric, figure, figure, SAID[metric], lambda value, _condition: value, figure == "median")
    for metric in (LATENCY, NORMALIZED_ERASURE, QUALITY_ESTIMATE)
    for figure in ("median", "worst")
)


@dataclass(frozen=True)
class TranslationDirection:
    """Translating from the Source language `source` into the Target language `target`, each by its code; written as
    "eng_Latn→kor_Hang"."""

    source: str
    target: str

    @staticmethod
    def written_as(text: str) -> "TranslationDirection | None":
        """The direction `text` names as two codes either side of "→" or "->", spaces around it allowed; None for any
        other text."""
        codes = _TYPED_ARROW.split(text.strip())
        return TranslationDirection(codes[0], codes[1]) if len(codes) == 2 else None

    def __str__(self) -> str:
        return f"{self.source}{_ARROW}{self.target}"

    def said(self) -> str:
        """As the owner reads it: "English → Korean"."""
        return f"{languages.english_name(self.source)} → {languages.english_name(self.target)}"


@dataclass(frozen=True)
class TranslationMetrics(Metrics):
    """The Translation benchmark's Metrics in its one `direction`, as its kept results are read."""

    part: ClassVar[BenchmarkPart] = TRANSLATION

    direction: TranslationDirection

    @classmethod
    def of(cls, results: Mapping[str, Any]) -> Self:
        direction = TranslationDirection.written_as(results["direction"])
        assert direction is not None, "a Translation run always keeps its direction"
        return cls(direction)

    @property
    def identity(self) -> Identity:
        return Identity(TRANSLATION, str(self.direction), f"{TRANSLATION}-{self.source}-{self.target}")

    @property
    def source(self) -> str:
        return self.direction.source

    @property
    def target(self) -> str:
        return self.direction.target

    @property
    def title(self) -> str:
        return "in Translation"

    @property
    def marked(self) -> tuple[MarkedFigure, ...]:
        return _MARKED

    @property
    def clause_rules(self) -> Mapping[ErrorKind, ClauseRule]:
        return rules_for(self.source, self.target)

    def said(self, clips: int) -> str:
        return (
            f"**The Translation benchmark** ({counted(clips, 'Clip')}, each in its Conditions, translated "
            f"{self.direction.said()})"
        )

    def condition_said(self, then: dict[str, Any] | None, condition: dict[str, Any]) -> list[str]:
        return [
            f"- {metric}: {_median_and_worst(metric, then, condition, 'median ')}"
            for metric in (LATENCY, NORMALIZED_ERASURE, QUALITY_ESTIMATE)
        ]

    def clip_said(self, then: dict[str, Any] | None, clip: dict[str, Any]) -> list[str]:
        return [
            f"{LATENCY} {_median_and_worst(LATENCY, then, clip, '')}",
            f"{NORMALIZED_ERASURE} {beside(then, clip, figure_said(number_said, NORMALIZED_ERASURE))}",
            f"{QUALITY_ESTIMATE} {_median_and_worst(QUALITY_ESTIMATE, then, clip, '')}",
        ]

    def run_said(self, now: dict[str, Any]) -> list[str]:
        return [*_guesses_said(now), *_hand_offs_said(now)]


@dataclass(frozen=True)
class TranslationBenchmark(Benchmark[TranslationFigures]):
    """The Translation benchmark: its one Translation direction; the translator, guessing and translating as the app
    does, its replies remembered by each request whole as `sent` says it; and the Quality estimator."""

    direction: TranslationDirection
    translator: Translator
    sent: Callable[[TranslatorRequest], str]
    quality_estimator: QualityEstimator

    @property
    def source(self) -> str:
        return self.direction.source

    @property
    def cross_validates(self) -> bool:
        # The word scorer isn't fitted on the Test set, and the Voice decision it plays with is the shipped one.
        return False

    @property
    def metrics(self) -> TranslationMetrics:
        return TranslationMetrics(self.direction)

    def playing(self, mac: Mac) -> Playing[TranslationFigures]:
        """The translator's replies remembered across runs, so the same request gets the same answer; and once all have
        played, each Clause's forms shown given their Quality estimates, remembered across runs too."""
        requests = HaikuRequests(self.translator, self.sent, kept_replies(mac.remembered_replies))

        def finished(played: list[TranslationFigures]) -> tuple[list[TranslationFigures], dict[str, Any]]:
            # Estimated here, on the graphics chip, outside the forked players.
            estimating = RememberedEstimates(self.quality_estimator, mac.remembered_estimates)
            estimated = _estimated(played, estimating)
            counts = {
                **requests_results(requests),
                QUALITY_ESTIMATES: {"fresh": estimating.fresh, "remembered": estimating.remembered},
            }
            return estimated, counts

        # Its Target language is no Source language, unlike in a session, so the reader leaves hearing, and English's
        # word list, as they would be without it.
        return Playing(requests, GUESS_SECONDS, (READER, self.direction.target), finished)

    def figures(self, clip: Clip, back: PlayedBack, scored: ClipScore) -> TranslationFigures:
        """Before Quality estimates."""
        target = self.direction.target
        return TranslationFigures(
            clip.name,
            latencies(back.table, target, GUESS_SECONDS),
            normalized_erasure(back.table, target),
            shown_clauses(back.table, target, GUESS_SECONDS),
        )

    def condition(self, name: str, clips: Sequence[TranslationFigures]) -> dict[str, Any]:
        """Its Clips' figures, and each translation Metric's median and worst."""
        return {
            "condition": name,
            "clips": [clip.written() for clip in clips],
            LATENCY: median_and_worst(LATENCY, [seconds for clip in clips for seconds in clip.latencies]),
            NORMALIZED_ERASURE: median_and_worst(
                NORMALIZED_ERASURE, [clip.normalized_erasure for clip in clips if clip.normalized_erasure is not None]
            ),
            QUALITY_ESTIMATE: median_and_worst(
                QUALITY_ESTIMATE, [estimate for clip in clips for estimate in clip.estimates]
            ),
        }


def _estimated(played: list[TranslationFigures], estimating: RememberedEstimates) -> list[TranslationFigures]:
    """`played`, each Clause's forms shown given their Quality estimate against its Final words, all at once."""
    pairs = [
        pair
        for figures in played
        for clause in figures.clauses
        for pair in ((clause.said, clause.first), (clause.said, clause.final))
    ]
    estimates = iter(estimating.estimates(pairs))
    return [
        replace(
            figures,
            clauses=tuple(
                replace(clause, first_estimate=next(estimates), final_estimate=next(estimates))
                for clause in figures.clauses
            ),
        )
        for figures in played
    ]


def _median_and_worst(metric: str, then: dict[str, Any] | None, now: dict[str, Any], median: str) -> str:
    """`metric`'s median and worst, last run → this run: "median 0 → 0.1, worst 0.2", each with its unit; none where a
    run has none."""
    return ", ".join(
        f"{named}{beside(then, now, figure_said(SAID[metric], metric, figure))}"
        for named, figure in ((median, "median"), ("worst ", "worst"))
    )


def _hand_offs_said(now: dict[str, Any]) -> list[str]:
    """How many of the run's Clip plays took who-spoke-when's hand-off from the Mac's cache."""
    counts = now[HAND_OFFS]
    plays = counts["played"] + counts["reused"]
    return [
        f"- Who-spoke-when's hand-off was reused from the Mac's cache for {counts['reused']} of the run's "
        f"{counted(plays, 'Clip play')}, hearing nothing for them; the rest played who-spoke-when and cached it."
    ]


def _guesses_said(now: dict[str, Any]) -> list[str]:
    """How the run asked Haiku for guesses and translations: remembered, each with the same fixed wait, so
    differences come from the code; and how many were asked fresh."""
    guesses = requests_made(now)
    lines = [
        f"- Stored model outputs were replayed, and Haiku's guesses and translations remembered, each arriving "
        f"{number_said(guesses.wait_s)} s after it was asked for."
    ]
    unanswered = {GUESSES: 'those "…" stayed unguessed', TRANSLATION_REQUESTS: "those words were asked about again"}
    for kind, asks in ((GUESSES, "guesses"), (TRANSLATION_REQUESTS, "Translation requests")):
        made = requests_made(now, kind)
        if made.fresh:
            lines.append(f"- Haiku was asked {made.fresh} {asks} fresh; the rest were remembered.")
        if made.failed:
            lines.append(f"- Haiku gave no reply to {made.failed} of the run's {asks}; {unanswered[kind]}.")
    return lines
