from voicewell.benchmark.parts.diarization import DIARIZATION_METRICS
from voicewell.benchmark.parts.part import Metrics, TranslationDirection
from voicewell.benchmark.parts.translation import translation_metrics


def metrics_of(direction: str | None) -> Metrics:
    if direction is None:
        return DIARIZATION_METRICS
    translating = TranslationDirection.written_as(direction)
    assert translating is not None, "a Translation run always keeps its direction"
    return translation_metrics(translating)
