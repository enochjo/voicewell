from collections.abc import Mapping, Sequence
from dataclasses import asdict

from voicewell.benchmark.fitting.examples import training_examples
from voicewell.benchmark.fitting.fit import choices_of, fitted
from voicewell.benchmark.machine import Stopped
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import Clip
from voicewell.session.config import Config
from voicewell.session.transcript import Scorers

SOURCE_LANGUAGE = "eng_Latn"
_CROSS_VALIDATION = "Cross-validation"


def cross_validated(clips: Sequence[Clip], transcripts: Transcripts, config: Config) -> Mapping[str, Scorers]:
    if len(clips) < 2:
        raise Stopped(
            f"The Test set holds {len(clips)} Clip, and judging the Voice decision by Cross-validation needs at least "
            "2, each played with a fit learned from the others, so nothing played."
        )
    choices = {each.clip: choices_of(each) for each in training_examples(clips, transcripts, config)}
    fits = {}
    for held_out in choices:
        try:
            fits[held_out] = fitted([theirs for clip, theirs in choices.items() if clip != held_out])
        except Stopped as unfitted:
            raise Stopped(f"Holding out {held_out}: {unfitted}") from unfitted
    return fits


def kept_fits(fits: Mapping[str, Scorers]) -> dict[str, object]:
    return {
        _CROSS_VALIDATION: {
            held_out: {"learned from": [clip for clip in fits if clip != held_out], **asdict(fit)}
            for held_out, fit in fits.items()
        }
    }


def cross_validation_said(fits: Mapping[str, Scorers]) -> str:
    others = len(fits) - 1
    return (
        "Every figure is by Cross-validation: each Clip played with the Voice decision and word scorer fitted on "
        f"the other {others} Clip{'s' * (others != 1)}."
    )
