"""The Translation benchmark: the 2×2 played in one Translation direction, read by a reader Phone, scored by Latency,
Normalized erasure and the Quality estimate; and how its kept results are read."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, Final, Protocol

from voicewell.benchmark.mac.remembered import Remembered
from voicewell.benchmark.parts.metric import number_said
from voicewell.benchmark.parts.part import Identity, Metrics, Playing, ToPlay, TranslationDirection
from voicewell.benchmark.parts.translation.figures import METRICS, TranslationFigures, of_a_condition
from voicewell.benchmark.parts.translation.quality_estimator import QualityEstimator
from voicewell.benchmark.parts.translation.quality_estimator.replay import Replay as RememberedEstimates
from voicewell.benchmark.parts.translation.reading import READER, played_to, read_in
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.test_set import Clip
from voicewell.played_table import Played
from voicewell.session.bubbles.translator import ToTranslate, Translator
from voicewell.session.bubbles.translator.replay import Replay

# Its name, as scripts/bench is asked for it and a run's results keep it.
TRANSLATION: Final = "translation"
# Each Haiku answer's wait in a run, s on the session clock: Haiku's median of 41 real requests, 2.01 s rounded, timed
# playing 2026-12-14-2100-watching-keeps-hearing on the owner's Mac, 15 Dec 2026.
_ANSWER_SECONDS = 2.0
# How a run asked Haiku, as its results.json keeps it: counts and a wait, not figures, so never compared as figures.
_TRANSLATION_REQUESTS = "Translation requests"


def translation_metrics(direction: TranslationDirection) -> Metrics:
    """How the kept results of a run in `direction` are read."""
    identity = Identity(TRANSLATION, direction.source, direction)
    return Metrics(identity, METRICS, _run_said)


class SaysWhatItSends(Translator, Protocol):
    """A Translator whose replies can be remembered, each by the whole request it answers."""

    def sent(self, request: ToTranslate) -> str:
        """`request` whole, as it is sent: two requests giving the same are the same request."""
        ...


@dataclass(frozen=True)
class TranslationBenchmark:
    """The Translation benchmark: its one Translation direction; the translator, translating as the app does, its replies
    remembered; and the Quality estimator."""

    direction: TranslationDirection
    translator: SaysWhatItSends
    quality_estimator: QualityEstimator

    @property
    def metrics(self) -> Metrics:
        return translation_metrics(self.direction)

    def playing(self, run: ToPlay) -> Playing[TranslationFigures]:
        """Replies and Quality estimates are remembered across runs, so the same request gets the same answer; and each Clip is
        heard again only once something that changes its Transcript has changed."""
        # The column is still named "ask", as the replies kept on the Mac are.
        kept_replies = Remembered[str](run.mac.remembered_replies, "replies", "ask", "reply")
        requests = Replay(self.translator, self.translator.sent, kept_replies)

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
            }

        async def play(clip: Clip, translator: Translator) -> Played:
            # No scorer is fitted on what this measures, so every Clip plays with the shipped ones.
            told = await run.transcripts.of(clip, run.config)
            source = clip.source_languages[0]
            # The Target language is no Source language here, unlike in a session, so the reader leaves hearing as it is.
            reads = {**{phone.name: source for phone in clip.phones}, READER: self.direction.target}
            entries = run.config.translation
            return await played_to(told, reads, frozenset(clip.source_languages), translator, _ANSWER_SECONDS, entries)

        return Playing(play, requests, finished)

    def figures(self, clip: Clip, played: Played, scored: ClipScore) -> TranslationFigures:
        """Before Quality estimates."""
        return read_in(self.direction.target, clip.name, played, _ANSWER_SECONDS)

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
    """How the run asked Haiku for translations, each with the same fixed wait, so differences come from the code."""
    made = now[_TRANSLATION_REQUESTS]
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
    return lines
