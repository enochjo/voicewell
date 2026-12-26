from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Protocol

from voicewell.benchmark.machine.remembered import Remembered
from voicewell.benchmark.parts.metric import number_said
from voicewell.benchmark.parts.part import (
    Finished,
    Identity,
    Metrics,
    Playing,
    ReadClause,
    ToPlay,
    TranslationDirection,
)
from voicewell.benchmark.parts.translation.figures import (
    METRICS,
    TranslationFigures,
    UnestimatedFigures,
    of_a_condition,
)
from voicewell.benchmark.parts.translation.quality_estimator import QualityEstimator
from voicewell.benchmark.parts.translation.quality_estimator.replay import Replay as RememberedEstimates
from voicewell.benchmark.parts.translation.reading import ANSWER_SECONDS, READER, played_to, read_in
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.test_set import Clip
from voicewell.played_table import Played
from voicewell.session.bubbles.translator import ToTranslate, Translator
from voicewell.session.bubbles.translator.replay import Replay

TRANSLATION: Final = "translation"
_TRANSLATION_REQUESTS = "Translation requests"


def translation_metrics(direction: TranslationDirection) -> Metrics:
    return Metrics(Identity(TRANSLATION, direction.source, direction), METRICS)


class SaysWhatItSends(Translator, Protocol):
    def sent(self, request: ToTranslate) -> str: ...


@dataclass(frozen=True)
class TranslationBenchmark:
    direction: TranslationDirection
    translator: SaysWhatItSends
    quality_estimator: QualityEstimator

    @property
    def metrics(self) -> Metrics:
        return translation_metrics(self.direction)

    def playing(self, run: ToPlay) -> Playing[UnestimatedFigures, TranslationFigures]:
        kept_replies = Remembered(run.machine.remembered_replies, "replies", key="ask", value="reply", kind=str)
        requests = Replay(self.translator, self.translator.sent, kept_replies)

        def finished(played: list[UnestimatedFigures]) -> Finished[TranslationFigures]:
            estimating = RememberedEstimates(self.quality_estimator, run.machine.remembered_estimates)
            made = {
                "fresh": requests.fresh,
                "remembered": requests.remembered,
                "failed": requests.failed,
                "wait_s": ANSWER_SECONDS,
            }
            return Finished(_estimated(played, estimating), {_TRANSLATION_REQUESTS: made}, _requests_said(requests))

        async def play(clip: Clip, translator: Translator) -> Played:
            told = await run.transcripts.of(clip, run.config)
            source = clip.source_languages[0]
            reads = {**{phone.name: source for phone in clip.phones}, READER: self.direction.target}
            return await played_to(told, reads, frozenset(clip.source_languages), translator, run.config.translation)

        return Playing(play, requests, finished)

    def figures(self, clip: Clip, played: Played, scored: ClipScore) -> UnestimatedFigures:
        return read_in(self.direction.target, clip=clip.name, played=played)

    def condition(self, clips: Sequence[TranslationFigures]) -> dict[str, object]:
        return of_a_condition(clips)


def _estimated(played: list[UnestimatedFigures], estimating: RememberedEstimates) -> list[TranslationFigures]:
    pairs = [
        pair
        for figures in played
        for clause in figures.clauses
        for pair in ((clause.said, clause.first), (clause.said, clause.final))
    ]
    estimates = iter(estimating.estimates(pairs))
    return [
        TranslationFigures(
            figures.name,
            figures.latencies,
            figures.normalized_erasure,
            tuple(
                ReadClause(**vars(clause), first_estimate=next(estimates), final_estimate=next(estimates))
                for clause in figures.clauses
            ),
        )
        for figures in played
    ]


def _requests_said(requests: Replay) -> tuple[str, ...]:
    replayed = (
        "- Stored model outputs were replayed, and Haiku's translations remembered, each arriving "
        f"{number_said(ANSWER_SECONDS)} s after it was asked for."
    )
    lines = [replayed]
    if requests.fresh:
        lines.append(f"- Haiku was asked {requests.fresh} Translation requests fresh; the rest were remembered.")
    if requests.failed:
        lines.append(
            f"- Haiku gave no reply to {requests.failed} of the run's Translation requests; those words were asked "
            "about again."
        )
    return tuple(lines)
