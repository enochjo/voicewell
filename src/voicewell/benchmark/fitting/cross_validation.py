"""Leave-one-Clip-out Cross-validation of the Voice decision and the word scorer (ADR 181): each Held-out Clip gets a
fit learned from its Training set, every other Clip of the Test set, and a run's results keep each fit and how its
training examples were had. Like the fit itself, it knows nothing of files, the Mac or the Home shelf."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from voicewell.benchmark.fitting.fit import TrainingExamples, fitted, fitted_word_scorer, word_choices_of
from voicewell.benchmark.stopped import Stopped
from voicewell.transcript import VoiceDecisionNumbers
from voicewell.transcript.word_scorer import WordScorerNumbers

# The one Source language the scorers are fitted on and judged by Cross-validation in, the one the Diarization
# benchmark plays: English alone, until one speaker kept as one Voice works there (ADR 0178).
SOURCE_LANGUAGE = "eng_Latn"
# The fit each Clip play was played with, as a run's results.json keeps it by the Clip play's name in the Viewer: the
# Clips it learned from and its numbers.
_CROSS_VALIDATION = "Cross-validation"
# How many Clips' training examples a run made by replaying their Stored model outputs, and reused from the Mac.
_TRAINING_EXAMPLES = "Training examples"


@dataclass(frozen=True)
class HeldOutFit:
    """The Voice decision's and the word scorer's Coefficients one Held-out Clip is played with, and the Clips of its
    Training set, by name, they were learned from."""

    learned_from: tuple[str, ...]
    decision: VoiceDecisionNumbers
    word_scorer: WordScorerNumbers


def cross_validated(examples: Sequence[TrainingExamples]) -> dict[str, HeldOutFit]:
    """Each Clip's fit, by name, learned from the training examples `examples` of every other Clip, never its
    own. Raises Stopped for fewer than 2 Clips, or for a Training set that can't be fitted, naming its Held-out Clip."""
    by_name = {each.clip: each for each in examples}
    if len(by_name) < 2:
        raise Stopped(
            f"The Test set holds {len(by_name)} Clip, and judging the Voice decision by Cross-validation needs at least "
            "2, each played with a fit learned from the others, so nothing played."
        )
    word_choices = {clip: word_choices_of(each, SOURCE_LANGUAGE) for clip, each in by_name.items()}
    fits = {}
    for held_out in by_name:
        learned_from = tuple(clip for clip in by_name if clip != held_out)
        try:
            decision = fitted(by_name[clip] for clip in learned_from)
            word_scorer = fitted_word_scorer([choice for clip in learned_from for choice in word_choices[clip]])
        except Stopped as unfitted:
            raise Stopped(f"Holding out {held_out}: {unfitted}") from unfitted
        fits[held_out] = HeldOutFit(learned_from, decision, word_scorer)
    return fits


def kept_in_results(fits: Mapping[str, HeldOutFit], made: int, reused: int) -> dict[str, Any]:
    """The fit each Clip play was played with, `fits` by its name, and how many Clips' training examples were `made`
    now and `reused`, as a run's results keep them."""
    return {
        _CROSS_VALIDATION: {
            play: {
                "learned from": list(fit.learned_from),
                "voice decision": asdict(fit.decision),
                "word scorer": asdict(fit.word_scorer),
            }
            for play, fit in fits.items()
        },
        _TRAINING_EXAMPLES: {"made": made, "reused": reused},
    }


def training_examples_in(results: Mapping[str, Any]) -> tuple[int, int]:
    """How many Clips' training examples the run whose results are `results` made, and reused."""
    kept = results[_TRAINING_EXAMPLES]
    return kept["made"], kept["reused"]


def training_examples_said(made: int, reused: int) -> str:
    """How many Clips' training examples were `made` now and `reused`, in one sentence."""
    return f"Training examples: {made} made by replaying their Stored model outputs, {reused} reused from the Mac."
