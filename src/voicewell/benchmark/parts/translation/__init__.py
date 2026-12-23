"""The Translation benchmark: the 2×2 played in one Translation direction, read by a reader Phone, scored by Latency,
Normalized erasure and the Quality estimate; and how its kept results are read."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

from voicewell.benchmark.clips import Clip
from voicewell.benchmark.mac.remembered import Remembered
from voicewell.benchmark.parts.metric import counted, number_said
from voicewell.benchmark.parts.part import Identity, Metrics, Playing, ToPlay, TranslationDirection
from voicewell.benchmark.parts.translation.clause_errors import rules_for
from voicewell.benchmark.parts.translation.figures import METRICS, TranslationFigures, of_a_condition
from voicewell.benchmark.parts.translation.quality_estimator import QualityEstimator
from voicewell.benchmark.parts.translation.quality_estimator.replay import Replay as RememberedEstimates
from voicewell.benchmark.parts.translation.read import READER, read_by_the_reader
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.stored_outputs.hand_offs import HAND_OFFS, HandOffs
from voicewell.benchmark.stored_outputs.on_shelf import PlayedBack
from voicewell.played_table import Dials
from voicewell.session.bubbles.translator import ToTranslate, Translator
from voicewell.session.bubbles.translator.replay import Replay

# Its name, as scripts/bench is asked for it and a run's results keep it.
TRANSLATION: Final = "translation"
# Each Haiku answer's wait in a run, s on the session clock: Haiku's median of 41 real requests, 2.01 s rounded, timed
# playing 2026-12-14-2100-watching-keeps-hearing on the owner's Mac, 15 Dec 2026.
_ANSWER_SECONDS = 2.0
# How a run asked Haiku, and how many of the Clauses' forms shown it estimated fresh and remembered, as its results.json
# keeps them: counts and a wait, not figures, so never compared as figures.
_TRANSLATION_REQUESTS = "Translation requests"
_QUALITY_ESTIMATES = "Quality estimates"


def translation_metrics(direction: TranslationDirection) -> Metrics:
    """How the kept results of a run in `direction` are read."""
    identity = Identity(TRANSLATION, direction.source, direction)
    return Metrics(identity, METRICS, rules_for(direction.source, direction.target), _run_said)


@dataclass(frozen=True)
class TranslationBenchmark:
    """The Translation benchmark: its one Translation direction; the translator, translating as the app does, its
    replies remembered by each request whole as `sent` says it; and the Quality estimator."""

    direction: TranslationDirection
    translator: Translator
    sent: Callable[[ToTranslate], str]
    quality_estimator: QualityEstimator

    @property
    def metrics(self) -> Metrics:
        return translation_metrics(self.direction)

    def playing(self, run: ToPlay) -> Playing[TranslationFigures]:
        """Replies and Quality estimates are remembered across runs, so the same request gets the same answer, and each of
        who-spoke-when's hand-offs is kept for the next run to reuse."""
        # The column is still named "ask", as the replies kept on the Mac are.
        kept_replies = Remembered[str](run.mac.remembered_replies, "replies", "ask", "reply")
        requests = Replay(self.translator, self.sent, kept_replies)

        def finished(played: list[TranslationFigures]) -> tuple[list[TranslationFigures], dict[str, Any]]:
            # Estimated here, on the graphics chip, outside the forked players.
            estimating = RememberedEstimates(self.quality_estimator, run.mac.remembered_estimates)
            return _estimated(played, estimating), {
                _TRANSLATION_REQUESTS: {
                    "fresh": requests.fresh,
                    "remembered": requests.remembered,
                    "failed": requests.failed,
                    "wait_s": _ANSWER_SECONDS,
                },
                _QUALITY_ESTIMATES: {"fresh": estimating.fresh, "remembered": estimating.remembered},
            }

        # No scorer is fitted on what it measures, so every Clip plays with the shipped ones.
        dials = Dials.of(run.config)
        return Playing(
            dials=lambda _clip: dials,
            translator=requests,
            answered_after_s=_ANSWER_SECONDS,
            # Its Target language is no Source language, unlike in a session, so the reader leaves hearing, and English's
            # word list, as they would be without it.
            reader=(READER, self.direction.target),
            hand_offs=HandOffs(run.mac.hand_offs, run.code, run.config),
            finished=finished,
        )

    def figures(self, clip: Clip, back: PlayedBack, scored: ClipScore) -> TranslationFigures:
        """Before Quality estimates."""
        return read_by_the_reader(clip.name, back.table, self.direction.target, _ANSWER_SECONDS)

    def condition(self, clips: Sequence[TranslationFigures]) -> dict[str, Any]:
        return of_a_condition(clips)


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


def _run_said(now: dict[str, Any]) -> list[str]:
    """How the run asked Haiku for translations, each with the same fixed wait, so differences come from the code; and
    how many of its Clip plays took who-spoke-when's hand-off from the Mac's cache."""
    made, counts = now[_TRANSLATION_REQUESTS], now[HAND_OFFS]
    lines = [
        f"- Stored model outputs were replayed, and Haiku's translations remembered, each arriving "
        f"{number_said(made['wait_s'])} s after it was asked for."
    ]
    if made["fresh"]:
        lines.append(f"- Haiku was asked {made['fresh']} Translation requests fresh; the rest were remembered.")
    if made["failed"]:
        lines.append(
            f"- Haiku gave no reply to {made['failed']} of the run's Translation requests; those words were asked "
            "about again."
        )
    lines.append(
        f"- Who-spoke-when's hand-off was reused from the Mac's cache for {counts['reused']} of the run's "
        f"{counted(counts['played'] + counts['reused'], 'Clip play')}, hearing nothing for them; the rest played "
        "who-spoke-when and cached it."
    )
    return lines
