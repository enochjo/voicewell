"""Leave-one-Clip-out Cross-validation of the Voice decision and the word scorer (ADR 181): each Held-out Clip gets a
fit learned from its Training set, every other Clip of the Test set, and a run's results keep each fit and how its
training examples were had."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from voicewell.benchmark.clips import Clip
from voicewell.benchmark.fitting.examples import TrainingSet, training_set
from voicewell.benchmark.fitting.fit import Scorers, choices_of, fitted
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs import StoredModelOutputsOnShelf
from voicewell.played_table import Dials
from voicewell.session.config import Config

# The one Source language the scorers are fitted on and judged by Cross-validation in, the one the Diarization
# benchmark plays: English alone for now (ADR 180).
SOURCE_LANGUAGE = "eng_Latn"
# The fit each Clip play was played with, as a run's results.json keeps it by the Clip play's name in the Viewer: the
# Clips it learned from and its numbers.
_CROSS_VALIDATION = "Cross-validation"
# How many Clips' training examples a run made by replaying their Stored model outputs, and reused from the Mac.
_TRAINING_EXAMPLES = "Training examples"


@dataclass(frozen=True)
class CrossValidation:
    """Both scorers fitted for each Held-out Clip, by its name, on every other of the Clips of `learned_from`."""

    fits: Mapping[str, Scorers]
    learned_from: TrainingSet

    def dials(self, held_out: str, config: Config) -> Dials:
        """What the Clip named `held_out` is played by, playing `config`."""
        fit = self.fits[held_out]
        return Dials(fit.decision, config.words_and_lines, fit.word_scorer)

    def kept(self, plays: Mapping[str, str]) -> dict[str, Any]:
        """As a run's results keep it: the fit each Clip play was played with, `plays` giving each one's Clip by name."""
        return {
            _CROSS_VALIDATION: {
                play: {
                    "learned from": [clip for clip in self.fits if clip != held_out],
                    "voice decision": asdict(self.fits[held_out].decision),
                    "word scorer": asdict(self.fits[held_out].word_scorer),
                }
                for play, held_out in plays.items()
            },
            _TRAINING_EXAMPLES: {"made": self.learned_from.made, "reused": self.learned_from.reused},
        }


def cross_validated(
    stored_outputs: StoredModelOutputsOnShelf, code: Path, config: Config, clips: Sequence[Clip]
) -> CrossValidation:
    """Each of `clips`' fit, learned from `training_set`'s examples of every other, never its own. Raises Stopped for fewer
    than 2 Clips, or for a Training set that can't be fitted, naming its Held-out Clip."""
    if len(clips) < 2:
        raise Stopped(
            f"The Test set holds {len(clips)} Clip, and judging the Voice decision by Cross-validation needs at least "
            "2, each played with a fit learned from the others, so nothing played."
        )
    learned_from = training_set(clips, stored_outputs, code, config)
    choices = {each.clip: choices_of(each) for each in learned_from.examples}
    fits = {}
    for held_out in choices:
        try:
            fits[held_out] = fitted([theirs for clip, theirs in choices.items() if clip != held_out])
        except Stopped as unfitted:
            raise Stopped(f"Holding out {held_out}: {unfitted}") from unfitted
    return CrossValidation(fits, learned_from)


def cross_validation_said(results: Mapping[str, Any]) -> str:
    """How the figures of the run that kept `results` were had, for the owner."""
    kept = results[_TRAINING_EXAMPLES]
    # Each Clip's Training set is every Clip but itself.
    others = kept["made"] + kept["reused"] - 1
    return (
        "Every figure is by Cross-validation: each Clip played with the Voice decision and word scorer fitted on "
        f"the other {others} Clip{'s' * (others != 1)}. {training_examples_said(kept['made'], kept['reused'])}"
    )


def training_examples_said(made: int, reused: int) -> str:
    """How many Clips' training examples were `made` now and `reused`, in one sentence."""
    return f"Training examples: {made} made by replaying their Stored model outputs, {reused} reused from the Mac."
