from pathlib import Path

from voicewell.benchmark.fitting.cross_validation import SOURCE_LANGUAGE
from voicewell.benchmark.fitting.examples import training_examples
from voicewell.benchmark.fitting.fit import choices_of, fitted
from voicewell.benchmark.machine import Machine
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import KeptTestSets
from voicewell.session.config import Config
from voicewell.shared.languages import LANGUAGES
from voicewell.shared.wire import written


def fit_scorers(machine: Machine, test_sets: KeptTestSets, config: Config, written_to: Path) -> str:
    clips = test_sets.clips(SOURCE_LANGUAGE)
    stored_outputs = StoredModelOutputsOnShelf(machine)
    stored_outputs.copy_every(clips)
    with machine.turn("scripts/bench fit-scorers"):
        examples = training_examples(clips, Transcripts(machine, stored_outputs), config)
    written_to.write_text(f"{written(fitted([choices_of(each) for each in examples]))}\n")
    return (
        f"Fitted the Voice decision and the word scorer on {LANGUAGES[SOURCE_LANGUAGE].english_name}'s Test set's "
        f"{len(clips)} Clips, and wrote their numbers into {written_to}."
    )
