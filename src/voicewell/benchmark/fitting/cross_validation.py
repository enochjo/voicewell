"""Leave-one-Clip-out Cross-validation of the Voice decision and the word scorer: each Held-out Clip is played with a fit learned
from its Training set, every other Clip of the Test set."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from typing import Any

from voicewell.benchmark.fitting.examples import training_examples
from voicewell.benchmark.fitting.fit import choices_of, fitted
from voicewell.benchmark.mac import Stopped
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import Clip
from voicewell.session.config import Config
from voicewell.session.transcript import Scorers

# The one Source language the scorers are fitted on and judged by Cross-validation in, the one the Diarization
# benchmark plays: English alone for now.
SOURCE_LANGUAGE = "eng_Latn"
# The fit each Clip was played with, as a run's results keep it by the Clip's name: the Clips it learned from and its numbers.
_CROSS_VALIDATION = "Cross-validation"


def cross_validated(clips: Sequence[Clip], transcripts: Transcripts, config: Config) -> Mapping[str, Scorers]:
    """Both scorers fitted for each of `clips`, by its name, on every other's training examples, never its own. Raises Stopped for
    fewer than 2 Clips, or for a Training set that can't be fitted, naming its Held-out Clip."""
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


def kept_fits(fits: Mapping[str, Scorers]) -> dict[str, Any]:
    """`fits` as a run's results keep them."""
    return {
        _CROSS_VALIDATION: {
            held_out: {"learned from": [clip for clip in fits if clip != held_out], **asdict(fit)}
            for held_out, fit in fits.items()
        }
    }


def cross_validation_said(results: Mapping[str, Any]) -> str:
    """How the figures of the run that kept `results` were had, for the owner."""
    others = len(results[_CROSS_VALIDATION]) - 1
    return (
        "Every figure is by Cross-validation: each Clip played with the Voice decision and word scorer fitted on "
        f"the other {others} Clip{'s' * (others != 1)}."
    )
