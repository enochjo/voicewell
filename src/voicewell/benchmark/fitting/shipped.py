"""scripts/fit-scorers: the Voice decision fitted on every Clip of English's Test set, its numbers written into the
learned numbers' file as the app ships them. It makes no reading of its own: the Diarization benchmark is the reading."""

import re
from dataclasses import asdict
from pathlib import Path

from voicewell import languages
from voicewell.benchmark.clips import BenchmarkMaterial, kept_clips
from voicewell.benchmark.fitting.cross_validation import SOURCE_LANGUAGE, training_examples_said
from voicewell.benchmark.fitting.examples import KeptTrainingExamples
from voicewell.benchmark.fitting.fit import fitted
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs import StoredModelOutputsOnShelf
from voicewell.settings import Config
from voicewell.transcript.voice_decision import VoiceDecisionNumbers

_VOICE_DECISION = "VOICE_DECISION"


def fit_scorers(
    mac: Mac, material: BenchmarkMaterial, builds: tuple[str, ...], code: Path, written_to: Path, config: Config
) -> str:
    """Fits the Voice decision on English's Test set, heard with models at `builds`, by `code` playing `config`; writes
    it into `written_to` and says so. Raises Stopped, in one line, naming each Clip with no Stored model outputs."""
    clips = kept_clips(material.test_set(SOURCE_LANGUAGE), mac.shelf, mac.local_copies)
    stored_outputs = StoredModelOutputsOnShelf(mac.shelf, builds)
    stored_outputs.copied_every(clips, mac.stored_outputs)
    kept = KeptTrainingExamples(stored_outputs, mac.stored_outputs, code, config)
    with mac.turn("scripts/fit-scorers"):
        examples = [kept.of(clip) for clip in clips]
    _write(fitted(each for each, _ in examples), written_to)
    made = sum(made_now for _, made_now in examples)
    return (
        f"Fitted the Voice decision on {languages.english_name(SOURCE_LANGUAGE)}'s Test set's {len(clips)} Clips, and "
        f"wrote its numbers into {written_to}.\n{training_examples_said(made, len(clips) - made)}"
    )


def _write(numbers: VoiceDecisionNumbers, written_to: Path) -> None:
    """Replaces the Voice decision's numbers in the learned numbers' file `written_to`, leaving all else as it is."""
    # Written as the formatter writes them, so the file stays as the Static checks want it.
    fields = "".join(f"    {name}={value!r},\n" for name, value in asdict(numbers).items())
    written = f"{_VOICE_DECISION} = {type(numbers).__name__}(\n{fields})\n"
    kept, replaced = re.subn(
        rf"^{_VOICE_DECISION} = \w+\(\n(?:    .*\n)*\)\n",
        written.replace("\\", r"\\"),
        written_to.read_text(),
        flags=re.M,
    )
    if replaced != 1:
        raise Stopped(f"{written_to} doesn't hold the Voice decision's numbers once, so nothing was written.")
    written_to.write_text(kept)
