"""scripts/bench fit-scorers: the Voice decision and the word scorer fitted on every Clip of English's Test set, their numbers
written into the learned numbers' file as the app ships them. It makes no reading of its own: the Diarization benchmark
is the reading."""

from pathlib import Path

from voicewell.benchmark.fitting.cross_validation import SOURCE_LANGUAGE
from voicewell.benchmark.fitting.examples import training_examples
from voicewell.benchmark.fitting.fit import choices_of, fitted
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import KeptTestSets
from voicewell.session.config import Config
from voicewell.shared.languages import LANGUAGES
from voicewell.shared.wire import written


def fit_scorers(mac: Mac, test_sets: KeptTestSets, config: Config, written_to: Path) -> str:
    """Fits the Voice decision and the word scorer on English's Test set, played by `config`; writes their numbers into the
    learned numbers' file `written_to`, and says so. Raises Stopped, naming each Clip with no Stored model outputs."""
    clips = test_sets.clips(SOURCE_LANGUAGE)
    stored_outputs = StoredModelOutputsOnShelf(mac)
    stored_outputs.copy_every(clips)
    with mac.turn("scripts/bench fit-scorers"):
        examples = training_examples(clips, Transcripts(mac, stored_outputs), config)
    written_to.write_text(f"{written(fitted([choices_of(each) for each in examples]))}\n")
    return (
        f"Fitted the Voice decision and the word scorer on {LANGUAGES[SOURCE_LANGUAGE].english_name}'s Test set's "
        f"{len(clips)} Clips, and wrote their numbers into {written_to}."
    )
