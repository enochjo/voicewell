from voicewell.benchmark.parts.diarization import DIARIZATION_METRICS
from voicewell.benchmark.parts.part import Identity, Metrics
from voicewell.benchmark.parts.translation import translation_metrics


def metrics_of(identity: Identity) -> Metrics:
    return DIARIZATION_METRICS if identity.direction is None else translation_metrics(identity.direction)
