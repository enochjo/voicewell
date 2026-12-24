"""scripts/bench fit-scorers: the Voice decision and the word scorer fitted on every Clip of English's Test set, their numbers
written into the learned numbers' file as the app ships them. It makes no reading of its own: the Diarization benchmark
is the reading."""

import re
from dataclasses import asdict
from pathlib import Path

from voicewell.benchmark.fitting.cross_validation import SOURCE_LANGUAGE
from voicewell.benchmark.fitting.examples import training_examples
from voicewell.benchmark.fitting.fit import choices_of, fitted
from voicewell.benchmark.mac import Mac, Stopped
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import KeptTestSets
from voicewell.session.config import Config
from voicewell.session.transcript import VoiceDecisionNumbers, WordScorerNumbers
from voicewell.shared.languages import LANGUAGES


def fit_scorers(mac: Mac, test_sets: KeptTestSets, config: Config, written_to: Path) -> str:
    """Fits the Voice decision and the word scorer on English's Test set, played by `config`; writes their numbers into the
    learned numbers' file `written_to`, and says so. Raises Stopped, naming each Clip with no Stored model outputs."""
    clips = test_sets.clips(SOURCE_LANGUAGE)
    stored_outputs = StoredModelOutputsOnShelf(mac)
    stored_outputs.copy_every(clips)
    with mac.turn("scripts/bench fit-scorers"):
        examples = training_examples(clips, Transcripts(mac, stored_outputs), config)
    scorers = fitted([choices_of(each) for each in examples])
    _write("VOICE_DECISION", scorers.voice_decision, written_to)
    _write("WORD_SCORER", scorers.word_scorer, written_to)
    return (
        f"Fitted the Voice decision and the word scorer on {LANGUAGES[SOURCE_LANGUAGE].english_name}'s Test set's "
        f"{len(clips)} Clips, and wrote their numbers into {written_to}."
    )


def _write(name: str, numbers: VoiceDecisionNumbers | WordScorerNumbers, written_to: Path) -> None:
    """Replaces the numbers held under `name` in the learned numbers' file `written_to` with `numbers`, leaving all else
    as it is."""
    # Written as the formatter writes them, so the file stays as the Static checks want it.
    fields = "".join(f"    {field}={value!r},\n" for field, value in asdict(numbers).items())
    written = f"{name} = {type(numbers).__name__}(\n{fields})\n"
    kept, replaced = re.subn(
        rf"^{name} = \w+\(\n(?:    .*\n)*\)\n",
        written.replace("\\", r"\\"),
        written_to.read_text(),
        flags=re.M,
    )
    if replaced != 1:
        raise Stopped(f"{written_to} doesn't hold {name} once, so nothing was written.")
    written_to.write_text(kept)
